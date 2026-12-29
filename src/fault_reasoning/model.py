"""Evidence contracts for the accepted Phase 8 archives. Units are never guessed or converted."""
from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite
import re

from src.electrical.archive import SOURCES
from src.electrical.energy import Source, _bounds
from src.electrical.quality_snapshot import SYNTHETIC


FIELD = {key: source.value for key, source in SOURCES.items()}
NETWORK = Source.TRANSFORMER_DEMO.value
METER_DEMO = Source.METER_DEMO.value
QUALITY = SYNTHETIC
SOURCES_BY_GROUP = {**FIELD, "network": NETWORK, "power_quality": QUALITY}


@dataclass(frozen=True)
class Scope:
    """An exact observation boundary. Run identity is mandatory even for reused device names."""
    source: str
    run: str
    equipment: str
    provenance: str
    start: datetime | None = None
    end: datetime | None = None

    def __post_init__(self):
        if self.source != METER_DEMO and self.source not in SOURCES_BY_GROUP.values():
            raise ValueError("Unsupported diagnostic source")
        if not re.fullmatch(r"[0-9a-f]{64}", self.provenance):
            raise ValueError("Require a SHA-256 evidence reference")
        if not self.equipment.strip() or not re.fullmatch("[a-z0-9_]+", self.run):
            raise ValueError("Require an equipment identity and run")
        if self.source == QUALITY:
            if self.equipment != "fixture/" + self.run or self.start is not None or self.end is not None:
                raise ValueError("Undated quality fixtures must remain isolated")
            return
        left, right = _bounds(self.start, self.end)
        if self.source == NETWORK:
            if left.tzinfo is None:
                raise ValueError("Require a synchronized network clock")
        else:
            if self.source == METER_DEMO:
                if self.equipment != "sim/" + self.run:
                    raise ValueError("Synthetic meter and run disagree")
            elif (self.source != FIELD.get(self.run)
                    or not re.fullmatch(self.run[0].upper() + "[0-9]{3}", self.equipment)):
                raise ValueError("Alias and district disagree")
            if left.tzinfo is not None or any(t.minute % 3 or t.second or t.microsecond for t in (left, right)):
                raise ValueError("Expected the three-minute meter clock")
        object.__setattr__(self, "start", left)
        object.__setattr__(self, "end", right)

    def record(self):
        result = asdict(self)
        result["start"] = self.start.isoformat() if self.start else None
        result["end_exclusive"] = self.end.isoformat() if self.end else None
        del result["end"]
        result["is_simulated"] = self.source in (NETWORK, QUALITY, METER_DEMO)
        return result


FIELD_UNITS = {
    "observed": "slots", "voltage_min": "V", "voltage_max": "V", "frequency_min": "Hz",
    "frequency_max": "Hz", "current_min": "A", "current_max": "A", "energy": "kWh",
    "previous_all_zero": "bool", "current_fence": "A", "supply_conflicts": "slots",
    "zero_current_conflicts": "slots", "invalid_channels": "slots",
    "voltage_excess": "V min", "frequency_excess": "Hz min",
    "repeated": "bool", "archive_window": "bool",
}
NETWORK_UNITS = {
    "loading": "%", "peak_phase": "%", "overloaded_phases": "count", "phases": "count",
    "sustained": "bool", "high_loss": "bool", "technical_loss_peak": "%",
    "winding_energy": "kWh", "core_energy": "kWh", "line_energy": "kWh",
    "residual": "kWh", "error_bound": "kWh", "missing_consumers": "count",
    "reporting_consumers": "count", "time_mismatch": "bool", "neutral_peak": "A",
    "current_imbalance": "%", "voltage_imbalance": "%",
}
QUALITY_UNITS = {
    "true_pf": "1", "displacement_pf": "1", "voltage_thd": "%", "current_thd": "%",
    "active": "kW", "reactive": "kvar", "apparent": "kVA", "reported_pf": "1",
    "nominal_conflicts": "count", "outside_bounds": "count", "current_imbalance": "%",
    "voltage_imbalance": "%", "reactive_share": "%", "waveform_verified": "bool",
    "current_fundamental": "A", "voltage_fundamental": "V",
}


def units_for(scope):
    if scope.source == NETWORK:
        return NETWORK_UNITS
    if scope.source == QUALITY:
        return QUALITY_UNITS
    return FIELD_UNITS


@dataclass(frozen=True)
class Packet:
    """Measurements from one validated producer. Each value is paired with its explicit unit."""
    scope: Scope
    readings: dict[str, tuple[float | int | bool | None, str]]


def canonical(scope, **values):
    """For adapters whose versioned source schemas already specify units."""
    units = units_for(scope)
    return Packet(scope, {key: (value, units[key]) for key, value in values.items()})


def combine(packets):
    if not packets:
        raise ValueError("An identified evidence boundary is required")
    scope = packets[0].scope
    if scope.source == QUALITY and len(packets) != 1:
        raise ValueError("An undated fixture cannot be joined")
    expected = units_for(scope)
    values = {}
    for packet in packets:
        if packet.scope != scope:
            raise ValueError("Evidence source, device, run, time or provenance mismatch")
        for key, (value, unit) in packet.readings.items():
            if key not in expected or expected[key] != unit or key in values:
                raise ValueError(f"Unexpected, duplicated or incorrectly dimensioned evidence: {key}")
            if value is not None:
                if unit == "bool":
                    if type(value) is not bool:
                        raise ValueError("Expected a boolean diagnostic")
                elif type(value) not in (int, float) or not isfinite(value):
                    raise ValueError("Expected a finite measurement")
                elif unit in ("slots", "count") and type(value) is not int:
                    raise ValueError("Expected an integer count")
                elif key not in ("residual", "active", "reactive", "reported_pf") and value < 0 and unit != "1":
                    raise ValueError("Unexpected negative magnitude")
                elif key in ("true_pf", "displacement_pf") and abs(value) > 1:
                    raise ValueError("Invalid calculated PF")
            values[key] = value
    return scope, {name: value for name, value in values.items() if value is not None}
