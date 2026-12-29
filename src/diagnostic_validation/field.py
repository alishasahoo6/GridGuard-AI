"""Reconcile the raw CEEW pilots to the accepted chain without modifying any archive."""
from collections import Counter
from contextlib import closing
import csv
import gzip
import hashlib
from itertools import groupby
import json
import sqlite3
from time import perf_counter

from src.detection.research_phase_6_4b import verify_sources
from src.electrical.archive import ARCHIVE, SOURCES, read_summary, sha256
from src.electrical.audit import PILOT
from src.electrical.evaluate import traces
from src.electrical.quality_field import deviation_events, meter_inventory
from src.electrical.quality_snapshot import DIRECTORY as QUALITY, FIELD, read_snapshot
from src.evidence_fusion import archive, rank_case
from src.evidence_fusion.study import _cases
from src.fault_reasoning.field import field_cases

from .reporting import DIRECTORY, investigation, manifest, peak_mib, save_json, table


def check_raw():
    """Stream each original meter once. Compare every event and deviation at its source."""
    accepted = read_summary()
    quality = read_snapshot(FIELD)
    hashes = {k: v["sha256"] for k, v in verify_sources(PILOT)["files"].items()}
    if hashes != accepted["input_sha256"] or hashes != quality["input_sha256"]:
        raise ValueError("Unrecognized CEEW inputs")
    prior = json.loads((PILOT.parent / "phase-6-4b-preprocessing/results.json").read_bytes())["districts"]
    path = QUALITY / "deviation_events.csv.gz"
    if sha256(path) != quality["events_sha256"]:
        raise ValueError("Deviation archive changed")
    totals = {}
    uri = (ARCHIVE / "events.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db, gzip.open(path, "rt", encoding="utf-8",
                                                                newline="") as stream:
        deviations = csv.DictReader(stream)
        rows = db.execute("SELECT district,meter,kind,start,end_exclusive,minutes,severity,"
                          "repeated,starts_in_window,evidence FROM events ORDER BY id")
        for group, source in SOURCES.items():
            counts = Counter()
            for alias, trace in traces(group, prior[group]):
                inventory = meter_inventory(trace)
                known = quality["districts"][group]["meters"][alias]
                if trace.source != source or any(known[k] != v for k, v in inventory.items()):
                    raise ValueError("Inventory mismatch")
                counts.update(meters=1, observed=inventory["counts"]["observed"],
                              missing_slots=inventory["counts"]["gaps"],
                              all_zero_slots=inventory["counts"]["candidate_interruption"])
                for e in trace.events():
                    saved = next(rows)
                    header = (group, alias, e["kind"], e["start"], e["end_exclusive"], e["minutes"],
                              e["severity"], int(e["repeated"]), e["starts_in_window"])
                    if header != saved[:-1] or e["evidence"] != json.loads(saved[-1]):
                        raise ValueError("Raw event no longer agrees with the archive")
                    counts["events"] += 1
                for e in deviation_events(trace):
                    row = dict(district=group, meter=alias, **e)
                    if next(deviations) != {k: str(v) for k, v in row.items()}:
                        raise ValueError("Raw voltage or frequency evidence changed")
                    counts["deviations"] += 1
            totals[group] = dict(counts)
            print("Raw telemetry reconciled", group, counts["observed"], flush=True)
        if next(rows, None) or next(deviations, None):
            raise ValueError("Unexpected additional archived observations")
    return hashes, totals


def check_ledger(case, entries):
    """Compare the generated ranks and all contributing terms, including blank gap rows."""
    findings = case["hypotheses"]
    if len(entries) != max(1, len(findings)) or any(r["outcome"] != case["outcome"] for r in entries):
        raise ValueError("Outcome mismatch")
    if not findings:
        if any(v for k, v in entries[0].items() if k not in ("case_id", "outcome")):
            raise ValueError("Unexpected gap finding")
        return
    for h, row in zip(findings, entries, strict=True):
        s = h["strength"]
        expected = dict(hypothesis=h["hypothesis"], severity=h["severity"], rank=h["rank"] or "",
                        family=s["family"], points=s["points"], band=s["band"], **s["terms"])
        if any(str(v) != row[k] for k, v in expected.items()):
            raise ValueError("Archived evidence strength changed")


def validate(directory=DIRECTORY / "field"):
    start = perf_counter()
    saved = archive.summary()
    hashes, totals = check_raw()
    raw_seconds = perf_counter() - start
    cases = field_cases()
    directory.mkdir(parents=True, exist_ok=True)
    results = []
    for group, source in SOURCES.items():
        selected = set()
        seen = set()
        chain = hashlib.sha256()
        stats = Counter()
        with gzip.open(archive.DIRECTORY / (group + ".csv.gz"), "rt", encoding="utf-8",
                       newline="") as ledger:
            indexed = groupby(csv.DictReader(ledger), key=lambda r: int(r["case_id"]))
            for stored, (number, entries) in zip(_cases(group), indexed, strict=True):
                district, fresh = next(cases)
                if (stored.pop("id") != number or district != group or stored != fresh
                        or fresh["scope"]["source"] != source.value or fresh["scope"]["is_simulated"]):
                    raise ValueError("Reasoning replay mismatch")
                ids = fresh["event_ids"]
                if seen.intersection(ids.values()) or len(set(ids.values())) != len(ids):
                    raise ValueError("Repeated event")
                seen.update(ids.values())
                result = rank_case(fresh)
                check_ledger(result, list(entries))
                trace = f"Local case {number} · " + ", ".join(f"{k} #{v}" for k, v in sorted(ids.items()))
                report = investigation(result, trace)
                chain.update(hashlib.sha256(report.encode()).digest())
                n = len(result["hypotheses"])
                tied = sum(h["rank"] == 1 for h in result["hypotheses"]) > 1
                gap = result["measurements"]["observed"]["value"] == 0
                if gap and (n or result["outcome"] != "insufficient_evidence"):
                    raise ValueError("Unsupported conclusion on a gap")
                stats.update(windows=1, hypotheses=n, simultaneous=int(n > 1), tied=int(tied),
                             gaps=int(gap), unresolved=int(result["outcome"] == "insufficient_evidence"))
                example = "gap" if gap else "tie" if tied else "ordered" if n > 1 else "single"
                if example not in selected:
                    (directory / f"{group}-{example}.md").write_text(report, encoding="utf-8", newline="\n")
                    selected.add(example)
        if len(seen) != totals[group]["events"] or stats["windows"] != saved["groups"][group]["cases"]:
            raise ValueError("Incomplete event coverage")
        results.append(dict(group=group, **totals[group], **stats, reports_sha256=chain.hexdigest()))
    if next(cases, None):
        raise ValueError("Additional field cases")
    table(directory / "field.csv", results)
    info = dict(input_sha256=hashes, groups=results, case_sha256=saved["case_sha256"],
                notice="Observed CEEW measurements only. No fault labels or accuracy estimates.")
    save_json(directory / "summary.json", info)
    timings = dict(raw_seconds=raw_seconds, total_seconds=perf_counter() - start, peak_mib=peak_mib())
    save_json(directory / "resources.json", timings)
    manifest(directory)
    print(results, timings)


if __name__ == "__main__":
    validate()
