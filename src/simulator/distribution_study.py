"""Validate and publish the deterministic Phase 8.3 diagnostic study, entirely offline."""
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
import json
from math import fsum, isclose

from src.energy_accounting.feeder import analyse_interval
from src.energy_accounting.feeder_events import EventPolicy, detect_events
from src.energy_accounting.feeder_snapshot import DIRECTORY, SCHEMA, SOURCE

from .distribution import (
    ACTIVE, METER_FLOOR_KWH, METER_FRACTION, MODEL_FRACTION, PF, PROFILE, SCENARIOS,
    START, STEP, simulate, topology,
)


EXPECTED = {
    "normal": [],
    "overload": ["sustained_overload"],
    "single_phase": [],
    "technical_losses": ["high_technical_loss"],
    "unmetered_consumption": ["positive_residual"],
    "meter_error": ["negative_residual"],
    "small_meter_error": [],
    "missing_telemetry": ["incomplete_telemetry"],
    "timestamp_mismatch": ["timestamp_mismatch"],
    "phase_imbalance": ["current_imbalance", "sustained_overload"],
    "no_load": [],
}


def _verify(condition, scenario, message):
    if not condition:
        raise ValueError(f"{scenario} failed validation: {message}")


def _validate(scenario, index, sample, row):
    """Compare against receiving-bus phasor energy. No truth fields enter analyse_interval."""
    hours = STEP.total_seconds() / 3600
    truth = sample.truth
    tx = row.transformer
    result = row.accounting
    expected = "within_bounds"
    if index in ACTIVE:
        expected = {
            "missing_telemetry": "incomplete_telemetry",
            "timestamp_mismatch": "timestamp_mismatch",
            "unmetered_consumption": "positive_residual",
            "meter_error": "negative_residual",
        }.get(scenario, expected)
    _verify(result.status == expected, scenario, f"slot {index} status {result.status}")
    error = abs(row.inlet.complete_kwh - truth["metered_load_kwh"] - truth["unmetered_kwh"]
                - row.technical_loss_kw * hours)
    _verify(error < 1e-10, scenario, "energy conservation")
    for value, name in ((tx.copper_kw, "winding_loss_kwh"), (tx.core_kw, "core_loss_kwh"),
                        (row.feeder_loss_kw, "feeder_loss_kwh")):
        _verify(isclose(value * hours, truth[name], abs_tol=1e-10), scenario, name)
    _verify(0 <= tx.efficiency_pct <= 100, scenario, "transformer efficiency")
    overloaded = (scenario in ("overload", "phase_imbalance") and index in ACTIVE
                  or scenario == "single_phase" and index == ACTIVE.start)
    _verify(tx.overloaded is overloaded, scenario, "instantaneous rating check")
    if expected in ("timestamp_mismatch", "incomplete_telemetry"):
        _verify(result.balance is None or result.balance.residual_kwh is None, scenario, "quality gate")
        _verify(result.residual_bound_kwh is None, scenario, "unsupported uncertainty range")
    else:
        target = truth["unmetered_kwh"] - truth["meter_error_kwh"]
        _verify(isclose(result.balance.residual_kwh, target, abs_tol=1e-10), scenario, "signed residual")
    return error


