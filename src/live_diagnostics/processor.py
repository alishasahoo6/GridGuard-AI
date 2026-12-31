"""Replayable diagnostic projection. The MQTT database remains strictly read-only here."""
from contextlib import closing, contextmanager
import json
from dataclasses import asdict
from pathlib import Path
import sqlite3
from threading import Event, Thread

from src.telemetry.journal import snapshot, utc_ms
from src.telemetry.receiver import Receiver
from src.telemetry.schema import STREAM

from .engine import HISTORY, aggregate, boundary, diagnose, digest, encode, measure
from .lifecycle import update


FORMAT = 103
SCHEMA = """
CREATE TABLE progress (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                       registry TEXT NOT NULL, cursor INTEGER NOT NULL);
CREATE TABLE meters (device TEXT PRIMARY KEY, next_sequence INTEGER NOT NULL);
CREATE TABLE measurements (
    id INTEGER PRIMARY KEY, device TEXT NOT NULL, first_seq INTEGER NOT NULL,
    last_seq INTEGER NOT NULL, body TEXT NOT NULL, UNIQUE(device,first_seq)
);
CREATE INDEX meter_samples ON measurements(device,id);
CREATE TABLE investigations (
    id INTEGER PRIMARY KEY, device TEXT NOT NULL, start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL,
    outcome TEXT NOT NULL, quality TEXT NOT NULL, slot TEXT NOT NULL, reasoning TEXT NOT NULL,
    report TEXT NOT NULL, UNIQUE(device,start_ms)
);
CREATE INDEX meter_investigations ON investigations(device,id);
CREATE TABLE diagnostic_events (
    id INTEGER PRIMARY KEY, device TEXT NOT NULL, kind TEXT NOT NULL, hypothesis TEXT,
    start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL, status TEXT NOT NULL, severity TEXT NOT NULL,
    first_report INTEGER NOT NULL, last_report INTEGER NOT NULL, closed_by INTEGER,
    UNIQUE(device,kind,start_ms)
);
CREATE UNIQUE INDEX one_event ON diagnostic_events(device,kind) WHERE status='active';
CREATE INDEX meter_events ON diagnostic_events(device,id);
CREATE TABLE alerts (
    id INTEGER PRIMARY KEY, device TEXT NOT NULL, hypothesis TEXT NOT NULL,
    state TEXT NOT NULL, severity TEXT NOT NULL, opened_ms INTEGER NOT NULL,
    active_since_ms INTEGER NOT NULL, last_seen_ms INTEGER NOT NULL,
    first_report INTEGER NOT NULL, last_report INTEGER NOT NULL, hits INTEGER NOT NULL,
    recovered_ms INTEGER, recovery_report INTEGER
);
CREATE UNIQUE INDEX one_alert ON alerts(device,hypothesis) WHERE state!='recovered';
CREATE INDEX meter_alerts ON alerts(device,id);
CREATE TABLE transitions (
    alert_id INTEGER NOT NULL REFERENCES alerts(id), source_id INTEGER NOT NULL, at_ms INTEGER NOT NULL,
    state TEXT NOT NULL, severity TEXT NOT NULL, PRIMARY KEY(alert_id,source_id)
);
"""


def diagnostics_path(source):
    source = Path(source)
    return source.with_name(source.stem + "-diagnostics.sqlite3")


def _registry(source):
    plans = {}
    for device, raw in source.execute("SELECT device,checkpoint FROM devices"):
        plan = Receiver.restore(json.loads(raw)).schedule
        if plan.identity.source != STREAM or plan.identity.device_id != device:
            raise ValueError("Nonvirtual diagnostic registry")
        plans[device] = plan
    if not plans:
        raise ValueError("No provisioned meters")
    return plans


def _signature(plans):
    return digest({k: asdict(v) for k, v in plans.items()})


def _check(db, plans):
    if db.execute("PRAGMA user_version").fetchone()[0] != FORMAT:
        raise ValueError("Diagnostic database format mismatch")
    row = db.execute("SELECT registry,cursor FROM progress WHERE singleton=1").fetchone()
    if not row or row[0] != _signature(plans):
        raise ValueError("Diagnostic session mismatch")
    return row[1]


