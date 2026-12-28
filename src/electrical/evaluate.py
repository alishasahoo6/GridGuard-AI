"""Rebuild the local event archive from the two reconciled, publisher-verified CEEW pilots."""
from collections import Counter, defaultdict
from contextlib import closing
import csv
from dataclasses import asdict, replace
from datetime import datetime
from itertools import groupby
import json
import sqlite3

import numpy as np

from src.detection.research_phase_6_4b import verify_sources

from .archive import ARCHIVE, SCHEMA, SOURCES, event_record, sha256
from .audit import PILOT
from .diagnostics import GUIDANCE, INTERRUPTION, MeterTrace, Policy, runs
from .investigation import Investigation
from .limits import Band, GRID_FREQUENCY_REFERENCE
from .telemetry import ceew_interval


HEADER = ["x_Timestamp", "t_kWh", "z_Avg Voltage (Volt)", "z_Avg Current (Amp)", "y_Freq (Hz)", "meter"]
DEFAULT = Policy()
ALTERNATIVE = replace(DEFAULT, current_iqr=1.5, limits=replace(
    DEFAULT.limits, frequency_hz=GRID_FREQUENCY_REFERENCE,
    voltage_v=Band(230, 216.2, 243.8, "CEEW, What Smart Meters Can Tell Us, section 4.2, ±6% comparison"),
))


def traces(district, prior):
    if prior["reconciliation"]["power_semantics_gate_passed"] is not True:
        raise ValueError("Energy semantics not verified")
    seen = set()
    with (PILOT / f"{district}_interval.csv").open(encoding="utf-8-sig", newline="") as handle:
        records = csv.reader(handle)
        if next(records) != HEADER:
            raise ValueError("Unexpected pilot columns")
        for meter, rows in groupby(records, key=lambda r: r[-1]):
            if meter in seen:
                raise ValueError("Noncontiguous meter records")
            seen.add(meter)
            trace = MeterTrace.from_samples(
                ceew_interval(source=SOURCES[district], meter=m, timestamp=datetime.fromisoformat(t),
                              energy_kwh=e, mean_voltage_v=v, mean_current_a=i, frequency_hz=f,
                              energy_semantics_verified=True)
                for t, e, v, i, f, m in rows
            )
            yield f"{district[0].upper()}{len(seen):03}", trace


def initialize(db):
    db.execute("""CREATE TABLE events (
        id INTEGER PRIMARY KEY, district TEXT NOT NULL, meter TEXT NOT NULL, kind TEXT NOT NULL,
        start TEXT NOT NULL, end_exclusive TEXT NOT NULL, minutes INTEGER NOT NULL,
        severity TEXT NOT NULL, repeated INTEGER NOT NULL, starts_in_window INTEGER NOT NULL,
        evidence TEXT NOT NULL
    )""")


def save_events(db, district, alias, trace, policy):
    db.executemany(
        "INSERT INTO events VALUES (NULL,?,?,?,?,?,?,?,?,?,?)",
        ((district, alias, event["kind"], event["start"], event["end_exclusive"], event["minutes"],
          event["severity"], event["repeated"], event["starts_in_window"],
          json.dumps(event["evidence"], allow_nan=False, separators=(",", ":")))
         for event in trace.events(policy))
    )


def distribution(db, district):
    """Count records independently by kind. Simultaneous kinds may overlap."""
    result = {}
    for kind in GUIDANCE:
        durations, severity, meters, repeated_meters = [], Counter(), set(), set()
        repeated = 0
        for meter, minutes, level, repeat in db.execute(
                "SELECT meter, minutes, severity, repeated FROM events WHERE district=? AND kind=?",
                (district, kind)):
            durations.append(minutes)
            severity[level] += 1
            meters.add(meter)
            if repeat:
                repeated += 1
                repeated_meters.add(meter)
        if kind == "overcurrent":
            result[kind] = None  # No applicable ratings supplied for these pilots.
            continue
        result[kind] = dict(events=len(durations), slots=sum(durations) // 3, meters=len(meters),
                            repeated=repeated, repeated_meters=len(repeated_meters),
                            severity=dict(severity), max_minutes=max(durations, default=None),
                            p50_minutes=float(np.median(durations)) if durations else None,
                            p95_minutes=int(np.percentile(durations, 95, method="inverted_cdf"))
                            if durations else None)
    return result


