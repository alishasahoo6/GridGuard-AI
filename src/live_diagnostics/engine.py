"""Electrical evidence from sealed simulator intervals. No access to validation labels."""
from dataclasses import asdict
from datetime import timedelta
from hashlib import sha256
import json
from math import fsum

from src.diagnostic_validation.reporting import investigation
from src.electrical.diagnostics import CHANNEL, CONFLICT, GAP, RECOVERY, SLOT, SUPPLY, MeterTrace, Policy
from src.electrical.physics import average_active_kw
from src.electrical.quality_field import deviation_events
from src.electrical.telemetry import simulated_interval
from src.evidence_fusion import rank
from src.fault_reasoning.model import METER_DEMO, Scope, canonical
from src.telemetry.adapters import EPOCH
from src.telemetry.schema import STREAM, UNITS, decode


STEP = int(SLOT.total_seconds() * 1000)
POLICY = Policy()
HISTORY = 120
MAX_RUN = POLICY.high_minutes // 3
CHANNELS = ("energy", "voltage", "current", "frequency")


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return sha256(encode(data).encode()).hexdigest()


def measure(plan, event):
    """Recheck packet identity and time at the durable journal boundary."""
    identity = plan.identity
    a, b = event["first_seq"], event["last_seq"]
    if (identity.source != STREAM or event["device"] != identity.device_id
            or not 0 <= a <= b <= plan.last_sequence):
        raise ValueError("Unexpected live diagnostic input")
    flags = json.loads(event["flags"])
    end = plan.due(b)
    common = dict(first_seq=a, last_seq=b, start_ms=plan.due(a) - plan.interval_ms,
                  end_ms=end, source_id=event["id"], flags=flags)
    if event["kind"] == "gap":
        if event["packet"] is not None or event["effective_ms"] != plan.due(a):
            raise ValueError("Invalid gap")
        return dict(**common, kind="gap", missing=b - a + 1)
    p = decode(event["packet"])
    if (event["kind"] != "reading" or p.kind != "reading" or p.identity != identity
            or p.interval_ms != plan.interval_ms or a != b or a != p.sequence):
        raise ValueError("Measurement identity or sequence mismatch")
    if event["effective_ms"] != end:
        flags.append("off_grid")
    if "stale_on_release" in flags or "off_grid" in flags:
        flags.append("unusable_time")
    usable = {s.name: s.value for s in p.samples if not s.flags and "unusable_time" not in flags}
    values = {k: usable.get(k) for k in CHANNELS}
    limits = POLICY.limits
    return dict(**common, kind="reading", effective_ms=event["effective_ms"], timestamp_ms=p.timestamp_ms,
                received_ms=event["received_ms"], packet_sha256=sha256(event["packet"]).hexdigest(),
                values=values, units=UNITS, mean_active_kw=average_active_kw(values["energy"], p.interval_ms / 1000),
                voltage=asdict(limits.voltage_v.deviation(values["voltage"])),
                frequency=asdict(limits.frequency_hz.deviation(values["frequency"])))


def boundary(plan, reading):
    """Return the exact closed window range. A long silence is one compact record."""
    width = plan.interval_ms
    lo = reading["first_seq"] * width // STEP
    hi = (reading["last_seq"] + 1) * width // STEP
    if lo >= hi:
        return None
    anchor = plan.first_end_ms - width
    return dict(first_seq=lo * STEP // width, last_seq=(hi * STEP + width - 1) // width - 1,
                start_ms=anchor + lo * STEP, end_ms=anchor + hi * STEP, slots=hi - lo,
                model_offset_ms=anchor % STEP)


def aggregate(plan, bounds, readings):
    """Equal-duration imports sum. Mean channels require every contributing value."""
    valid = [r for r in readings if r["kind"] == "reading" and "unusable_time" not in r["flags"]]
    expected = bounds["last_seq"] - bounds["first_seq"] + 1
    issues = set()
    values = {}
    if STEP % plan.interval_ms:
        issues.add("incompatible_cadence")
    if len(valid) != expected:
        issues.add("incomplete_time_coverage")
    if not issues:
        for name in CHANNELS:
            series = [r["values"][name] for r in valid]
            if None in series:
                issues.add(name + ".incomplete")
                continue
            values[name] = fsum(series) if name == "energy" else fsum(series) / expected
        # Do not cancel or smear a short abnormality into a different full-slot diagnosis.
        for name in ("voltage", "frequency"):
            if name in values and len({r[name]["status"] for r in valid}) > 1:
                issues.add("mixed_supply_state")
        if "current" in values and "energy" in values:
            conflict = {r["values"]["current"] == 0 and r["values"]["energy"] > 0 for r in valid}
            if len(conflict) > 1:
                issues.add("mixed_meter_state")
    if issues and any(not reason.endswith(".incomplete") for reason in issues):
        values = {}
    quality = "complete" if not issues else "partial" if values else "insufficient"
    trace = digest([asdict(plan.identity), bounds, readings])
    return dict(**bounds, expected=expected, usable_times=len(valid), quality=quality,
                issues=sorted(issues), values=values, trace=trace)