def _apply(db, plan, event):
    device = event["device"]
    item = measure(plan, event)
    key = event["id"]
    if db.execute("""UPDATE meters SET next_sequence=? WHERE device=? AND next_sequence=?""",
                  (item["last_seq"] + 1, device, item["first_seq"])).rowcount != 1:
        raise ValueError("Missing or overlapping journal boundary")
    db.execute("INSERT INTO measurements VALUES (?,?,?,?,?)",
               (key, device, item["first_seq"], item["last_seq"], encode(item)))
    bounds = boundary(plan, item)
    if bounds is None:
        if item["kind"] == "gap" or "unusable_time" in item["flags"]:
            update(db, device, key, disrupted_ms=item["start_ms"])
        return
    rows = [json.loads(r[0]) for r in db.execute(
        """SELECT body FROM measurements WHERE device=? AND first_seq BETWEEN ? AND ?
           ORDER BY first_seq""", (device, bounds["first_seq"], bounds["last_seq"]))]
    slot = aggregate(plan, bounds, rows)
    previous = db.execute("""SELECT slot FROM investigations WHERE device=? ORDER BY id DESC LIMIT ?""",
                          (device, HISTORY)).fetchall()
    history = [json.loads(r[0]) for r in reversed(previous)]
    case, report = diagnose(plan, slot, history)
    db.execute("INSERT INTO investigations VALUES (?,?,?,?,?,?,?,?,?)",
               (key, device, slot["start_ms"], slot["end_ms"], case["outcome"], slot["quality"],
                encode(slot), encode(case), report))
    update(db, device, key, slot, case)


class Processor:
    """One ordered consumer per fleet. An interrupted batch replays in full."""

    def __init__(self, source):
        self.source = Path(source)
        with snapshot(self.source) as db:
            self.plans = _registry(db)
        self.db = sqlite3.connect(diagnostics_path(source), timeout=5)
        self.db.row_factory = sqlite3.Row
        try:
            if not self.db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                self.db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
                self.db.execute(f"PRAGMA user_version={FORMAT}")
                self.db.execute("INSERT INTO progress VALUES (1,?,0)", (_signature(self.plans),))
                self.db.executemany("INSERT INTO meters VALUES (?,0)", [(k,) for k in self.plans])
                self.db.commit()
            self.cursor = _check(self.db, self.plans)
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def process(self, limit=32):
        if not 1 <= limit <= 256:
            raise ValueError("Invalid diagnostic batch size")
        with snapshot(self.source) as journal:
            batch = journal.execute("SELECT * FROM events WHERE id>? ORDER BY id LIMIT ?",
                                    (self.cursor, limit)).fetchall()
        if not batch:
            return []
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("UPDATE progress SET cursor=? WHERE singleton=1 AND cursor=?",
                          (batch[-1]["id"], self.cursor)).rowcount != 1:
                raise RuntimeError("Concurrent diagnostic consumer")
            for event in batch:
                if event["kind"] != "heartbeat":
                    _apply(db, self.plans[event["device"]], event)
        self.cursor = batch[-1]["id"]
        return batch


class Worker:
    """Poll committed rows off the Paho network loop. Drain available work on a clean stop."""

    def __init__(self, source, on_commit=None):
        self.source = source
        self.on_commit = on_commit
        self.stop = Event()
        self.ready = Event()
        self.error = None
        self.thread = Thread(target=self._run, name="virtual-diagnostics", daemon=True)

    def _run(self):
        try:
            with closing(Processor(self.source)) as processor:
                self.ready.set()
                while True:
                    batch = processor.process()
                    if batch:
                        if self.on_commit:
                            self.on_commit(batch)
                    elif self.stop.is_set():
                        return
                    else:
                        self.stop.wait(.02)
        except Exception as exc:
            self.error = exc
            self.ready.set()

    def check(self):
        if self.error:
            raise RuntimeError("Virtual diagnostic worker failed") from self.error

    def __enter__(self):
        self.thread.start()
        self.ready.wait()
        self.check()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        if not exc[0]:
            self.check()


@contextmanager
def view(source):
    """Match the API snapshot to the exact fleet that produced it."""
    uri = diagnostics_path(source).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        with snapshot(source) as journal:
            plans = _registry(journal)
            cursor = _check(db, plans)
            pending = journal.execute("SELECT COUNT(*) FROM events WHERE id>?", (cursor,)).fetchone()[0]
        yield db, plans, dict(cursor=cursor, pending_journal_events=pending, as_of_ms=utc_ms())
