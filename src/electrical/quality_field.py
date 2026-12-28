"""Evaluate only supported CEEW channels and extend the accepted deviation runs by magnitude."""
from collections import Counter
import csv
from dataclasses import asdict
from datetime import datetime
import gzip
import io
import json

import numpy as np

from src.detection.research_phase_6_4b import verify_sources

from .archive import SOURCES, read_summary, sha256
from .audit import PILOT
from .diagnostics import CHANNEL, CONFLICT, INTERRUPTION, SLOT, SUPPLY, MeterTrace, Policy
from .evaluate import traces
from .physics import average_active_kw
from .quality_snapshot import DIRECTORY, FIELD, SCHEMA, save_snapshot


KINDS = ("undervoltage", "overvoltage", "low_frequency", "high_frequency")
UNAVAILABLE = {
    "apparent_kva": "Average voltage and current have no verified synchronous RMS basis or phase topology.",
    "reactive_kvar": "No reactive measurement, phase angles or waveform pair.",
    "true_pf": "No verified apparent power.",
    "displacement_pf": "No fundamental voltage-current angle or fundamental P and S.",
    "reactive_loading_pct": "No fundamental reactive or apparent power.",
    "voltage_imbalance_pct": "No three co-timed phase voltage magnitudes.",
    "current_imbalance_pct": "No three co-timed phase current magnitudes.",
    "voltage_thd_pct": "Three-minute aggregates are not waveform samples.",
    "current_thd_pct": "No uniform current waveform or harmonic spectrum.",
    "correction_kvar": "No verified lagging fundamental load and waveform assumptions.",
    "power_triangle": "No co-timed P, Q and S with verified sinusoidal conditions.",
    "instrument_error_bounds": "No traceable channel uncertainty bounds in the pilot CSVs.",
}


