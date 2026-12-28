"""Reproducible case generation. Feeders and undated power fixtures never enter the field stream."""
from collections import Counter
from contextlib import closing
import json
import sqlite3
import zlib

from src.electrical.archive import sha256
from src.electrical.quality_snapshot import save_snapshot

from .archive import DIRECTORY, SCHEMA
from .field import field_cases
from .guidance import GUIDES
from .model import SOURCES_BY_GROUP
from .scenarios import network_cases, quality_cases


NOTICE = ("Review hypotheses only. Severity describes review priority. "
          "No probability, confirmed fault or attribution of theft.")


def records():
    yield from field_cases()
    for group, cases in (("network", network_cases), ("power_quality", quality_cases)):
        for case in cases():
            yield group, case


def build(directory=DIRECTORY):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "building.sqlite3"
    stats = {g: dict(cases=0, outcomes=Counter(), hypotheses=Counter(), simultaneous=0,
                     examples={}, scenario_cases={}) for g in SOURCES_BY_GROUP}
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            DROP TABLE IF EXISTS cases;
            DROP TABLE IF EXISTS findings;
            CREATE TABLE cases(id INTEGER PRIMARY KEY, source TEXT, run TEXT, equipment TEXT,
                               outcome TEXT, payload BLOB);
            CREATE TABLE findings(kind TEXT, case_id INTEGER, PRIMARY KEY(kind,case_id)) WITHOUT ROWID;
        """)
        for group, case in records():
            scope = case["scope"]
            if scope["source"] != SOURCES_BY_GROUP[group]:
                raise ValueError("Unexpected source")
            outcome = case["outcome"]
            payload = zlib.compress(json.dumps(case, separators=(",", ":"), allow_nan=False).encode(), 1)
            number = db.execute("INSERT INTO cases VALUES(NULL,?,?,?,?,?)",
                                (scope["source"], scope["run"], scope["equipment"], outcome, payload)).lastrowid
            stats[group]["cases"] += 1
            stats[group]["outcomes"][outcome] += 1
            if scope["is_simulated"]:
                stats[group]["scenario_cases"][scope["run"]] = number
            findings = case["hypotheses"]
            stats[group]["simultaneous"] += int(len(findings) > 1)
            for item in findings:
                kind = item["hypothesis"]
                db.execute("INSERT INTO findings VALUES(?,?)", (kind, number))
                stats[group]["hypotheses"][kind] += 1
                stats[group]["examples"].setdefault(kind, number)
        db.execute("CREATE INDEX source_page ON cases(source,id)")
        db.execute("CREATE INDEX asset_page ON cases(source,equipment,id)")
        db.commit()
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid reasoning database")
    result = dict(schema=SCHEMA, notice=NOTICE, sources=SOURCES_BY_GROUP, groups=stats,
                  rules=sorted(GUIDES), case_sha256=sha256(path))
    path.replace(directory / "cases.sqlite3")
    print("Saved", save_snapshot(directory / "summary.json", result))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    build()
