"""Unit-specific power-quality screens for co-timed electrical quantities."""
from dataclasses import dataclass
from math import acos, hypot, isclose, tan

from src.energy_accounting.feeder_events import EventPolicy
from src.energy_accounting.transformer import exceeds, phase_imbalance_pct

from .limits import Band
from .physics import Value, _optional, _positive, power_consistency, power_factor


@dataclass(frozen=True)
class QualityPolicy:
    low_pf: float = .90
    target_displacement_pf: float = .95
    reactive_share_pct: float = 50
    voltage_thd_pct: float = 5
    current_thd_pct: float = 10
    phases: EventPolicy = EventPolicy()

    def __post_init__(self):
        for name in ("low_pf", "target_displacement_pf", "reactive_share_pct",
                     "voltage_thd_pct", "current_thd_pct"):
            _positive(name, getattr(self, name))
        if self.low_pf > 1 or self.target_displacement_pf > 1 or self.reactive_share_pct > 100:
            raise ValueError("PF cannot exceed one or reactive share 100 percent")
        if not isinstance(self.phases, EventPolicy):
            raise ValueError("Provide a phase screening policy")


@dataclass(frozen=True)
class PowerErrors:
    """Absolute error half-widths in kW, kvar, kVA and dimensionless true PF."""
    active_kw: Value = None
    reactive_kvar: Value = None
    apparent_kva: Value = None
    measured_pf: Value = None

    def __post_init__(self):
        for name, bound in vars(self).items():
            _optional(name, bound, minimum=0)


def band_check(value: Value, band: Band, *, absolute_error: Value = None) -> dict:
    """Report nominal deviation separately from what a bounded instrument can resolve."""
    result = band.deviation(value)
    error = _optional("absolute_error", absolute_error, minimum=0)
    decision = "uncertainty_unavailable"
    if value is None or value == 0:
        decision = result.status
    elif error is not None:
        if value + error < band.low:
            decision = "low"
        elif value - error > band.high:
            decision = "high"
        elif value - error >= band.low and value + error <= band.high:
            decision = "within"
        else:
            decision = "overlaps_limit"
    return dict(status=result.status, delta=result.delta, delta_pct=result.percent, bounded=decision)


def phase_quality(*, voltages_v=None, currents_a=None, policy: QualityPolicy = QualityPolicy()) -> dict:
    """Only three actual phase magnitudes can establish an imbalance index."""
    v = phase_imbalance_pct(voltages_v) if voltages_v is not None else None
    i = phase_imbalance_pct(currents_a) if currents_a is not None else None
    return dict(voltage_imbalance_pct=v, current_imbalance_pct=i,
                high_voltage_imbalance=exceeds(v, policy.phases.voltage_imbalance_pct),
                high_current_imbalance=exceeds(i, policy.phases.current_imbalance_pct))


def correction_requirement(active_kw: Value, reactive_kvar: Value, *, target_pf: float,
                           sinusoidal: bool) -> Value:
    """Ideal capacitive kvar magnitude at fixed positive P and a lagging load. No device sizing."""
    p = _optional("active_kw", active_kw)
    q = _optional("reactive_kvar", reactive_kvar)
    if _positive("target_pf", target_pf) > 1 or type(sinusoidal) is not bool:
        raise ValueError("Expected a PF target in (0, 1] and a waveform declaration")
    if not sinusoidal or p is None or q is None or p <= 0 or q < 0:
        return None
    target_q = p * tan(acos(target_pf))
    return q - target_q if exceeds(q, target_q) else 0.0


def _interval(value, error):
    return None if value is None or error is None else (value - error, value + error)


def _magnitude(bounds):
    lo, hi = bounds
    return max(0, lo, -hi), max(abs(lo), abs(hi))


def _compare(a, b):
    """Closed intervals may touch. Compare each necessary identity independently."""
    if a is None or b is None:
        return "uncertainty_unavailable"
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    if lo > hi and not isclose(lo, hi, rel_tol=1e-12, abs_tol=1e-14):
        return "outside_bounds"
    return "compatible"