def deviation_events(trace: MeterTrace, policy: Policy = Policy()):
    """Retain 8.2 grouping and review priority. Add signed peak and integrated excess."""
    for event in trace.events(policy):
        kind = event["kind"]
        if kind not in KINDS:
            continue
        voltage = kind in ("undervoltage", "overvoltage")
        band = policy.limits.voltage_v if voltage else policy.limits.frequency_hz
        values = trace.voltage if voltage else trace.frequency
        start = datetime.fromisoformat(event["start"])
        first = (start - trace.start) // SLOT
        block = values[first:first + event["minutes"] // 3]
        low = kind in ("undervoltage", "low_frequency")
        extreme = float(block.min() if low else block.max())
        departure = band.deviation(extreme)
        limit = event["evidence"]["cutoff"]
        excess = np.abs(block - limit)
        yield dict(kind=kind, start=event["start"], end_exclusive=event["end_exclusive"],
                   minutes=event["minutes"], severity=event["severity"], repeated=event["repeated"],
                   unit="V" if voltage else "Hz", nominal=band.nominal, limit=limit,
                   extreme=extreme, delta=departure.delta, delta_pct=departure.percent,
                   peak_excess=float(excess.max()), excess_unit_minutes=float(excess.sum() * 3),
                   quality_flagged=bool(event["evidence"]["quality_counts"]))


def meter_inventory(trace):
    observed = int(trace.observed.sum())
    energy = float(np.nansum(trace.energy))
    valid = int(np.isfinite(trace.energy).sum())
    counts = dict(observed=observed, gaps=len(trace.observed) - observed, energy_slots=valid,
                  unusable_channel_rows=int(trace.flags[CHANNEL].sum()),
                  candidate_interruption=int(trace.flags[INTERRUPTION].sum()),
                  inconsistent_supply=int(trace.flags[SUPPLY].sum()),
                  positive_energy_zero_current=int(trace.flags[CONFLICT].sum()))
    for name, values in (("voltage", trace.voltage), ("frequency", trace.frequency),
                         ("current", trace.current), ("energy", trace.energy)):
        counts[name + "_zero"] = int(np.sum(values == 0))
        counts[name + "_usable"] = int(np.isfinite(values).sum())
    return dict(counts=counts, observed_kwh=energy if valid else None,
                mean_active_kw=average_active_kw(energy, 180 * valid) if valid else None)


def summarize(events, eligible):
    durations = [row["minutes"] for row in events]
    minutes = sum(durations)
    by_severity = Counter(row["severity"] for row in events)
    duration_by_severity = Counter()
    for row in events:
        duration_by_severity[row["severity"]] += row["minutes"]
    return dict(
        events=len(events), meters=len({e["meter"] for e in events}), minutes=minutes,
        share_of_positive_slots_pct=100 * minutes / (3 * eligible) if eligible else None,
        median_minutes=float(np.median(durations)) if durations else None,
        p95_minutes=int(np.percentile(durations, 95, method="inverted_cdf")) if durations else None,
        max_minutes=max(durations, default=None), severity=dict(by_severity),
        minutes_by_severity=dict(duration_by_severity),
        quality_flagged_events=sum(e["quality_flagged"] for e in events),
        excess_unit_minutes=sum(e["excess_unit_minutes"] for e in events),
        peak=max(events, key=lambda e: e["peak_excess"], default=None),
        longest=max(events, key=lambda e: e["minutes"], default=None),
    )


def evaluate_district(name, prior, accepted, writer):
    grouped = {kind: [] for kind in KINDS}
    totals, meters = Counter(), {}
    for alias, trace in traces(name, prior):
        profile = meter_inventory(trace)
        totals.update(profile["counts"])
        by_kind = Counter()
        for event in deviation_events(trace):
            kind = event["kind"]
            row = dict(district=name, meter=alias, **event)
            grouped[kind].append(row)
            by_kind[kind] += row["minutes"]
            writer.writerow(row)
        profile["deviation_minutes"] = dict(by_kind)
        meters[alias] = profile
    if (len(meters) != accepted["meter_count"] or totals["observed"] != accepted["observed_slots"]
            or totals["gaps"] != accepted["missing_slots"]):
        raise ValueError("Phase 8.2 coverage changed")
    results = {}
    for kind, events in grouped.items():
        channel = "frequency" if "frequency" in kind else "voltage"
        eligible = totals[channel + "_usable"] - totals[channel + "_zero"]
        stats = summarize(events, eligible)
        counts = accepted["distribution"][kind]
        if (stats["events"] != counts["events"] or stats["minutes"] != 3 * counts["slots"]
                or stats["meters"] != counts["meters"] or stats["severity"] != counts["severity"]):
            raise ValueError(f"Phase 8.2 discrepancy for {name}/{kind}")
        results[kind] = stats
    energy = sum(m["observed_kwh"] for m in meters.values() if m["observed_kwh"] is not None)
    slots = totals["energy_slots"]
    return dict(source=SOURCES[name].value, meter_count=len(meters), counts=dict(totals),
                observed_kwh=energy if slots else None,
                mean_active_kw_per_observed_meter_slot=average_active_kw(energy, 180 * slots) if slots else None,
                deviations=results, meters=meters)


def main():
    accepted = read_summary()
    files = verify_sources(PILOT)["files"]
    hashes = {key: entry["sha256"] for key, entry in files.items()}
    if hashes != accepted["input_sha256"]:
        raise ValueError("CEEW inputs differ from the accepted event archive")
    prior = json.loads((PILOT.parent / "phase-6-4b-preprocessing/results.json").read_bytes())["districts"]
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path = DIRECTORY / "deviation_events.csv.gz"
    temp = path.with_suffix(".tmp")
    districts = {}
    with temp.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
        with io.TextIOWrapper(zipped, newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=[
                "district", "meter", "kind", "start", "end_exclusive", "minutes", "severity", "repeated",
                "unit", "nominal", "limit", "extreme", "delta", "delta_pct", "peak_excess",
                "excess_unit_minutes", "quality_flagged",
            ])
            writer.writeheader()
            for name in SOURCES:
                districts[name] = evaluate_district(name, prior[name], accepted["districts"][name], writer)
                print("Reconciled", name, flush=True)
    report = dict(schema=SCHEMA, source=FIELD, is_simulated=False, districts=districts,
                  policy=asdict(Policy()), input_sha256=hashes, events_sha256=sha256(temp),
                  unavailable=UNAVAILABLE,
                  notice="Three-minute reported values. Duration is observed coverage. No verified faults.")
    temp.replace(path)
    print("Field snapshot", save_snapshot(DIRECTORY / "field.json", report))


if __name__ == "__main__":
    main()
