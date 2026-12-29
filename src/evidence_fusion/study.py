"""Replay Phase 8 against Phase 9.1, then write deterministic, source-separated ledgers."""
from collections import Counter
import csv
import gzip
from hashlib import sha256
import io

from src.electrical.quality_snapshot import save_snapshot
from src.fault_reasoning import archive as reasoning
from src.fault_reasoning.model import SOURCES_BY_GROUP
from src.fault_reasoning.study import records

from .archive import DIRECTORY, NOTICE, SCHEMA, VARIANTS, policies
from .engine import _ordered, _replay
from .rubric import DEFAULT


TERMS = ("support", "persistence", "contradiction", "uncertainty", "missing")


def _cases(group):
    after = 0
    while after is not None:
        result = reasoning.page(reasoning.DIRECTORY, group, after=after, limit=512)
        yield from result["cases"]
        after = result["next_after"]


def _profile(rows):
    return {h["hypothesis"]: (h["strength"]["points"], h["strength"]["band"], h["rank"]) for h in rows}


def _sensitivity(prepared, rows, changes):
    baseline = _profile(rows)
    for label, policy in VARIANTS.items():
        _, other = _ordered(prepared, policy)
        current = _profile(other)
        counts = changes[label]
        counts["points_changed"] += int(any(current[k][0] != b[0] for k, b in baseline.items()))
        counts["band_changed"] += int(any(current[k][1] != b[1] for k, b in baseline.items()))
        counts["rank_changed"] += int(any(current[k][2] != b[2] for k, b in baseline.items()))
        counts["top_set_changed"] += int(any((current[k][2] == 1) != (b[2] == 1)
                                             for k, b in baseline.items()))


def _write_group(group, accepted, target):
    stats = dict(cases=0, outcomes=Counter(), bands=Counter(), first=Counter(), simultaneous=0,
                 tied_first=0, examples={}, scenario_cases={},
                 sensitivity={name: Counter() for name in VARIANTS})
    with gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0) as stream, \
            io.TextIOWrapper(stream, encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        header = ["case_id", "outcome", "hypothesis", "rank", "severity", "band", "points", "family", *TERMS]
        writer.writerow(header)
        for case in _cases(group):
            number = case.pop("id")
            if next(accepted, None) != (group, case):
                raise ValueError(f"Phase 8 replay differs from reasoning case {number}")
            prepared = _replay(case)
            outcome, rows = _ordered(prepared, DEFAULT)
            # The API reuses the accepted database's outcome index for pagination.
            if outcome != case["outcome"]:
                raise ValueError("Outcome differs from the indexed reasoning case")
            stats["cases"] += 1
            stats["outcomes"][outcome] += 1
            stats["simultaneous"] += int(len(rows) > 1)
            tied = sum(h["rank"] == 1 for h in rows) > 1
            stats["tied_first"] += int(tied)
            if case["scope"]["is_simulated"]:
                stats["scenario_cases"][case["scope"]["run"]] = number
            examples = stats["examples"]
            examples.setdefault(outcome, number)
            if tied:
                examples.setdefault("tied_first", number)
            if not rows:
                writer.writerow([number, outcome] + [""] * (len(header) - 2))
            for h in rows:
                name, s = h["hypothesis"], h["strength"]
                stats["bands"][s["band"]] += 1
                if h["rank"] == 1:
                    stats["first"][name] += 1
                if s["terms"]["contradiction"]:
                    examples.setdefault("contradiction", number)
                if h["rank"] == 2:
                    examples.setdefault("distinct_ranks", number)
                writer.writerow([number, outcome, name, h["rank"], h["severity"], s["band"],
                                 s["points"], s["family"], *(s["terms"][key] for key in TERMS)])
            _sensitivity(prepared, rows, stats["sensitivity"])
    return stats


def build(directory=DIRECTORY):
    prior = reasoning.summary(reasoning.DIRECTORY)
    accepted = records()
    directory.mkdir(parents=True, exist_ok=True)
    report = dict(schema=SCHEMA, sources=SOURCES_BY_GROUP, case_sha256=prior["case_sha256"],
                  policies=policies(), notice=NOTICE, groups={})
    # Buffer only compressed ledgers (under 0.5 MB for this study). Publish
    # after every comparison succeeds, with the checksum manifest last.
    ledgers = {}
    for group in SOURCES_BY_GROUP:
        with io.BytesIO() as target:
            data = _write_group(group, accepted, target)
            ledgers[group] = target.getvalue()
        if data["cases"] != prior["groups"][group]["cases"]:
            raise ValueError("Incomplete group replay")
        data["ledger_sha256"] = sha256(ledgers[group]).hexdigest()
        report["groups"][group] = data
    if next(accepted, None) is not None:
        raise ValueError("Unmatched input cases")
    for group, body in ledgers.items():
        temp = directory / (group + ".tmp")
        temp.write_bytes(body)
        temp.replace(directory / (group + ".csv.gz"))
    save_snapshot(directory / "summary.json", report)
    return report


if __name__ == "__main__":
    for group, stats in build()["groups"].items():
        print(group, stats["cases"], "cases,", stats["tied_first"], "tied first")