def true_pf_range(active_kw: Value, apparent_kva: Value, errors: PowerErrors):
    """Possible P/S values from closed P and S bounds, intersected with physical PF limits."""
    p = _interval(_optional("active_kw", active_kw), errors.active_kw)
    s = _interval(_optional("apparent_kva", apparent_kva, minimum=0), errors.apparent_kva)
    if p is None or s is None or s[0] <= 0:
        return None
    corners = [a / b for a in p for b in s]
    low, high = max(-1.0, min(corners)), min(1.0, max(corners))
    return dict(low=low, high=high) if low <= high else None


def _bounded_checks(p, q, s, pf, sinusoidal, errors):
    active = _interval(p, errors.active_kw)
    reactive = _interval(q, errors.reactive_kvar)
    apparent = _interval(s, errors.apparent_kva)
    factor = _interval(pf, errors.measured_pf)
    checks = {}
    if pf is not None:
        checks["pf_range"] = _compare(factor, (-1, 1))
    if s is None:
        return checks
    if apparent:
        apparent = max(0.0, apparent[0]), apparent[1]
    permissible = (-apparent[1], apparent[1]) if apparent else None
    if p is not None:
        checks["active_within_apparent"] = _compare(active, permissible)
    if sinusoidal and q is not None:
        checks["reactive_within_apparent"] = _compare(reactive, permissible)
        if p is not None:
            length = None
            if active and reactive:
                p0, p1 = _magnitude(active)
                q0, q1 = _magnitude(reactive)
                length = hypot(p0, q0), hypot(p1, q1)
            checks["power_triangle"] = _compare(length, apparent)
    if pf is not None and p is not None:
        if s == 0:
            checks["active_equals_s_times_pf"] = "undefined_at_zero_apparent"
        elif apparent and factor and checks["pf_range"] != "outside_bounds":
            products = [a * b for a in apparent for b in (max(-1, factor[0]), min(1, factor[1]))]
            checks["active_equals_s_times_pf"] = _compare(active, (min(products), max(products)))
        else:
            checks["active_equals_s_times_pf"] = ("outside_bounds" if checks["pf_range"] == "outside_bounds"
                                                 else "uncertainty_unavailable")
    return checks


def assess_power(*, active_kw: Value, apparent_kva: Value, reactive_kvar: Value = None,
                 measured_pf: Value = None, sinusoidal: bool, errors: PowerErrors = PowerErrors(),
                 policy: QualityPolicy = QualityPolicy(), rated_kva: Value = None) -> dict:
    """Use a single phase or balanced total at one point. PF input always means signed true PF.

    Set sinusoidal only for verified sinusoidal quantities or an explicitly isolated fundamental.
    For a distorted total the fundamental is assessed separately, without a total Q triangle.
    """
    flags = power_consistency(active_kw=active_kw, apparent_kva=apparent_kva,
                              reactive_kvar=reactive_kvar, measured_pf=measured_pf,
                              sinusoidal=sinusoidal)
    checks = _bounded_checks(active_kw, reactive_kvar, apparent_kva, measured_pf, sinusoidal, errors)
    if rated_kva is not None:
        _positive("rated_kva", rated_kva)
    pf = None if "active_exceeds_apparent" in flags else power_factor(active_kw, apparent_kva)
    low = None if pf is None else exceeds(policy.low_pf, abs(pf))
    q = reactive_kvar if sinusoidal else None
    share = rating = None
    triangle_usable = not {"active_exceeds_apparent", "reactive_exceeds_apparent",
                           "inconsistent_power_triangle"}.intersection(flags)
    if triangle_usable and q is not None and apparent_kva:
        share = 100 * abs(q) / apparent_kva
    if triangle_usable and q is not None and rated_kva is not None:
        rating = 100 * abs(q) / rated_kva
    correction = None if flags else correction_requirement(
        active_kw, q, target_pf=policy.target_displacement_pf, sinusoidal=sinusoidal)
    return dict(
        true_pf=pf, displacement_pf=pf if sinusoidal else None, low_true_pf=low,
        true_pf_range=true_pf_range(active_kw, apparent_kva, errors),
        low_displacement_pf=low if sinusoidal else None,
        reactive_share_pct=share, high_reactive_share=exceeds(share, policy.reactive_share_pct),
        reactive_pct_of_rating=rating, correction_kvar=correction,
        nominal_flags=list(flags), bounded_checks=checks,
        outside_bounds=[name for name, result in checks.items() if result == "outside_bounds"],
    )
