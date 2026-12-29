"""Rank one validated evidence boundary at a time. Never compare different cases."""
from datetime import datetime

from src.electrical.diagnostics import CHANNEL, GAP, GUIDANCE
from src.energy_accounting.feeder_events import CHECKS
from src.energy_accounting.transformer import exceeds
from src.fault_reasoning.engine import reason
from src.fault_reasoning.model import METER_DEMO, NETWORK, QUALITY, Packet, Scope
from src.simulator.distribution import STEP

from .rubric import DEFAULT, Policy, criteria, network_blockers, strength


def _network_minutes(case, scope, values):
    """Use coextensive runs inside the verified Phase 9.1 snapshot, never a scenario's length."""
    durations = {}
    for event in case.get("events", []):
        equipment = event["feeder_id"] + "/" + event["transformer_id"]
        start = datetime.fromisoformat(event["start"])
        end = datetime.fromisoformat(event["end_exclusive"])
        count = event["intervals"]
        kind = event["kind"]
        if (kind not in CHECKS or scope.source != NETWORK or scope.source != event["source"]
                or scope.equipment != equipment
                or start.tzinfo is None or end.tzinfo is None or not scope.start <= start < end <= scope.end
                or type(count) is not int or count < 1 or count * STEP != end - start
                or event["minutes"] != (end - start).total_seconds() / 60):
            raise ValueError("Incompatible feeder event")
        if (start, end) != (scope.start, scope.end) or count < 2:
            continue
        # Simulated runs can reuse both equipment names and clock boundaries.
        # A full-window event must reproduce this run's peak or signed balance.
        if kind == "sustained_overload":
            peak = max(values.get("loading", 0), values.get("peak_phase", 0))
            if not values.get("sustained") or event["evidence"]["peak_pct"] != peak:
                raise ValueError("Overload event disagrees with the measured peak")
            # The Phase 8.3 event is the OR of total and phase overload. When
            # both peaked, it cannot prove either one lasted the entire run.
            total = exceeds(values.get("loading"), 100)
            phase = exceeds(values.get("peak_phase"), 100)
            if values.get("phases") == 1 or (None not in (total, phase) and total != phase):
                target = "abnormal_loading" if total or values.get("phases") == 1 else "phase_overload"
                durations[target] = event["minutes"]
        elif kind == "high_technical_loss":
            if not values.get("high_loss") or event["evidence"]["peak_pct"] != values.get("technical_loss_peak"):
                raise ValueError("Loss event disagrees with the modeled peak")
            # Persistence describes high total loss, not its precise location.
            durations["transformer_technical_loss"] = durations["feeder_technical_loss"] = event["minutes"]
        elif kind in ("current_imbalance", "voltage_imbalance"):
            if event["evidence"]["peak_pct"] != values.get(kind):
                raise ValueError("Imbalance event disagrees with the measured peak")
            durations["phase_imbalance"] = event["minutes"]
        elif kind in ("positive_residual", "negative_residual"):
            residual = values.get("residual")
            if (residual is None or "error_bound" not in values
                    or (kind == "positive_residual") != (residual > 0)
                    or event["evidence"]["residual_kwh"] != residual
                    or event["evidence"]["bound_kwh"] != values["error_bound"]):
                raise ValueError("Signed event disagrees with the balance")
            durations["unexplained_energy_imbalance"] = event["minutes"]
    return durations


def _prepare(case, scope):
    values = {name: pair["value"] for name, pair in case["measurements"].items()}
    blocked = {}
    if scope.source == NETWORK:
        if "phases" in values and values["phases"] not in (1, 3):
            raise ValueError("Expected a single- or three-phase network")
        if values.get("overloaded_phases", 0) > values.get("phases", 3):
            raise ValueError("Invalid overloaded phase count")
        blocked = network_blockers(values)
        if blocked:
            checks = sorted({check for group in blocked.values() for check in group})
            case = dict(case, prerequisites=checks)
            if not case["hypotheses"]:
                case["outcome"] = "insufficient_evidence"
    durations = _network_minutes(case, scope, values)
    findings = case["hypotheses"]
    facts = [criteria(scope, values, h, durations, blocked) for h in findings]
    for fact in facts:
        inputs = set(fact["inputs"])
        fact["shared_with"] = sorted(
            h["hypothesis"] for h, other in zip(findings, facts) if other is not fact
            and (other["family"] == fact["family"] or inputs.intersection(other["inputs"]))
        )
    return case, values, facts