def _model_time(slot):
    # The frozen engine requires a naive grid. Use a fixed session origin, retaining
    # all real UTC bounds. No individual sample is rounded, rescaled or shifted.
    return (EPOCH + timedelta(milliseconds=slot["start_ms"] - slot["model_offset_ms"])).replace(tzinfo=None)


def _assessment(point, slot):
    return simulated_interval(point, _model_time(slot), *(slot["values"].get(k) for k in CHANNELS))


def _full(point, slot, history):
    """Detect the current screens on a bounded causal trace, then fuse coextensive evidence."""
    prior = []
    for old in reversed(history):
        if old["quality"] != "complete" or old["end_ms"] != (prior[-1] if prior else slot)["start_ms"]:
            break
        prior.append(old)
    samples = [_assessment(point, s) for s in [*reversed(prior), slot]]
    trace = MeterTrace.from_samples(samples, simulated=True)
    masks, cutoffs, profile = trace.screens(POLICY)
    kinds = sorted(k for k, mask in masks.items() if mask[-1])
    slot.update(screens=kinds, current_profile=profile)
    run = [slot]
    # Require the same screen set as originally observed and under the current
    # statistical fence. A changing co-occurrence starts a new ranking window.
    for index, old in enumerate(prior[:MAX_RUN - 1], 2):
        if (not kinds or old["screens"] != kinds
                or sorted(k for k, mask in masks.items() if mask[-index]) != kinds):
            break
        run.append(old)
    run.reverse()
    n = len(run)
    x = dict(observed=n, energy=fsum(s["values"]["energy"] for s in run), archive_window=True)
    for name in ("voltage", "current", "frequency"):
        series = [s["values"][name] for s in run]
        x[name + "_min"], x[name + "_max"] = min(series), max(series)
    if kinds:
        x.update(zero_current_conflicts=int(masks[CONFLICT][-n:].sum()),
                 supply_conflicts=int(masks[SUPPLY][-n:].sum()), invalid_channels=0)
        if RECOVERY in kinds:
            x["previous_all_zero"] = True
        if "abnormal_current" in kinds:
            x["current_fence"] = cutoffs["abnormal_current"]
        for e in deviation_events(MeterTrace.from_samples(samples[-n:], simulated=True)):
            if e["minutes"] == 3 * n:
                x["voltage_excess" if e["unit"] == "V" else "frequency_excess"] = e["excess_unit_minutes"]
    return run, x


def diagnose(plan, slot, history):
    """Use unchanged Phase 8 screens, Phase 9 ranking and the engineering report renderer."""
    identity = plan.identity
    if identity.source != STREAM:
        raise ValueError("Live virtual session required")
    run_id = "live_" + digest(asdict(identity))
    point = "sim/" + run_id
    if slot["quality"] == "complete":
        span, evidence = _full(point, slot, history)
    else:
        span = [slot]
        evidence = dict(observed=0)
        slot["screens"] = [GAP if "incomplete_time_coverage" in slot["issues"] else CHANNEL]
        if slot["quality"] == "partial":
            evidence["observed"] = 1
            # A missing channel alone must never produce a meter fault or interruption.
            for key in ("voltage", "frequency"):
                if key in slot["values"]:
                    evidence[key + "_min"] = evidence[key + "_max"] = slot["values"][key]
            sample = _assessment(point, slot)
            masks, _, _ = MeterTrace.from_samples([sample], simulated=True).screens(POLICY)
            slot["screens"].extend(k for k in ("undervoltage", "overvoltage", "low_frequency",
                                               "high_frequency") if masks[k][-1])
    slot["evidence_start_ms"] = span[0]["start_ms"]
    context = [s["trace"] for s in history] if slot["quality"] == "complete" else []
    scope = Scope(METER_DEMO, run_id, point, digest([context, slot["trace"], evidence]),
                  _model_time(span[0]), _model_time(slot) + slot["slots"] * SLOT)
    case = rank(canonical(scope, **evidence))
    detail = (f"MQTT simulation · {identity.device_id} · session {identity.session_id}\n"
              f"UTC evidence bounds [{slot['evidence_start_ms']}, {slot['end_ms']}) ms. "
              f"Add {slot['model_offset_ms']} ms to the model clock for UTC.\n"
              f"Latest slot sequences {slot['first_seq']} through {slot['last_seq']}. "
              f"Quality {slot['quality']}. " + ", ".join(slot["issues"]))
    return case, investigation(case, detail)
