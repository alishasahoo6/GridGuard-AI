"""AC calculations in SI units and kilo-units. No assumed network or meter parameters.

The scalar functions take finite real numbers or None. None means unavailable.
Invalid physical inputs raise ValueError instead of being clipped or silently imputed.
Use telemetry adapters to quarantine invalid source values before calculation.
"""
from enum import Enum
from math import hypot, isclose, isfinite, sqrt
from numbers import Real
from typing import Optional


Value = Optional[float]


class Circuit(Enum):
    """Voltage basis for a single load or a balanced three-phase load."""

    SINGLE_PHASE = "single_phase_terminal"
    THREE_PHASE_LL = "balanced_three_phase_line_to_line"
    THREE_PHASE_LN = "balanced_three_phase_line_to_neutral"


def _number(name: str, value: float, *, minimum: Value = None) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
        raise ValueError(f"{name} must be a finite real number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return float(value)


def _positive(name: str, value: float) -> float:
    value = _number(name, value)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _optional(name: str, value: Value, *, minimum: Value = None) -> Value:
    return None if value is None else _number(name, value, minimum=minimum)


def _factor(circuit: Circuit) -> float:
    if circuit is Circuit.SINGLE_PHASE:
        return 1.0
    if circuit is Circuit.THREE_PHASE_LL:
        return sqrt(3.0)
    if circuit is Circuit.THREE_PHASE_LN:
        return 3.0
    raise ValueError("Specify a supported Circuit and the RMS voltage basis")


def average_active_kw(energy_kwh: Value, duration_s: Value) -> Value:
    """Signed interval energy divided by the known elapsed hours, never the gap to the next row."""
    energy = _optional("energy_kwh", energy_kwh)
    if duration_s is None:
        return None
    hours = _positive("duration_s", duration_s) / 3600.0
    return None if energy is None else _number("average_active_kw", energy / hours)


def active_energy_kwh(active_kw: Value, duration_s: Value) -> Value:
    """Energy from an interval mean or a documented constant power, positive for import."""
    power = _optional("active_kw", active_kw)
    if duration_s is None:
        return None
    hours = _positive("duration_s", duration_s) / 3600.0
    return None if power is None else _number("active_energy_kwh", power * hours)


def apparent_power_kva(voltage_rms_v: Value, current_rms_a: Value, *, circuit: Circuit) -> Value:
    """Require co-timed RMS voltage and RMS line current with a known connection."""
    factor = _factor(circuit)
    voltage = _optional("voltage_rms_v", voltage_rms_v, minimum=0)
    current = _optional("current_rms_a", current_rms_a, minimum=0)
    if voltage is None or current is None:
        return None
    return _number("apparent_power_kva", factor * voltage * current / 1000.0)


def line_current_a(apparent_kva: Value, voltage_rms_v: Value, *, circuit: Circuit) -> Value:
    """Infer RMS line current from apparent power. Zero volts cannot determine current."""
    factor = _factor(circuit)
    apparent = _optional("apparent_kva", apparent_kva, minimum=0)
    voltage = _optional("voltage_rms_v", voltage_rms_v, minimum=0)
    if voltage == 0 and apparent is not None and apparent > 0:
        raise ValueError("Positive apparent power at zero voltage")
    if apparent is None or voltage is None or voltage == 0:
        return None
    return _number("line_current_a", 1000.0 * apparent / (factor * voltage))


def active_power_kw(apparent_kva: Value, power_factor: Value) -> Value:
    """Use a known signed true PF. Its sign encodes flow direction, not reactive direction."""
    apparent = _optional("apparent_kva", apparent_kva, minimum=0)
    pf = _optional("power_factor", power_factor)
    if pf is not None and abs(pf) > 1:
        raise ValueError("Signed true power factor must be in [-1, 1]")
    return None if apparent is None or pf is None else apparent * pf


def power_factor(active_kw: Value, apparent_kva: Value) -> Value:
    """Signed true PF for the same measurement window. At zero VA it is undefined."""
    active = _optional("active_kw", active_kw)
    apparent = _optional("apparent_kva", apparent_kva, minimum=0)
    if active is None or apparent is None:
        return None
    if abs(active) > apparent:
        raise ValueError("Absolute active power exceeds apparent power")
    return None if apparent == 0 else active / apparent


def reactive_power_kvar(active_kw: Value, apparent_kva: Value, *,
                        sinusoidal: bool, direction: Optional[str] = None) -> Value:
    """Signed Q for a sinusoidal power triangle. Positive means reactive absorption.

    Direction must come from independent evidence. P and S alone cannot determine
    whether the load absorbs or supplies vars, or separate distortion from Q.
    """
    if not isinstance(sinusoidal, bool) or direction not in (None, "absorbing", "supplying"):
        raise ValueError("Specify sinusoidal as bool and direction as absorbing, supplying or None")
    pf = power_factor(active_kw, apparent_kva)
    if not sinusoidal or apparent_kva is None or active_kw is None:
        return None
    if pf is None or abs(pf) == 1:
        return 0.0
    if direction is None:
        return None
    magnitude = float(apparent_kva) * sqrt((1.0 - abs(pf)) * (1.0 + abs(pf)))
    return magnitude if direction == "absorbing" else -magnitude


def power_consistency(*, active_kw: Value, apparent_kva: Value, reactive_kvar: Value = None,
                      measured_pf: Value = None, sinusoidal: bool = False) -> tuple[str, ...]:
    """Review co-timed values without changing them. Only test identities with available inputs.

    Relative tolerance covers floating point arithmetic, not instrument uncertainty.
    An empty tuple means no contradiction found, which includes untestable identities.
    """
    p = _optional("active_kw", active_kw)
    s = _optional("apparent_kva", apparent_kva, minimum=0)
    q = _optional("reactive_kvar", reactive_kvar)
    pf = _optional("measured_pf", measured_pf)
    if not isinstance(sinusoidal, bool):
        raise ValueError("sinusoidal must be a boolean")
    issues = []
    if pf is not None and abs(pf) > 1:
        issues.append("power_factor_out_of_range")
    if s is not None:
        if p is not None and abs(p) > s:
            issues.append("active_exceeds_apparent")
        if pf is not None and s == 0:
            issues.append("power_factor_at_zero_kva")
        elif p is not None and pf is not None and not isclose(p, s * pf, rel_tol=1e-12):
            issues.append("inconsistent_power_factor")
        if sinusoidal and q is not None:
            if abs(q) > s:
                issues.append("reactive_exceeds_apparent")
            if p is not None and not isclose(hypot(p, q), s, rel_tol=1e-12):
                issues.append("inconsistent_power_triangle")
    return tuple(issues)


def resistive_loss_kw(current_rms_a: Value, resistance_ohm: Value, *,
                      equal_conductors: int) -> Value:
    """Sum I²R for identical current paths. R is AC resistance per counted path.

    Use one path for an entire single-phase loop, two for identical outbound
    and return conductors, or three for balanced phases with no neutral current.
    Evaluate differing conductor currents or resistances separately.
    """
    if type(equal_conductors) is not int or equal_conductors < 1:
        raise ValueError("equal_conductors must be a positive integer")
    current = _optional("current_rms_a", current_rms_a, minimum=0)
    resistance = _optional("resistance_ohm", resistance_ohm, minimum=0)
    if current is None or resistance is None:
        return None
    return _number("resistive_loss_kw", equal_conductors * current * current * resistance / 1000.0)
