"""Synthetic, analytic power-quality fixtures. No field or operational inputs."""
import csv
from dataclasses import asdict
from hashlib import sha256
from math import acos, cos, hypot, isclose, pi, sin, sqrt

import numpy as np

from src.electrical.power_quality import PowerErrors, QualityPolicy, assess_power, phase_quality
from src.electrical.quality_snapshot import DIRECTORY, SCHEMA, SYNTHETIC, save_snapshot
from src.electrical.waveform import waveform_quality


RATE_HZ = 6400
FUNDAMENTAL_HZ = 50
CYCLES = 10
COUNT = RATE_HZ * CYCLES // FUNDAMENTAL_HZ
POLICY = QualityPolicy()


def _check(condition, label):
    if not condition:
        raise ValueError(f"Failed simulation check for {label}")


def _wave(components):
    """Each entry is a harmonic order mapped to (RMS magnitude, cosine phase in radians)."""
    angle = 2 * pi * FUNDAMENTAL_HZ * np.arange(COUNT) / RATE_HZ
    return sum(sqrt(2) * amplitude * np.cos(h * angle + phase)
               for h, (amplitude, phase) in components.items())


def _case(kind, inputs, result, checks):
    return dict(source=SYNTHETIC, validated=True, kind=kind, inputs=inputs,
                result=result, validation=checks)


def _wave_case(name, voltages, currents, writer):
    voltage, current = _wave(voltages), _wave(currents)
    pure = len(voltages) == len(currents) == 1
    result = waveform_quality(voltage, current, sample_rate_hz=RATE_HZ, fundamental_hz=FUNDAMENTAL_HZ,
                              highest_order=40, verified_sampling=True, synchronized=True,
                              sinusoidal_confirmed=pure, policy=POLICY)
    # Analytic sums over the source terms, independent of sampled FFT bins and time-domain means.
    vrms = hypot(*(term[0] for term in voltages.values()))
    irms = hypot(*(term[0] for term in currents.values()))
    apparent = vrms * irms / 1000
    active = sum(voltages[h][0] * currents[h][0] * cos(voltages[h][1] - currents[h][1])
                 for h in voltages.keys() & currents.keys()) / 1000
    phase = voltages[1][1] - currents[1][1]
    q1 = voltages[1][0] * currents[1][0] * sin(phase) / 1000
    expected = dict(active_kw=active, apparent_kva=apparent, true_pf=active / apparent,
                    displacement_pf=cos(phase), fundamental_reactive_kvar=q1)
    for key, value in expected.items():
        _check(isclose(result[key], value, abs_tol=1e-10, rel_tol=1e-10), f"{name}/{key}")
    for key, terms in (("voltage_v", voltages), ("current_a", currents)):
        target = 100 * hypot(*(v for h, (v, _) in terms.items() if h > 1)) / terms[1][0]
        _check(isclose(result[key]["thd_pct"], target, abs_tol=1e-10), name + "/" + key)
        expected[key + "_thd_pct"] = target
    if pure and q1 >= 0:
        target = max(0, q1 - active * sqrt(POLICY.target_displacement_pf ** -2 - 1))
        _check(isclose(result["correction_kvar"], target, abs_tol=1e-10), name + "/correction")
        expected["correction_kvar"] = target
    else:
        _check(result["correction_kvar"] is None, name + "/withhold_correction")
    if writer is not None:
        writer.writerows((name, n, n / RATE_HZ, voltage[n], current[n]) for n in range(COUNT))
    inputs = dict(voltage_terms=voltages, current_terms=currents,
                  convention="Order maps to [RMS magnitude, cosine phase radians]. V and A.")
    return _case("waveform", inputs, result, expected)


def _power_case(p, q, s, pf, errors, expected, rating=None):
    inputs = dict(active_kw=p, reactive_kvar=q, apparent_kva=s, measured_pf=pf,
                  sinusoidal=True, rated_kva=rating)
    result = assess_power(**inputs, policy=POLICY, errors=errors)
    _check(set(result["outside_bounds"]) == set(expected), "measurement bounds")
    return _case("scalar", dict(**inputs, errors=asdict(errors)), result, dict(outside_bounds=expected))


def build_scenarios(writer=None):
    v = {1: (230, 0)}
    cases = {
        "poor_pf": _wave_case("poor_pf", v, {1: (10, -acos(.7))}, writer),
        "leading_pf": _wave_case("leading_pf", v, {1: (10, acos(.8))}, writer),
        "harmonic_distortion": _wave_case(
            "harmonic_distortion", {**v, 7: (13.8, 0), 11: (18.4, .1)},
            {1: (10, -acos(.98)), 3: (3, .5), 5: (4, 0)}, writer),
        "shared_fifth": _wave_case(
            "shared_fifth", {**v, 5: (18.4, .2)}, {1: (10, -acos(.92)), 5: (4, .2)}, writer),
        "reactive_loading": _power_case(64, 48, 80, .8, PowerErrors(.1, .1, .1, .005), [], 100),
        "inconsistent_measurements": _power_case(
            11, 9, 10, 1.05, PowerErrors(.1, .1, .1, .01),
            ["pf_range", "active_within_apparent", "power_triangle", "active_equals_s_times_pf"]),
        "within_uncertainty": _power_case(10.02, .1, 10, 1, PowerErrors(.05, .02, .05, .005), []),
    }
    phases = dict(voltages_v=[215, 230, 245], currents_a=[12, 10, 8])
    result = phase_quality(**phases, policy=POLICY)
    _check(result["high_voltage_imbalance"] and result["high_current_imbalance"], "phase thresholds")
    _check(isclose(result["voltage_imbalance_pct"], 1500 / 230)
           and isclose(result["current_imbalance_pct"], 20), "phase magnitudes")
    cases["phase_imbalance"] = _case("three_phase", phases, result,
                                    dict(voltage_imbalance_pct=1500 / 230, current_imbalance_pct=20))
    _check(cases["poor_pf"]["result"]["low_true_pf"], "poor PF")
    distorted = cases["harmonic_distortion"]["result"]
    _check(distorted["high_current_thd"] and distorted["high_voltage_thd"]
           and distorted["low_true_pf"] and not distorted["low_displacement_pf"], "distorted PF")
    reactive = cases["reactive_loading"]["result"]
    _check(reactive["high_reactive_share"] and reactive["reactive_pct_of_rating"] == 48, "Q share")
    _check(cases["within_uncertainty"]["result"]["nominal_flags"], "nominal discrepancy")
    return cases


def main():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path = DIRECTORY / "synthetic_waveforms.csv"
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(["scenario", "sample", "time_s", "voltage_v", "current_a"])
        cases = build_scenarios(writer)
    report = dict(schema=SCHEMA, source=SYNTHETIC, is_simulated=True, scenarios=cases,
                  policy=asdict(POLICY), waveform_sha256=sha256(temp.read_bytes()).hexdigest(),
                  notice="Synthetic engineering checks. Correction is an ideal estimate, never a switching instruction.")
    temp.replace(path)
    print("Validated", len(cases), "simulations", save_snapshot(DIRECTORY / "simulations.json", report))


if __name__ == "__main__":
    main()