def _replay(case):
    """Reconstruct typed measurements from a checked archive and re-run Phase 9.1."""
    raw = case["scope"]
    start, end = raw["start"], raw["end_exclusive"]
    scope = Scope(raw["source"], raw["run"], raw["equipment"], raw["provenance"],
                  datetime.fromisoformat(start) if start is not None else None,
                  datetime.fromisoformat(end) if end is not None else None)
    expected = scope.record()
    if raw != expected or raw["is_simulated"] is not expected["is_simulated"]:
        raise ValueError("Inconsistent evidence boundary")
    if (("event_ids" in case and scope.source in (QUALITY, NETWORK, METER_DEMO))
            or ("bounded_checks" in case and scope.source != QUALITY)
            or ("events" in case and scope.source != NETWORK)):
        raise ValueError("Mixed diagnostic metadata")
    packet = Packet(scope, {k: (m["value"], m["unit"]) for k, m in case["measurements"].items()})
    fresh = reason(packet)
    if any(case[key] != value for key, value in fresh.items()):
        raise ValueError("Stored evidence no longer reproduces the reasoning case")
    for key in ("id", "event_ids", "events", "bounded_checks"):
        if key in case:
            fresh[key] = case[key]
    return _prepare(fresh, scope)


def _ordered(prepared, policy):
    case, values, facts = prepared
    rows = [dict(item, strength=strength(fact, values, policy))
            for item, fact in zip(case["hypotheses"], facts)]
    levels = sorted({row["strength"]["points"] for row in rows
                     if row["strength"]["band"] != "insufficient_evidence"}, reverse=True)
    for row in rows:
        s = row["strength"]
        row["rank"] = None if s["band"] == "insufficient_evidence" else levels.index(s["points"]) + 1
    rows.sort(key=lambda row: (row["rank"] or len(rows) + 1, row["hypothesis"]))
    outcome = case["outcome"]
    if rows and not levels:
        outcome = "insufficient_evidence"
    return outcome, rows


def _verification(case, values, rows, outcome):
    """Schedule a shared action once at its earliest priority. Preserve coequal steps."""
    actions = {}

    def add(action, priority, kind=None):
        step = actions.setdefault(action, dict(priority=priority, action=action, hypotheses=[]))
        step["priority"] = min(step["priority"], priority)
        if kind is not None and kind not in step["hypotheses"]:
            step["hypotheses"].append(kind)

    for check in case.get("prerequisites", []):
        add(check, 1)
    if outcome == "insufficient_evidence" and not rows and not actions:
        if values.get("time_mismatch"):
            action = CHECKS["timestamp_mismatch"]
        elif "error_bound" in values and "residual" not in values:
            action = "Recover the signed energy balance for the same synchronized interval."
        elif "residual" in values:
            action = CHECKS["uncertainty_unavailable"]
        elif values.get("nominal_conflicts"):
            action = "Verify calibration, resolution and absolute uncertainty before repeating the checks."
        elif case["scope"]["source"] in (NETWORK, QUALITY):
            action = "Check the measurement coverage and the prerequisites of the requested screen."
        elif not values.get("observed"):
            action = GUIDANCE[GAP][1]
        else:
            action = GUIDANCE[CHANNEL][1]
        add(action, 1)
    for row in rows:
        kind = row["hypothesis"]
        if row["rank"] is None:
            for reason_to_check in row["strength"]["blockers"] or [
                    "Resolve conflicting or incomplete readings before interpreting this screen."]:
                add(reason_to_check, 1, kind)
        else:
            add(row["engineering_verification"], row["rank"], kind)
    return sorted(actions.values(), key=lambda a: (a["priority"], a["action"]))


def _project(prepared, policy):
    case, values, _ = prepared
    outcome, rows = _ordered(prepared, policy)
    return dict(case, hypotheses=rows, outcome=outcome,
                verification=_verification(case, values, rows, outcome))


def rank(*packets: Packet, policy: Policy = DEFAULT) -> dict:
    """Fuse disjoint, compatible measurements. Phase 9.1 rejects duplicate channels."""
    case = reason(*packets)
    return _project(_prepare(case, packets[0].scope), policy)


def rank_case(case: dict, policy: Policy = DEFAULT) -> dict:
    """Rank a case from the integrity-checked reasoning archive, including its event runs."""
    return _project(_replay(case), policy)