def run_scenario(name: str):
    network = topology(name)
    rows, records, errors = [], [], []
    for index, sample in enumerate(simulate(name)):
        row = analyse_interval(network, inlet=sample.inlet, consumers=sample.consumers,
                               secondary=sample.secondary, loss_error_fraction=MODEL_FRACTION)
        rows.append(row)
        errors.append(_validate(name, index, sample, row))
        records.append(dict(
            start=row.inlet.start, end_exclusive=row.inlet.end,
            inlet=asdict(sample.inlet), consumers=[asdict(r) for r in sample.consumers],
            secondary=asdict(sample.secondary), transformer=asdict(row.transformer),
            feeder_loss_kw=row.feeder_loss_kw, technical_loss_kw=row.technical_loss_kw,
            technical_loss_pct=row.technical_loss_pct, accounting=asdict(row.accounting),
            simulation_truth=sample.truth,
        ))
    _verify(len(rows) == len(PROFILE), name, "series length")
    events = detect_events(rows)
    _verify([event["kind"] for event in events] == EXPECTED[name], name, "event set")
    for event in events:
        _verify(event["start"] == (START + ACTIVE.start * STEP).isoformat()
                and event["end_exclusive"] == (START + ACTIVE.stop * STEP).isoformat()
                and event["minutes"] == 60, name, "event boundaries")
    hours = STEP.total_seconds() / 3600
    output = fsum(r["secondary"]["output"]["active_kw"] * hours for r in records)
    core = fsum(r.transformer.core_kw * hours for r in rows)
    copper = fsum(r.transformer.copper_kw * hours for r in rows)
    line = fsum(r.feeder_loss_kw * hours for r in rows)
    valid = [r.accounting for r in rows if r.accounting.residual_bound_kwh is not None]
    full = len(valid) == len(rows)
    summary = dict(
        intervals=len(rows), reconciled_intervals=len(valid),
        status_counts=dict(Counter(r.accounting.status for r in rows)),
        input_kwh=fsum(r.inlet.complete_kwh for r in rows),
        output_kwh=output, core_kwh=core, copper_kwh=copper, feeder_loss_kwh=line,
        transformer_efficiency_pct=100 * output / (output + core + copper),
        peak_loading_pct=max(r.transformer.loading_pct for r in rows),
        peak_phase_loading_pct=max(r.transformer.peak_phase_loading_pct for r in rows),
        overloaded_intervals=sum(r.transformer.overloaded for r in rows),
        peak_technical_loss_pct=max(r.technical_loss_pct for r in rows),
        downstream_kwh=fsum(a.balance.downstream_kwh for a in valid) if full else None,
        residual_kwh=fsum(a.balance.residual_kwh for a in valid) if full else None,
        residual_bound_kwh=fsum(a.residual_bound_kwh for a in valid) if full else None,
        events=[e["kind"] for e in events],
    )
    return dict(description=SCENARIOS[name], network=asdict(network), summary=summary,
                validation=dict(passed=True, expected_events=EXPECTED[name],
                                max_conservation_error_kwh=max(errors)),
                events=events, intervals=records)


def build_study():
    return dict(
        schema=SCHEMA, source=SOURCE, is_simulated=True,
        notice="Simulated engineering examples only. Unexplained differences cannot establish theft or a fault.",
        event_policy=asdict(EventPolicy()),
        inputs=dict(start=START, interval_minutes=STEP.total_seconds() / 60,
                    load_fraction=PROFILE, test_slots=list(ACTIVE), sending_power_factor=PF,
                    meter_error_fraction=METER_FRACTION, meter_floor_kwh=METER_FLOOR_KWH,
                    loss_error_fraction=MODEL_FRACTION),
        scenarios={name: run_scenario(name) for name in SCENARIOS},
    )


def _encode(value):
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Unexpected snapshot value {type(value)}")


def publish(directory=DIRECTORY):
    study = build_study()
    payload = json.dumps(study, default=_encode, indent=2, allow_nan=False).encode("utf-8")
    manifest = dict(schema=SCHEMA, source=SOURCE, sha256=sha256(payload).hexdigest(),
                    validation={name: record["validation"] for name, record in study["scenarios"].items()})
    directory.mkdir(parents=True, exist_ok=True)
    snapshot = directory / "study.tmp"
    check = directory / "validation.tmp"
    snapshot.write_bytes(payload)
    check.write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
    snapshot.replace(directory / "study.json")
    check.replace(directory / "validation.json")
    print(f"Validated {len(study['scenarios'])} synthetic scenarios. SHA-256 {manifest['sha256']}")


if __name__ == "__main__":
    publish()
