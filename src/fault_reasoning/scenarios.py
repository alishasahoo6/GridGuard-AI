"""Scenario adapters. No injected scenario label, ground truth or prediction is a rule input."""
from dataclasses import asdict, replace
from hashlib import sha256
import json
from math import fsum

from src.electrical.quality_snapshot import read_snapshot
from src.energy_accounting.feeder import BoundedEnergy, analyse_interval
from src.energy_accounting.feeder_events import detect_events
from src.energy_accounting.feeder_snapshot import read_study
from src.energy_accounting.transformer import assess_transformer, exceeds
from src.simulator.distribution import (
    ACTIVE, METER_FLOOR_KWH, METER_FRACTION, MODEL_FRACTION, STEP, simulate, topology,
)
from src.simulator.power_quality_study import build_scenarios

from .engine import NETWORK_POLICY, QUALITY_POLICY, reason
from .model import NETWORK, QUALITY, Scope, canonical


def _json(value):
    return json.dumps(value, default=lambda t: t.isoformat(), sort_keys=True, allow_nan=False)


def _digest(record):
    return sha256(_json(record).encode()).hexdigest()


def _stress(network, sample):
    """Synthetic sensitivity test with increased equivalent winding resistance at fixed load."""
    sec = sample.secondary
    perf = assess_transformer(network.transformer, voltages_v=sec.voltages_v, currents_a=sec.currents_a,
                              output_kw=sec.output.active_kw, energized=sec.energized)
    head = sample.inlet.window
    inlet = (sec.output.active_kw + perf.loss_kw) * head.duration_s / 3600
    return replace(sample, inlet=BoundedEnergy(replace(head, observed_kwh=inlet),
                                               inlet * METER_FRACTION + METER_FLOOR_KWH))


def _measurements(sample):
    return dict(inlet=asdict(sample.inlet), secondary=asdict(sample.secondary),
                consumers=[asdict(r) for r in sample.consumers])


def _network_case(name, network, samples):
    inputs = [_measurements(s) for s in samples]
    digest = _digest(dict(network=asdict(network), samples=inputs, run=name,
                          loss_error_fraction=MODEL_FRACTION))
    unit = network.transformer
    rows = [analyse_interval(network, inlet=s.inlet, consumers=s.consumers, secondary=s.secondary,
                             loss_error_fraction=MODEL_FRACTION) for s in samples]
    if any(row.inlet.duration_s != STEP.total_seconds() for row in rows) or any(
            a.inlet.end != b.inlet.start for a, b in zip(rows, rows[1:])):
        raise ValueError("A network review needs contiguous synchronized intervals")
    scope = Scope(NETWORK, name, network.feeder_id + "/" + unit.point, digest,
                  rows[0].inlet.start, rows[-1].inlet.end)
    events = detect_events(rows, NETWORK_POLICY)
    kinds = {e["kind"] for e in events}
    # Do not pool nominal readings from another scenario with the same SIM-T1 name.
    complete = [set(m.window.point for m in s.consumers if m.window.complete_kwh is not None
                    and m.window.start == s.inlet.window.start and m.window.end == s.inlet.window.end)
                for s in samples]
    coverage = set.intersection(*complete)
    mismatch = any(r.accounting.status == "timestamp_mismatch" for r in rows)
    values = dict(time_mismatch=mismatch)
    if not mismatch:
        values.update(missing_consumers=len(network.consumers) - len(coverage),
                      reporting_consumers=len(coverage))
    if all(r.transformer is not None for r in rows):
        def peak(key):
            readings = [getattr(r.transformer, key) for r in rows]
            return max(readings) if None not in readings else None

        values.update(loading=peak("loading_pct"), peak_phase=peak("peak_phase_loading_pct"),
                      phases=unit.phases, sustained="sustained_overload" in kinds,
                      current_imbalance=peak("current_imbalance_pct"),
                      voltage_imbalance=peak("voltage_imbalance_pct"),
                      neutral_peak=max(s.secondary.neutral_a for s in samples))
        if unit.rated_line_a is not None:
            values["overloaded_phases"] = max(sum(bool(exceeds(i, unit.rated_line_a))
                                                  for i in s.secondary.currents_a) for s in samples)
        if all(r.technical_loss_kw is not None and r.technical_loss_pct is not None for r in rows):
            h = STEP.total_seconds() / 3600
            values.update(winding_energy=fsum(r.transformer.copper_kw * h for r in rows),
                          core_energy=fsum(r.transformer.core_kw * h for r in rows),
                          line_energy=fsum(r.feeder_loss_kw * h for r in rows),
                          technical_loss_peak=max(r.technical_loss_pct for r in rows),
                          high_loss="high_technical_loss" in kinds)
    if all(r.accounting.residual_bound_kwh is not None for r in rows):
        values.update(residual=fsum(r.accounting.balance.residual_kwh for r in rows),
                      error_bound=fsum(r.accounting.residual_bound_kwh for r in rows))
    case = reason(canonical(scope, **values))
    case["events"] = events
    return case


