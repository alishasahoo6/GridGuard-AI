"""Coherent single-phase voltage and current analysis. Never resample aggregate meter records."""
from dataclasses import asdict, dataclass
from math import atan2, cos, fsum, hypot, isclose, sin, sqrt

import numpy as np

from src.energy_accounting.transformer import exceeds

from .physics import Circuit, Value, _positive, apparent_power_kva
from .power_quality import QualityPolicy, assess_power


@dataclass(frozen=True)
class Spectrum:
    rms: float
    dc: float
    fundamental_rms: float
    fundamental_angle_rad: Value
    harmonic_rms: dict[int, float]
    thd_pct: Value
    other_rms: float  # Includes interharmonics and bins beyond the selected orders, excludes DC.


def _samples(values):
    raw = np.asarray(values)
    if raw.ndim != 1 or not raw.size or raw.dtype.kind not in "iuf":
        raise ValueError("Provide one real numeric sample sequence")
    samples = raw.astype(float, copy=False)
    if not np.isfinite(samples).all():
        raise ValueError("Missing or nonfinite waveform samples")
    return samples


def harmonic_spectrum(samples, *, sample_rate_hz: float, fundamental_hz: float,
                      verified_sampling: bool, highest_order: int = 40) -> Spectrum:
    """RMS harmonic bins h=1..H from a uniform, anti-aliased integer-cycle record.

    The caller verifies the sampling chain and supplies the actual fundamental frequency.
    No window interpolation, frequency estimation or treatment of spectral noise as harmonics.
    """
    if verified_sampling is not True:
        raise ValueError("Require verified uniform, gap-free and band-limited waveform sampling")
    x = _samples(samples)
    rate = _positive("sample_rate_hz", sample_rate_hz)
    f = _positive("fundamental_hz", fundamental_hz)
    if type(highest_order) is not int or highest_order < 2 or highest_order * f >= rate / 2:
        raise ValueError("All requested harmonics must be strictly below Nyquist")
    cycles = len(x) * f / rate
    index = round(cycles)
    if index < 1 or not isclose(cycles, index, rel_tol=0, abs_tol=1e-9):
        raise ValueError("A coherent integer number of fundamental cycles is required")
    bins = np.fft.rfft(x) / len(x)
    rms = np.abs(bins)
    rms[1:] *= sqrt(2)
    if len(x) % 2 == 0:
        rms[-1] /= sqrt(2)
    total = float(np.linalg.norm(rms))
    if not np.isfinite(total):
        raise ValueError("Waveform RMS is out of range")
    harmonics = {h: float(rms[h * index]) for h in range(1, highest_order + 1)}
    fundamental = harmonics[1]
    angle = thd = None
    if fundamental > 1e-12 * total:
        angle = atan2(bins[index].imag, bins[index].real)
        thd = 100 * hypot(*(harmonics[h] for h in range(2, highest_order + 1))) / fundamental
    rms[0] = 0
    rms[index:highest_order * index + 1:index] = 0
    return Spectrum(total, float(bins[0].real), fundamental, angle, harmonics, thd,
                    float(np.linalg.norm(rms)))


def _pure(spectrum):
    remainder = hypot(spectrum.dc, spectrum.other_rms, *list(spectrum.harmonic_rms.values())[1:])
    return remainder <= 1e-10 * spectrum.rms


def waveform_quality(voltage_v, current_a, *, sample_rate_hz: float, fundamental_hz: float,
                     verified_sampling: bool, synchronized: bool, highest_order: int = 40,
                     sinusoidal_confirmed: bool = False, policy: QualityPolicy = QualityPolicy()) -> dict:
    """Total true PF and separate fundamental power triangle. Positive Q1 denotes lagging current."""
    v, i = _samples(voltage_v), _samples(current_a)
    if len(v) != len(i) or synchronized is not True:
        raise ValueError("Synchronized, equal-length voltage and current records required")
    if type(sinusoidal_confirmed) is not bool:
        raise ValueError("Specify a boolean sinusoidal declaration")
    options = dict(sample_rate_hz=sample_rate_hz, fundamental_hz=fundamental_hz,
                   highest_order=highest_order, verified_sampling=verified_sampling)
    voltage = harmonic_spectrum(v, **options)
    current = harmonic_spectrum(i, **options)
    if sinusoidal_confirmed and not (_pure(voltage) and _pure(current)):
        raise ValueError("Nonfundamental energy contradicts the sinusoidal declaration")
    s = apparent_power_kva(voltage.rms, current.rms, circuit=Circuit.SINGLE_PHASE)
    p = fsum(v * i) / len(v) / 1000
    if abs(p) > s and isclose(abs(p), s, rel_tol=1e-12):
        p = s if p > 0 else -s
    total = assess_power(active_kw=p, apparent_kva=s, sinusoidal=False, policy=policy)
    s1 = apparent_power_kva(voltage.fundamental_rms, current.fundamental_rms, circuit=Circuit.SINGLE_PHASE)
    p1 = q1 = None
    if voltage.fundamental_angle_rad is not None and current.fundamental_angle_rad is not None:
        phase = voltage.fundamental_angle_rad - current.fundamental_angle_rad
        p1, q1 = s1 * cos(phase), s1 * sin(phase)
        if abs(q1) < 1e-12 * s1:
            q1 = 0.0
        if abs(p1) < 1e-12 * s1:
            p1 = 0.0
    fundamental = assess_power(active_kw=p1, apparent_kva=s1, reactive_kvar=q1,
                               sinusoidal=True, policy=policy)
    return dict(
        samples=len(v), sample_rate_hz=sample_rate_hz, fundamental_hz=fundamental_hz,
        highest_order=highest_order, sinusoidal_confirmed=sinusoidal_confirmed,
        voltage_v=asdict(voltage), current_a=asdict(current),
        active_kw=p, apparent_kva=s, true_pf=total["true_pf"], low_true_pf=total["low_true_pf"],
        fundamental_active_kw=p1, fundamental_reactive_kvar=q1, fundamental_apparent_kva=s1,
        displacement_pf=fundamental["displacement_pf"],
        low_displacement_pf=fundamental["low_displacement_pf"],
        reactive_share_pct=fundamental["reactive_share_pct"],
        high_reactive_share=fundamental["high_reactive_share"],
        high_voltage_thd=exceeds(voltage.thd_pct, policy.voltage_thd_pct),
        high_current_thd=exceeds(current.thd_pct, policy.current_thd_pct),
        correction_kvar=fundamental["correction_kvar"] if sinusoidal_confirmed else None,
    )
