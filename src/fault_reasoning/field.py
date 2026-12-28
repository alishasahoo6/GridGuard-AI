"""Align accepted 8.2 events and 8.4 deviation evidence only on exact meter windows."""
from contextlib import closing
import csv
from dataclasses import asdict
from datetime import datetime
import gzip
import hashlib
from itertools import groupby
import json
import sqlite3

from src.electrical.archive import ARCHIVE, read_summary, sha256
from src.electrical.diagnostics import CHANNEL, CONFLICT, INTERRUPTION, RECOVERY, SUPPLY
from src.electrical.quality_snapshot import DIRECTORY, FIELD as FIELD_SNAPSHOT, read_snapshot

from .engine import FIELD_POLICY, reason
from .model import FIELD, Scope, canonical


DEVIATIONS = {"undervoltage": "V", "overvoltage": "V", "low_frequency": "Hz", "high_frequency": "Hz"}


def _deviations(path):
    index = {}
    with gzip.open(path, "rt", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = tuple(row[k] for k in ("district", "meter", "start", "end_exclusive", "kind"))
            if key in index or DEVIATIONS[key[-1]] != row["unit"]:
                raise ValueError("Duplicate or incorrectly dimensioned deviation")
            index[key] = (float(row["extreme"]), float(row["limit"]), float(row["excess_unit_minutes"]))
    return index


def _channels(evidence, slots):
    observed = evidence["observed_slots"]
    if observed not in (0, slots):
        raise ValueError("Invalid event coverage")
    result = dict(observed=observed)
    for channel, key in (("voltage_v", "voltage"), ("current_a", "current"), ("frequency_hz", "frequency"),
                         ("energy_kwh", "energy")):
        summary = evidence[channel]
        if summary is None:
            continue
        if not 0 < summary["slots"] <= observed:
            raise ValueError("Inconsistent channel coverage")
        if summary["slots"] < observed:
            continue
        if key == "energy":
            result[key] = summary["observed_sum"]
        else:
            result[key + "_min"], result[key + "_max"] = summary["min"], summary["max"]
    flags = evidence["quality_counts"]
    result.update(supply_conflicts=flags.get(SUPPLY, 0), zero_current_conflicts=flags.get(CONFLICT, 0),
                  invalid_channels=flags.get(CHANNEL, 0))
    return result


def field_cases():
    archive = read_summary()
    quality = read_snapshot(FIELD_SNAPSHOT)
    path = DIRECTORY / "deviation_events.csv.gz"
    if (archive["input_sha256"] != quality["input_sha256"] or archive["policy"] != quality["policy"]
            or quality["policy"] != asdict(FIELD_POLICY) or sha256(path) != quality["events_sha256"]):
        raise ValueError("Field archives disagree in provenance, policy or integrity")
    fingerprint = hashlib.sha256((archive["events_sha256"] + quality["events_sha256"]).encode()).hexdigest()
    deviations = _deviations(path)
    previous_zero_end = {}
    sql = """SELECT district, meter, start, end_exclusive, kind, id, minutes, evidence, repeated
             FROM events ORDER BY district, meter, start, end_exclusive, id"""
    with closing(sqlite3.connect((ARCHIVE / "events.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for key, group in groupby(db.execute(sql), key=lambda row: row[:4]):
            district, meter, start, end = key
            scope = Scope(FIELD[district], district, meter, fingerprint,
                          datetime.fromisoformat(start), datetime.fromisoformat(end))
            if meter not in quality["districts"][district]["meters"]:
                raise ValueError("Meter alias missing from the field inventory")
            minutes = (scope.end - scope.start).total_seconds() / 60
            values, originals, extra = None, {}, {}
            repeated = False
            for _, _, _, _, kind, identifier, duration, raw, repeat in group:
                if kind in originals or minutes != duration:
                    raise ValueError("Duplicated event or inconsistent duration")
                originals[kind] = identifier
                evidence = json.loads(raw)
                channels = _channels(evidence, int(minutes / 3))
                if values is not None and values != channels:
                    raise ValueError("Contradictory copies of a meter window")
                values = channels
                repeated |= bool(repeat)
                if kind in DEVIATIONS:
                    peak, limit, excess = deviations.pop((*key, kind))
                    quantity = "voltage" if DEVIATIONS[kind] == "V" else "frequency"
                    side = "_min" if kind in ("undervoltage", "low_frequency") else "_max"
                    if peak != values[quantity + side] or limit != evidence["cutoff"]:
                        raise ValueError("Deviation and event measurements disagree")
                    extra[quantity + "_excess"] = excess
                if kind == "abnormal_current":
                    cutoff = archive["districts"][district]["current_profiles"][meter]["upper_a"]
                    if cutoff is None or evidence["cutoff"] != cutoff:
                        raise ValueError("Unverified meter-specific current threshold")
                    extra["current_fence"] = cutoff
            point = district, meter
            if INTERRUPTION in originals:
                if not values["observed"] or any(values.get(k) != 0 for k in
                        ("voltage_max", "current_max", "frequency_max", "energy")):
                    raise ValueError("Invalid interruption evidence")
                previous_zero_end[point] = end
            if RECOVERY in originals:
                if previous_zero_end.get(point) != start or minutes != 3:
                    raise ValueError("Recovery lacks an adjacent interruption")
                extra["previous_all_zero"] = True
            case = reason(canonical(scope, **values, repeated=repeated, archive_window=True),
                          canonical(scope, **extra))
            case["event_ids"] = originals
            yield district, case
    if deviations:
        raise ValueError("Unmatched power quality events")