def network_cases():
    saved = read_study()
    if saved["event_policy"] != asdict(NETWORK_POLICY) or saved["inputs"]["test_slots"] != list(ACTIVE):
        raise ValueError("Network policy or test window changed")
    for name, scenario in saved["scenarios"].items():
        network = topology(name)
        samples = [s for i, s in enumerate(simulate(name)) if i in ACTIVE]
        if _json(scenario["network"]) != _json(asdict(network)):
            raise ValueError("Simulation topology mismatch")
        for i, sample in zip(ACTIVE, samples, strict=True):
            record = scenario["intervals"][i]
            fresh = _measurements(sample)
            if _json({k: record[k] for k in fresh}) != _json(fresh):
                raise ValueError("Observation or clock mismatch with the accepted scenario")
        yield _network_case(name, network, samples)
    network = topology("normal")
    stress = replace(network, transformer=replace(network.transformer, rated_copper_kw=9.0,
                                                   reference="Synthetic 9 kW full-load winding stress"))
    samples = [_stress(stress, s) for i, s in enumerate(simulate("normal")) if i in ACTIVE]
    yield _network_case("winding_stress", stress, samples)


def quality_cases():
    saved = read_snapshot(QUALITY)
    if saved["policy"] != asdict(QUALITY_POLICY):
        raise ValueError("Quality policy changed")
    for name, case in build_scenarios().items():
        if json.loads(_json(case)) != saved["scenarios"][name]:
            raise ValueError("Quality fixture does not match the accepted simulation")
        scope = Scope(QUALITY, name, "fixture/" + name, _digest(case))
        r = case["result"]
        if case["kind"] == "three_phase":
            values = dict(current_imbalance=r["current_imbalance_pct"],
                          voltage_imbalance=r["voltage_imbalance_pct"])
        else:
            values = dict(true_pf=r["true_pf"], displacement_pf=r["displacement_pf"],
                          reactive_share=r["reactive_share_pct"])
            if case["kind"] == "waveform":
                values.update(waveform_verified=True, active=r["active_kw"], apparent=r["apparent_kva"],
                              reactive=r["fundamental_reactive_kvar"],
                              voltage_thd=r["voltage_v"]["thd_pct"], current_thd=r["current_a"]["thd_pct"],
                              voltage_fundamental=r["voltage_v"]["fundamental_rms"],
                              current_fundamental=r["current_a"]["fundamental_rms"])
            else:
                x = case["inputs"]
                values.update(active=x["active_kw"], reactive=x["reactive_kvar"], apparent=x["apparent_kva"],
                              reported_pf=x["measured_pf"], nominal_conflicts=len(r["nominal_flags"]),
                              outside_bounds=len(r["outside_bounds"]))
        report = reason(canonical(scope, **values))
        if case["kind"] == "scalar":
            report["bounded_checks"] = r["bounded_checks"]
        yield report
