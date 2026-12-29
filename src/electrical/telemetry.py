"""Source-specific adapters. Average V and A from CEEW are never treated as RMS inputs."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite, isnan
from typing import TYPE_CHECKING, Optional

from .energy import PowerInterval, Source
from .limits import Band, CEEW_SCREEN, Deviation, EngineeringLimits
from .physics import Value, average_active_kw

if TYPE_CHECKING:
    from src.simulator.stream_generator import StreamReading


@dataclass(frozen=True)
class Assessment:
    power: PowerInterval
    energy_kwh: Value
    mean_voltage_v: Value
    mean_current_a: Value
    frequency_hz: Value
    voltage: Optional[Deviation]
    frequency: Optional[Deviation]
    flags: tuple[str, ...]


def _channel(name: str, raw, flags: list[str]) -> Value:
    """Accept raw CSV cells or numeric scalars, retaining the difference between missing and bad."""
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in ("", "na", "nan", "null")):
        flags.append("missing_" + name)
        return None
    try:
        if isinstance(raw, bool):
            raise ValueError
        value = float(raw)
    except (ValueError, TypeError, OverflowError):
        flags.append("invalid_" + name)
        return None
    if isnan(value):
        flags.append("missing_" + name)
    elif not isfinite(value):
        flags.append("invalid_" + name)
    elif value < 0:
        flags.append("negative_" + name)
    else:
        return value
    return None


def _screen(name: str, value: Value, band: Band, flags: list[str]) -> Deviation:
    result = band.deviation(value)
    if result.status in ("zero", "low", "high"):
        flags.append(result.status + "_" + name)
    return result


def ceew_interval(*, source: Source, meter: str, timestamp: datetime, energy_kwh,
                  mean_voltage_v, mean_current_a, frequency_hz, energy_semantics_verified: bool,
                  limits: EngineeringLimits = CEEW_SCREEN) -> Assessment:
    """Screen one canonical pilot slot on its source clock, keeping unsupported channels absent.

    Input timestamp is treated as the slot label/start, not a confirmed UTC instant.
    The district's interval-to-daily reconciliation gate must pass for mean kW.
    Off-grid and duplicate records must not silently enter an integrated series.
    """
    if source is Source.CEEW_BAREILLY:
        prefix = "BR"
    elif source is Source.CEEW_MATHURA:
        prefix = "MH"
    else:
        raise ValueError("CEEW pilot source required")
    if not isinstance(meter, str) or not meter.startswith(prefix) or not meter[2:].isascii() or not meter[2:].isdigit():
        raise ValueError("Meter does not match the district")
    return _interval(source, meter, timestamp, energy_kwh, mean_voltage_v, mean_current_a,
                     frequency_hz, energy_semantics_verified, limits)


def simulated_interval(meter: str, timestamp: datetime, energy_kwh, mean_voltage_v,
                       mean_current_a, frequency_hz) -> Assessment:
    """Synthetic three-minute imports with known energy semantics and a distinct source."""
    if not meter.startswith("sim/") or not meter[4:]:
        raise ValueError("Synthetic meter identity required")
    return _interval(Source.METER_DEMO, meter, timestamp, energy_kwh, mean_voltage_v,
                     mean_current_a, frequency_hz, True, CEEW_SCREEN)


def _interval(source, meter, timestamp, energy_kwh, mean_voltage_v, mean_current_a,
              frequency_hz, energy_semantics_verified, limits):
    if (not isinstance(timestamp, datetime) or timestamp.tzinfo is not None
            or timestamp.minute % 3 or timestamp.second or timestamp.microsecond):
        raise ValueError("Expected an offset-naive three-minute timestamp")
    if not isinstance(energy_semantics_verified, bool):
        raise ValueError("Specify whether interval energy was verified")
    flags = []
    e = _channel("energy", energy_kwh, flags)
    v = _channel("voltage", mean_voltage_v, flags)
    i = _channel("current", mean_current_a, flags)
    f = _channel("frequency", frequency_hz, flags)
    voltage = _screen("voltage", v, limits.voltage_v, flags)
    frequency = _screen("frequency", f, limits.frequency_hz, flags)
    if i == 0:
        flags.append("zero_current")
    if e == 0:
        flags.append("zero_energy")
        if v is not None and v > 0:
            flags.append("zero_energy_with_voltage")
    if e == v == i == f == 0:
        flags.append("candidate_interruption")
    if (v == 0 and any(x is not None and x > 0 for x in (i, e, f))) or (
            v is not None and v > 0 and f == 0):
        flags.append("inconsistent_supply_channels")
    if i == 0 and e is not None and e > 0:
        flags.append("energy_with_zero_reported_current")
    if not energy_semantics_verified:
        flags.append("interval_energy_unverified")
    kw = average_active_kw(e, 180) if energy_semantics_verified else None
    power = PowerInterval(source, meter, timestamp, timestamp + timedelta(seconds=180), kw)
    return Assessment(power, e, v, i, f, voltage, frequency, tuple(flags))


def simulated_day(reading: "StreamReading") -> Assessment:
    """Adapt a virtual daily import. A negative simulator value has ambiguous semantics."""
    if reading.is_simulated is not True:
        raise ValueError("Only synthetic StreamReading inputs are supported")
    start = datetime.strptime(reading.timestamp, "%Y-%m-%d")
    flags = []
    e = _channel("energy", reading.consumption_value, flags)
    if e == 0:
        flags.append("zero_energy")
    if reading.data_quality_flags != "VALID":
        flags.append("simulator:" + reading.data_quality_flags)
    power = PowerInterval(Source.VIRTUAL_IOT, reading.consumer_id, start, start + timedelta(days=1),
                          average_active_kw(e, 86400))
    return Assessment(power, e, None, None, None, None, None, tuple(flags))