def sensitivity(trace, totals):
    masks, _, _ = trace.screens(ALTERNATIVE)
    for kind in ("undervoltage", "overvoltage", "low_frequency", "high_frequency",
                 "abnormal_current", INTERRUPTION):
        if kind not in masks:
            continue
        spans = runs(masks[kind])
        lengths = spans[:, 1] - spans[:, 0]
        if kind == INTERRUPTION:
            lengths = lengths[lengths >= 2]
        totals[kind].update(events=len(lengths), slots=int(lengths.sum()), meters=int(len(lengths) > 0))


def evaluate(db, district, prior):
    study = Investigation()
    alternate = defaultdict(Counter)
    profiles = {}
    for alias, trace in traces(district, prior):
        profiles[alias] = trace.current_profile(DEFAULT)
        study.add(trace, alias)
        sensitivity(trace, alternate)
        save_events(db, district, alias, trace, DEFAULT)
    analysis = study.result()
    observed = analysis["counts"]["observed"]
    if observed != prior["interval_quality"]["canonical_rows"]:
        raise ValueError("Coverage mismatch with reconciled pilot")
    return dict(source=SOURCES[district].value, meter_count=len(profiles), observed_slots=observed,
                current_profiles=profiles, zero_current=analysis, sensitivity=dict(alternate))


def representative_cases(db, summary):
    """Preserve one duration-typical and one longest example per observed kind, locally."""
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    cases = []
    for name, data in summary["districts"].items():
        for kind, stats in data["distribution"].items():
            if not stats or not stats["events"]:
                continue
            for field in ("p50_minutes", "max_minutes"):
                row = cursor.execute(
                    "SELECT * FROM events WHERE district=? AND kind=? "
                    "ORDER BY abs(minutes - ?), id LIMIT 1", (name, kind, stats[field])
                ).fetchone()
                cases.append(dict(selection=field, source=data["source"], **event_record(row, summary)))
    return cases


def main():
    saved = PILOT.parent / "phase-6-4b-preprocessing"
    provenance = json.loads((saved / "provenance.json").read_bytes())
    prior = json.loads((saved / "results.json").read_bytes())["districts"]
    files = verify_sources(PILOT)["files"]
    hashes = {name: info["sha256"] for name, info in files.items()}
    if any(digest != provenance["files"][name]["sha256"] for name, digest in hashes.items()):
        raise ValueError("Archive differs from the reconciled pilot")
    summary = dict(schema=SCHEMA, input_sha256=hashes, policy=asdict(DEFAULT), districts={},
                   alternative=dict(policy=asdict(ALTERNATIVE), min_interruption_slots=2),
                   guidance={k: dict(possible_explanation=reason, engineering_check=check)
                             for k, (reason, check) in GUIDANCE.items()})
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    temp = ARCHIVE / "building.sqlite3"
    with closing(sqlite3.connect(temp)) as db:
        db.execute("DROP TABLE IF EXISTS events")
        initialize(db)
        for district in SOURCES:
            summary["districts"][district] = evaluate(db, district, prior[district])
            db.commit()
            print("Processed", district, flush=True)
        db.execute("CREATE INDEX kind_page ON events(district,kind,id)")
        db.execute("CREATE INDEX meter_page ON events(district,meter,id)")
        db.execute("CREATE INDEX district_page ON events(district,id)")
        for name, data in summary["districts"].items():
            counts = distribution(db, name)
            missing = counts["missing_telemetry"]["slots"]
            if missing + data["observed_slots"] != prior[name]["daily"]["expected_slots"]:
                raise ValueError("Gap inventory changed")
            data.update(distribution=counts, missing_slots=missing)
        db.commit()
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Bad database")
        cases = representative_cases(db, summary)
    summary["events_sha256"] = sha256(temp)
    output = ARCHIVE / "building.json"
    output.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
    examples = ARCHIVE / "examples.tmp"
    examples.write_text(json.dumps(cases, indent=2, allow_nan=False), encoding="utf-8")
    manifest = ARCHIVE / "manifest.tmp"
    manifest.write_text(json.dumps(dict(summary_sha256=sha256(output), cases_sha256=sha256(examples)),
                                   indent=2), encoding="utf-8")
    temp.replace(ARCHIVE / "events.sqlite3")
    examples.replace(ARCHIVE / "representative_cases.json")
    output.replace(ARCHIVE / "summary.json")
    manifest.replace(ARCHIVE / "manifest.json")
    print("Saved", summary["events_sha256"])


if __name__ == "__main__":
    main()
