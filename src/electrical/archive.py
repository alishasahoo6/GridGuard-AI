"""Read the local CEEW diagnostic snapshot without importing preprocessing or scoring."""
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3

from .energy import Source

ARCHIVE = Path(__file__).resolve().parents[2] / "artifacts/electrical-diagnostics/phase-8-2"
SOURCES = {"bareilly": Source.CEEW_BAREILLY, "mathura": Source.CEEW_MATHURA}
SCHEMA = "ceew-three-minute-events-v1"


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@lru_cache(maxsize=4)
def _verify(path: Path, modified_ns: int, size: int, expected: str):
    if sha256(path) != expected:
        raise ValueError("Event snapshot checksum mismatch")


def read_summary(directory: Path = ARCHIVE) -> dict:
    manifest = json.loads((directory / "manifest.json").read_bytes())
    raw = (directory / "summary.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["summary_sha256"]:
        raise ValueError("Summary checksum mismatch")
    summary = json.loads(raw)
    if (summary["schema"] != SCHEMA or set(summary["districts"]) != set(SOURCES)
            or any(summary["districts"][name]["source"] != source.value
                   for name, source in SOURCES.items())):
        raise ValueError("Expected both real CEEW districts")
    path = directory / "events.sqlite3"
    stat = path.stat()
    _verify(path, stat.st_mtime_ns, stat.st_size, summary["events_sha256"])
    return summary


def event_record(row: sqlite3.Row, summary: dict) -> dict:
    event = dict(row)
    event["evidence"] = json.loads(event["evidence"])
    event["repeated"] = bool(event["repeated"])
    event.update(summary["guidance"][event["kind"]])
    return event


def read_events(directory: Path, summary: dict, district: str, *, kind=None, meter=None,
                repeated=None, severity=None, after=0, limit=50) -> dict:
    """Keyset pagination in immutable local event ID order, filtered before limiting."""
    where = ["district = ?", "id > ?"]
    params = [district, after]
    for column, value in (("kind", kind), ("meter", meter), ("repeated", repeated),
                          ("severity", severity)):
        if value is not None:
            where.append(column + " = ?")
            params.append(value)
    sql = "SELECT * FROM events WHERE " + " AND ".join(where) + " ORDER BY id LIMIT ?"
    uri = (directory / "events.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(sql, (*params, limit + 1)).fetchall()
    items = [event_record(row, summary) for row in rows[:limit]]
    return dict(source=SOURCES[district].value, events=items,
                next_after=items[-1]["id"] if len(rows) > limit else None)
