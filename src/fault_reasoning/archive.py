"""Local, read-only retrieval of previously computed reasoning cases."""
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import zlib

from src.electrical.archive import sha256 as file_hash

from .model import SOURCES_BY_GROUP


DIRECTORY = Path(__file__).resolve().parents[2] / "artifacts/electrical-diagnostics/phase-9-1"
SCHEMA = "electrical-reasoning-v1"


@lru_cache(maxsize=4)
def _verify(path, modified, size, digest):
    if file_hash(path) != digest:
        raise ValueError("Case checksum mismatch")


def summary(directory):
    raw = (directory / "summary.json").read_bytes()
    if sha256(raw).hexdigest() != (directory / "summary.sha256").read_text(encoding="ascii"):
        raise ValueError("Summary checksum mismatch")
    result = json.loads(raw)
    if result["schema"] != SCHEMA or result["sources"] != SOURCES_BY_GROUP:
        raise ValueError("Unsupported evidence archive")
    path = directory / "cases.sqlite3"
    stat = path.stat()
    _verify(path, stat.st_mtime_ns, stat.st_size, result["case_sha256"])
    return result


def page(directory, group, *, run=None, equipment=None, hypothesis=None, outcome=None,
         after=0, limit=25, identifier=None):
    source = SOURCES_BY_GROUP[group]
    where = ["source=?", "id>?"]
    args = [source, after]
    for key, value in (("run", run), ("equipment", equipment), ("outcome", outcome), ("id", identifier)):
        if value is not None:
            where.append(key + "=?")
            args.append(value)
    if hypothesis is not None:
        where.append("id IN (SELECT case_id FROM findings WHERE kind=?)")
        args.append(hypothesis)
    query = "SELECT id,payload FROM cases WHERE " + " AND ".join(where) + " ORDER BY id LIMIT ?"
    uri = (directory / "cases.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute(query, (*args, limit + 1)).fetchall()
    items = []
    for number, payload in rows[:limit]:
        case = json.loads(zlib.decompress(payload))
        if case["scope"]["source"] != source or case["scope"]["is_simulated"] != (group in ("network", "power_quality")):
            raise ValueError("Mixed case sources")
        items.append(dict(id=number, **case))
    return dict(source=source, cases=items, next_after=items[-1]["id"] if len(rows) > limit else None)
