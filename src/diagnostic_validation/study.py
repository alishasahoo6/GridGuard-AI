"""Preview by default. The final panel requires an unchanged protocol and code snapshot."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
from time import perf_counter_ns
import tracemalloc

import numpy as np

from src.electrical.archive import sha256

from .pipeline import infer
from .protocol import CATALOG, CONDITIONS, HELD_OUT, PREVIEW, score, summarize, trials
from .reporting import DIRECTORY, digest, manifest, peak_mib, save_json, table
from .signals import generate


ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "config/phase_9_3_frozen.json"


def freeze_record():
    """Pin the experiment and engine code, normalizing only checkout line endings."""
    folders = ("diagnostic_validation", "electrical", "fault_reasoning", "evidence_fusion",
               "energy_accounting")
    paths = [p for folder in folders for p in (ROOT / "src" / folder).glob("*.py")]
    paths.append(ROOT / "src/simulator/distribution.py")
    files = {p.relative_to(ROOT).as_posix(): digest(p.read_text(encoding="utf-8")) for p in paths}
    return dict(schema="electrical-validation-1", files=files, configurations=len(HELD_OUT),
                design=digest(json.dumps([asdict(t) for t in trials(HELD_OUT)], sort_keys=True)),
                labels=digest(json.dumps(CATALOG, sort_keys=True)), reference="7614ca3")


def verify_lock(path=LOCK):
    if json.loads(path.read_bytes()) != freeze_record():
        raise ValueError("Validation design or diagnostic code changed")
    return sha256(path)


def record_hash(case, report):
    return digest(json.dumps(case, sort_keys=True, allow_nan=False) + "\n" + report)


def breakdown(rows):
    for condition in CONDITIONS:
        subset = [r for r in rows if r["condition"] == condition]
        for family in ("all", *CATALOG):
            chosen = [r for r in subset if family == "all" or r["family"] == family]
            yield dict(condition=condition, family=family, **summarize(chosen))


def performance(rows):
    for group in ("all", *CATALOG):
        subset = [row for row in rows if group == "all" or row["family"] == group]
        times = [row["ms"] for row in subset]
        yield dict(family=group, trials=len(times), mean_ms=sum(times) / len(times),
                   p50_ms=float(np.percentile(times, 50)), p95_ms=float(np.percentile(times, 95)),
                   p99_ms=float(np.percentile(times, 99)), max_ms=max(times),
                   max_traced_kib=max(row["peak_kib"] for row in subset))


def run(final=False, root=DIRECTORY):
    panel = "held_out" if final else "preview"
    lock = verify_lock() if final else None
    configs = HELD_OUT if final else PREVIEW
    directory = root / panel
    directory.mkdir(parents=True, exist_ok=True)
    # Warm each path using only development fixtures. Exclude generation, truth,
    # scoring, hashes of results, repeat checks and disk I/O from inference time.
    for family in CATALOG:
        warm = next(t for t in trials(PREVIEW) if t.family == family)
        infer(generate(warm, "warm"))
    ledger, timings, examples = [], [], {}
    for i, trial in enumerate(trials(configs)):
        name = f"{panel}_{i:04d}"
        block = generate(trial, name)
        start = perf_counter_ns()
        case, report = infer(block)
        elapsed = (perf_counter_ns() - start) / 1e6
        row = score(trial, case)
        signature = record_hash(case, report)
        ledger.append(dict(run=name, **row, source=case["scope"]["source"],
                           raw_sha256=case["scope"]["provenance"], result_sha256=signature))
        timings.append(dict(run=name, family=trial.family, ms=elapsed))
        if trial.condition == "clean":
            examples.setdefault(f"{trial.family}-{trial.scenario}", report)
        if row["false_alarm"]:
            examples.setdefault("first-false-alarm", report)
        if trial.condition != "clean" and row["abstained"]:
            examples.setdefault(f"{trial.family}-{trial.condition}-abstention", report)
    inference_peak = peak_mib()
    for i, trial in enumerate(trials(configs)):
        row = ledger[i]
        block = generate(trial, row["run"])
        tracemalloc.start()
        try:
            case, report = infer(block)
            timings[i]["peak_kib"] = tracemalloc.get_traced_memory()[1] / 1024
        finally:
            tracemalloc.stop()
        if record_hash(case, report) != row["result_sha256"]:
            raise ValueError("Replay did not reproduce the measurements, case and report")
    if final and verify_lock() != lock:
        raise ValueError("Validation lock changed during execution")
    by_name = [dict(family=family, scenario=name, condition=condition,
                    **summarize([r for r in ledger if (r["family"], r["scenario"], r["condition"])
                                 == (family, name, condition)]))
               for family in CATALOG for name in CATALOG[family] for condition in CONDITIONS]
    metrics = list(breakdown(ledger))
    resources = list(performance(timings))
    table(directory / "trials.csv", ledger)
    table(directory / "metrics.csv", metrics)
    table(directory / "scenarios.csv", by_name)
    table(directory / "timing.csv", timings)
    table(directory / "resources.csv", resources)
    for key, example in examples.items():
        (directory / (key + ".md")).write_text(example, encoding="utf-8", newline="\n")
    summary = dict(panel=panel, lock_sha256=lock, reproduced=len(ledger), metrics=metrics,
                   peak_working_set_mib=inference_peak, resources=resources, python=platform.python_version(),
                   numpy=np.__version__, trials_sha256=sha256(directory / "trials.csv"))
    save_json(directory / "summary.json", summary)
    manifest(directory)
    print(panel, len(ledger), "reproduced", summary["trials_sha256"], flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true", help="Create the initial lock once, before validation")
    mode.add_argument("--final", action="store_true", help="Verify the lock and run the held-out configurations")
    args = parser.parse_args()
    if args.freeze:
        with LOCK.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(freeze_record(), handle, indent=2, sort_keys=True)
            handle.write("\n")
        print("Design frozen", verify_lock())
    else:
        run(args.final)
