"""Run the deterministic, hardware-free telemetry study. No operational scoring."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import fsum

from src.diagnostic_validation.protocol import CATALOG, CONDITIONS as BASE_CONDITIONS, credit
from src.diagnostic_validation.reporting import DIRECTORY as VALIDATION, manifest, save_json, table
from src.diagnostic_validation.study import verify_lock
from src.fault_reasoning.model import METER_DEMO, NETWORK, QUALITY

from .simulation import CONDITIONS, PROFILES, daily_replay, heartbeat_replay, simulate


DIRECTORY = VALIDATION.parent / "phase-10-1"
BASELINE = VALIDATION / "held_out" / "trials.csv"
BASE_SHA256 = "5ff7c893518b0cdec107fc308b87a253ca82b7c1851107b0471d6b173fbe124e"


def summarize(rows):
    """Count a quiet screen as a decision, even if it misses the positive label."""
    if not rows or any(row["source"] not in (METER_DEMO, NETWORK, QUALITY) for row in rows):
        raise ValueError("Labelled simulations required")
    if any(r["outcome"] not in ("insufficient_evidence", "no_rule_triggered", "hypotheses") for r in rows):
        raise ValueError("Unexpected diagnostic outcome")
    decided = [r for r in rows if r["outcome"] != "insufficient_evidence"]
    positives = [r for r in rows if r["primary"]]
    covered = [r for r in decided if r["primary"]]

    def mean(group, key):
        if not group:
            return None
        return fsum(float(r[key]) if r["outcome"] != "insufficient_evidence" else 0
                    for r in group) / len(group)

    n, d = len(rows), len(decided)
    return dict(cases=n, decisions=d, coverage=d / n, abstained=n - d, abstention=(n - d) / n,
                positives=len(positives), covered_positives=len(covered),
                positive_coverage=len(covered) / len(positives) if positives else None,
                conditional_top1=mean(covered, "top1"), conditional_top3=mean(covered, "top3"),
                overall_top1=mean(positives, "top1"), overall_top3=mean(positives, "top3"),
                control_alerts=sum(int(r["control_alert"]) for r in rows))


def baseline(path=BASELINE):
    """Read the exact simulation ledger once. Never regenerate a final scenario."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != BASE_SHA256:
        raise ValueError("Unexpected Phase 9.3 held-out ledger")
    rows = list(csv.DictReader(StringIO(raw.decode("utf-8"))))
    return [dict(condition=c, family=f, **summarize(
        [r for r in rows if r["condition"] == c and (f == "all" or r["family"] == f)]))
        for c in BASE_CONDITIONS for f in ("all", *CATALOG)]


def evaluate(scenario, index, condition):
    result, counts = simulate(scenario, index, condition)
    case = result.case
    scope = case["scope"]
    if scope["is_simulated"] is not True or scope["source"] != METER_DEMO:
        raise ValueError("Expected a simulated household")
    truth = CATALOG["meter"][scenario]
    primary = truth[0] if truth else None
    ranked = [r for r in case["hypotheses"] if r["rank"] is not None]
    control = not truth and scenario != "blackout_of_data"
    return dict(condition=condition, scenario=scenario, seed=PROFILES[index][0],
                session=result.identity.session_id, source=scope["source"],
                expected_slots=result.expected, received=result.received, aligned=result.aligned,
                complete=result.complete, path=result.path, gaps=counts["gaps"],
                duplicates=counts["duplicate"], buffered=counts["buffered"], late=counts["late"],
                mismatches=counts["timestamp_mismatch"], corrected=counts["clock_corrected"],
                primary=primary, outcome=case["outcome"], control_alert=int(control and bool(ranked)),
                ranked=" ".join(f"{r['rank']}={r['hypothesis']}" for r in ranked),
                top1=credit(ranked, primary, 1) if primary else None,
                top3=credit(ranked, primary, 3) if primary else None,
                trace_sha256=result.trace_sha256,
                case_sha256=sha256(json.dumps(case, sort_keys=True, allow_nan=False).encode()).hexdigest())


def run(include_baseline=False):
    lock = verify_lock()
    reference = baseline() if include_baseline else None
    daily, connectivity = daily_replay(), heartbeat_replay()
    ledger, summary = [], []
    for condition in CONDITIONS:
        batch = [evaluate(scenario, i, condition) for scenario in CATALOG["meter"]
                 for i in range(len(PROFILES))]
        totals = {key: sum(row[key] for row in batch) for key in (
            "expected_slots", "received", "aligned", "complete", "gaps", "duplicates",
            "buffered", "late", "mismatches", "corrected")}
        ledger.extend(batch)
        summary.append(dict(condition=condition, **summarize(batch), **totals))
    if verify_lock() != lock:
        raise ValueError("Frozen diagnostic inputs changed")
    out = DIRECTORY / "replay"
    out.mkdir(exist_ok=True, parents=True)
    table(out / "trials.csv", ledger)
    table(out / "metrics.csv", summary)
    save_json(out / "transport.json", dict(daily=daily, connectivity=connectivity,
                                          profiles=PROFILES, validation_lock=lock))
    manifest(out)
    if reference is not None:
        prior = DIRECTORY / "baseline"
        prior.mkdir(exist_ok=True)
        table(prior / "metrics.csv", reference)
        manifest(prior)
    print(f"{len(ledger)} simulated watches. Results in {out.name}/metrics.csv under phase-10-1.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="Also summarize the frozen 9.3 ledger")
    run(parser.parse_args().baseline)
