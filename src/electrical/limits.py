"""Traceable engineering screens. A flag requests review and never identifies a fault."""
from dataclasses import dataclass

from .physics import Value, _number, _optional, _positive


@dataclass(frozen=True)
class Deviation:
    delta: Value
    percent: Value
    status: str


@dataclass(frozen=True)
class Band:
    """Nominal and inclusive limits in the same units (V or Hz)."""

    nominal: float
    low: float
    high: float
    source: str

    def __post_init__(self):
        _positive("nominal", self.nominal)
        _positive("low", self.low)
        _positive("high", self.high)
        if not self.low <= self.nominal <= self.high or self.low == self.high:
            raise ValueError("Limits must bracket nominal")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Document the source of the screening band")

    def deviation(self, measured: Value) -> Deviation:
        """Delta in original units and percent of nominal. Observed zero has a separate status."""
        value = _optional("measured", measured, minimum=0)
        if value is None:
            return Deviation(None, None, "missing")
        delta = value - self.nominal
        status = "within"
        if value == 0:
            status = "zero"
        elif value < self.low:
            status = "low"
        elif value > self.high:
            status = "high"
        return Deviation(delta, 100.0 * delta / self.nominal, status)


@dataclass(frozen=True)
class EngineeringLimits:
    voltage_v: Band
    frequency_hz: Band
    loading_pct: float
    loading_source: str

    def __post_init__(self):
        if not isinstance(self.voltage_v, Band) or not isinstance(self.frequency_hz, Band):
            raise ValueError("Provide voltage and frequency bands")
        _positive("loading_pct", self.loading_pct)
        if not isinstance(self.loading_source, str) or not self.loading_source.strip():
            raise ValueError("Document the loading screen")


# References and intended use are detailed in reports/phase_8_1_electrical_foundation.md.
CEEW_SCREEN = EngineeringLimits(
    voltage_v=Band(230, 207, 253, "CEEW, What Smart Meters Can Tell Us, section 4.2, ±10% comparison"),
    frequency_hz=Band(50, 45, 55, "GridGuard Phase 6.4B nonzero frequency plausibility screen"),
    loading_pct=100,
    loading_source="Ratio to a supplied nameplate rating, no time or thermal allowance",
)
GRID_FREQUENCY_REFERENCE = Band(
    50, 49.9, 50.05, "CERC IEGC 2023 regulation 30(2), grid operating reference only",
)


@dataclass(frozen=True)
class Loading:
    current_pct: Value
    apparent_pct: Value
    flags: tuple[str, ...]


def equipment_loading(*, limits: EngineeringLimits, current_rms_a: Value = None,
                      rated_current_a: Value = None, apparent_kva: Value = None,
                      rated_kva: Value = None) -> Loading:
    """Compare like quantities on the same side of a device, never average kW against kVA."""
    def ratio(value, rating, unit):
        value = _optional(unit, value, minimum=0)
        if rating is None:
            return None
        rating = _positive("rated_" + unit, rating)
        return None if value is None else _number("loading_pct", 100.0 * value / rating)

    current = ratio(current_rms_a, rated_current_a, "a")
    apparent = ratio(apparent_kva, rated_kva, "kva")
    flags = []
    for name, value in (("current", current), ("apparent", apparent)):
        if value is None:
            flags.append(name + "_loading_unavailable")
        elif value > limits.loading_pct:
            flags.append(name + "_above_loading_screen")
    return Loading(current, apparent, tuple(flags))
