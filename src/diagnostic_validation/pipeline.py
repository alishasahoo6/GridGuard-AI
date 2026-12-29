"""Blind raw inputs to engineering report. No access to labels or perturbation names."""
from datetime import datetime
import json

from src.electrical.diagnostics import MeterTrace, RECOVERY, SLOT
from src.electrical.energy import Source
from src.electrical.quality_field import deviation_events
from src.electrical.telemetry import simulated_interval
from src.electrical.waveform import waveform_quality
from src.evidence_fusion import rank, rank_case
from src.fault_reasoning.field import _channels
from src.fault_reasoning.model import METER_DEMO, QUALITY, Scope, canonical
from src.fault_reasoning.scenarios import _network_case

from .reporting import digest, investigation


def _reject(scope, message, action):
    case = rank(canonical(scope))
    case["limitations"].append(message)
    case["verification"] = [dict(priority=1, action=action, hypotheses=[])]
    return case, message


def _meter(run, raw, fingerprint):
    start, end = raw["start"], raw["end"]
    scope = Scope(METER_DEMO, run, "sim/" + run, fingerprint, start, end)
    samples = raw["samples"]
    if any(r[0] != scope.equipment for r in samples):
        raise ValueError("Wrong meter identity")
    if any((row[1] - start) % SLOT for row in samples):
        return _reject(scope, "Off-grid meter timestamps.", "Verify the meter clock and acquisition grid.")
    trace = MeterTrace.from_samples((simulated_interval(*row) for row in samples), simulated=True)
    lo, hi = (start - trace.start) // SLOT, (end - trace.start) // SLOT
    if lo < 0 or hi > len(trace.observed):
        raise ValueError("Watch outside instrument coverage")
    window = (start.isoformat(), end.isoformat())
    events = {}
    for e in trace.events():
        if e["start"] < window[1] and e["end_exclusive"] > window[0]:
            if (e["start"], e["end_exclusive"]) != window:
                raise ValueError("Cannot merge differently bounded runs")
            events[e["kind"]] = e
    parts = {}
    if events:
        readings = [_channels(e["evidence"], hi - lo) for e in events.values()]
        values = readings[0]
        if any(x != values for x in readings):
            raise ValueError("Overlapping copies disagree")
        if RECOVERY in events:
            parts["previous_all_zero"] = True
        if "abnormal_current" in events:
            parts["current_fence"] = events["abnormal_current"]["evidence"]["cutoff"]
        for e in deviation_events(trace):
            if (e["start"], e["end_exclusive"]) == window:
                key = "voltage_excess" if e["unit"] == "V" else "frequency_excess"
                parts[key] = e["excess_unit_minutes"]
    else:
        # Score controls through reasoning too. Do not silently discard quiet windows.
        if not trace.observed[lo:hi].all():
            raise ValueError("Gap escaped event detection")
        values = dict(observed=hi - lo, energy=float(trace.energy[lo:hi].sum()))
        for name in ("voltage", "current", "frequency"):
            channel = getattr(trace, name)[lo:hi]
            values[name + "_min"] = float(channel.min())
            values[name + "_max"] = float(channel.max())
    case = rank(canonical(scope, **values, archive_window=True), canonical(scope, **parts))
    return case, "Three-minute events — " + (", ".join(sorted(events)) or "none")


def _wave(run, raw, fingerprint):
    scope = Scope(QUALITY, run, "fixture/" + run, fingerprint)
    if raw["current_tick"] != raw["voltage_tick"]:
        return _reject(scope, "Sample clocks disagree.", "Verify simultaneous voltage and current sampling.")
    if any(None in raw[key] for key in ("voltage_v", "current_a")):
        return _reject(scope, "Incomplete waveform.", "Obtain a new gap-free synchronized waveform pair.")
    r = waveform_quality(raw["voltage_v"], raw["current_a"], sample_rate_hz=raw["sample_rate_hz"],
                         fundamental_hz=raw["fundamental_hz"], verified_sampling=True, synchronized=True)
    case = rank(canonical(scope, true_pf=r["true_pf"], displacement_pf=r["displacement_pf"],
                          reactive_share=r["reactive_share_pct"], active=r["active_kw"],
                          apparent=r["apparent_kva"], reactive=r["fundamental_reactive_kvar"],
                          voltage_thd=r["voltage_v"]["thd_pct"], current_thd=r["current_a"]["thd_pct"],
                          voltage_fundamental=r["voltage_v"]["fundamental_rms"],
                          current_fundamental=r["current_a"]["fundamental_rms"], waveform_verified=True))
    return case, f"{r['samples']} paired samples at {r['sample_rate_hz']} Hz, order limit {r['highest_order']}"


def infer(block):
    raw = block.payload
    if block.family == "network":
        if raw["network"].transformer.source is not Source.TRANSFORMER_DEMO:
            raise ValueError("Simulation required")
        case = rank_case(_network_case(block.run, raw["network"], raw["samples"]))
        detail = "Feeder events — " + (", ".join(e["kind"] for e in case["events"]) or "none")
    else:
        fingerprint = digest(json.dumps(raw, sort_keys=True, default=datetime.isoformat, allow_nan=False))
        case, detail = {"meter": _meter, "wave": _wave}[block.family](block.run, raw, fingerprint)
    if case["scope"]["run"] != block.run or not case["scope"]["is_simulated"]:
        raise ValueError("Source mismatch")
    return case, investigation(case, detail)
