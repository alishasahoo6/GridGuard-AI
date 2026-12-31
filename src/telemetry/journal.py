"""Transactional virtual fleet journal. Only MQTT delivery can finalize observations."""
from contextlib import contextmanager, closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
from threading import Lock
from time import time_ns

from .adapters import deliver
from .broker import ROOT
from .receiver import Gap, Receiver
from .schema import STREAM, decode


DATABASE = Path(__file__).resolve().parents[2] / "database/virtual-telemetry.sqlite3"
FORMAT = 102
QUEUE_LIMIT = 64
SCHEMA = """
CREATE TABLE devices (
    device TEXT PRIMARY KEY, checkpoint TEXT NOT NULL,
    last_reading INTEGER NOT NULL DEFAULT -1, last_heartbeat INTEGER NOT NULL DEFAULT -1
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    device TEXT NOT NULL REFERENCES devices(device),
    kind TEXT NOT NULL CHECK(kind IN ('reading','heartbeat','gap')),
    first_seq INTEGER NOT NULL, last_seq INTEGER NOT NULL,
    received_ms INTEGER, effective_ms INTEGER NOT NULL, finalized_ms INTEGER NOT NULL,
    flags TEXT NOT NULL, packet BLOB,
    UNIQUE (device,kind,first_seq)
);
CREATE INDEX device_events ON events(device,id);
CREATE TABLE counts (status TEXT PRIMARY KEY, total INTEGER NOT NULL);
CREATE TABLE outbox (
    device TEXT NOT NULL REFERENCES devices(device), kind TEXT NOT NULL,
    sequence INTEGER NOT NULL, packet BLOB NOT NULL,
    PRIMARY KEY (device,kind,sequence)
);
"""


def utc_ms():
    return time_ns() // 1_000_000


def _state(receiver):
    return json.dumps(receiver.checkpoint(), separators=(",", ":"), allow_nan=False)


def _restore(device, state):
    receiver = Receiver.restore(json.loads(state))
    identity = receiver.schedule.identity
    if not identity.virtual_ac or device != identity.device_id:
        raise ValueError("Virtual telemetry store identity mismatch")
    return receiver


def _check(db):
    if db.execute("PRAGMA user_version").fetchone()[0] != FORMAT:
        raise ValueError("Unexpected telemetry database format")


def _count(db, status, number=1):
    if number:
        db.execute("""INSERT INTO counts VALUES (?,?)
                      ON CONFLICT(status) DO UPDATE SET total=total+excluded.total""", (status, number))


class Journal:
    """Serialize timer, producer and subscriber transactions. No in-memory commit ahead of SQLite."""

    def __init__(self, path=DATABASE):
        self._recent_states = {}
        self.lock = Lock()
        self.db = sqlite3.connect(path, timeout=5, check_same_thread=False)
        try:
            if not self.db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                self.db.executescript(f"BEGIN IMMEDIATE;\n{SCHEMA}PRAGMA user_version={FORMAT}; COMMIT;")
            _check(self.db)
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self._recent_states.clear()
        self.db.close()

    def _receiver(self, key, state):
        # SQLite remains authoritative, including after a rollback or another writer.
        # Never hand out the mutable instance held by the cache.
        saved = self._recent_states.get(key)
        if saved is not None and saved[0] == state:
            return saved[1].fork()
        return _restore(key, state)

    def _remember(self, key, state, rx):
        if key not in self._recent_states and len(self._recent_states) >= 64:
            self._recent_states.pop(next(iter(self._recent_states)))
        self._recent_states[key] = (state, rx)

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield self.db

    def provision(self, schedules):
        """An existing fleet resumes its original epoch, session IDs and timing policy."""
        with self.transaction() as db:
            saved = {device: _restore(device, state).schedule
                     for device, state in db.execute("SELECT device,checkpoint FROM devices")}
            if saved and set(saved) != set(schedules):
                raise ValueError("Use the original fleet size or a fresh virtual database")
            for device, plan in schedules.items():
                if not plan.identity.virtual_ac or plan.identity.device_id != device:
                    raise ValueError("Only provisioned virtual meters are permitted")
                if saved:
                    old = saved[device]
                    if (old.identity.origin != plan.identity.origin or
                            any(getattr(old, key) != getattr(plan, key) for key in asdict(plan)
                                if key not in ("identity", "first_end_ms"))):
                        raise ValueError("Incompatible schedule for saved fleet")
                else:
                    db.execute("INSERT INTO devices(device,checkpoint) VALUES (?,?)",
                               (device, _state(Receiver(plan))))
        return saved or schedules

    def cursors(self):
        with self.lock:
            return {key: (a, b) for key, a, b in self.db.execute(
                "SELECT device,last_reading,last_heartbeat FROM devices")}

    def stage(self, packet):
        """Save publisher progress and immutable retry bytes together before transmission."""
        with self.transaction() as db:
            return self._stage(db, packet)

    @staticmethod
    def _stage(db, packet):
        key = packet.identity.device_id
        column = "last_reading" if packet.kind == "reading" else "last_heartbeat"
        row = db.execute(f"SELECT checkpoint,{column} FROM devices WHERE device=?", (key,)).fetchone()
        # Staging only needs the provisioned schedule, not the pending/recent packet cache.
        plan = json.loads(row[0])["schedule"] if row else None
        if (not plan or not packet.identity.virtual_ac or plan["identity"] != asdict(packet.identity)
                or (packet.kind == "reading" and (packet.interval_ms != plan["interval_ms"]
                    or packet.sequence > plan["last_sequence"]
                    or any(m.name not in plan["channels"] for m in packet.samples)))):
            raise ValueError("Unprovisioned publisher")
        if packet.sequence <= row[1]:
            return False
        if packet.kind == "heartbeat":
            # An offline heartbeat that has aged past its acceptance deadline
            # cannot establish fresh contact on reconnect.
            for sequence, raw in db.execute(
                    "SELECT sequence,packet FROM outbox WHERE device=? AND kind='heartbeat'",
                    (key,)).fetchall():
                if packet.timestamp_ms - decode(raw).timestamp_ms > plan["heartbeat_ms"]:
                    db.execute("DELETE FROM outbox WHERE device=? AND kind='heartbeat' AND sequence=?",
                               (key, sequence))
                    _count(db, "expired_heartbeat")
        if db.execute("SELECT COUNT(*) FROM outbox WHERE device=?", (key,)).fetchone()[0] >= QUEUE_LIMIT:
            _count(db, "outbox_full")
            return False
        db.execute("INSERT INTO outbox VALUES (?,?,?,?)", (key, packet.kind, packet.sequence, packet.encode()))
        db.execute(f"UPDATE devices SET {column}=? WHERE device=?", (packet.sequence, key))
        return True

    def outstanding(self):
        with self.lock:
            return [decode(row[0]) for row in self.db.execute(
                "SELECT packet FROM outbox ORDER BY device,kind,sequence")]

    def _save(self, db, key, rx, events, now):
        for event in events:
            if isinstance(event, Gap):
                values = ("gap", event.first, event.last, None, event.first_end_ms, '["missing"]', None)
                # A sealed gap can never be replaced by a retry. Retire only its exact range
                # in the same transaction, leaving every still-recoverable packet queued.
                expired = db.execute("""DELETE FROM outbox WHERE device=? AND kind='reading'
                                        AND sequence BETWEEN ? AND ?""", (key, event.first, event.last))
                _count(db, "expired_at_gap", expired.rowcount)
            else:
                p = event.packet
                values = (p.kind, p.sequence, p.sequence, event.received_ms, event.effective_ms,
                          json.dumps(event.flags), p.encode())
            db.execute("""INSERT INTO events(device,finalized_ms,kind,first_seq,last_seq,
                          received_ms,effective_ms,flags,packet) VALUES (?,?,?,?,?,?,?,?,?)""",
                       (key, now, *values))
        state = _state(rx)
        db.execute("UPDATE devices SET checkpoint=? WHERE device=?", (state, key))
        self._remember(key, state, rx)

    def advance(self, now=None):
        with self.transaction() as db:
            stamp = utc_ms() if now is None else now
            for key, state in db.execute("SELECT device,checkpoint FROM devices").fetchall():
                rx = self._receiver(key, state)
                events = rx.advance(stamp)
                if events:
                    self._save(db, key, rx, events, stamp)

    def receive(self, route, payload, *, qos, retained, now=None):
        """Commit the result, finalized events, retry removal and cursor as one unit."""
        with self.transaction() as db:
            stamp = utc_ms() if now is None else now
            if qos != 1 or retained:
                _count(db, "invalid_delivery")
                return "invalid_delivery"
            try:
                p = decode(payload)
            except ValueError:
                _count(db, "malformed")
                return "malformed"
            key = p.identity.device_id
            row = db.execute("SELECT checkpoint FROM devices WHERE device=?", (key,)).fetchone()
            if not row or not p.identity.virtual_ac:
                _count(db, "unprovisioned")
                return "unprovisioned"
            rx = self._receiver(key, row[0])
            # Clock rollback is a receiver failure. Do not acknowledge it as bad input.
            rx.health(stamp)
            try:
                receipt = deliver(rx, ROOT, route, payload, received_ms=stamp, retained=retained)
            except ValueError:
                _count(db, "unprovisioned")
                return "unprovisioned"
            status = receipt.status
            events = receipt.events
            if status == "heartbeat":
                events += (rx.last_heartbeat,)
            self._save(db, key, rx, events, stamp)
            _count(db, status)
            if status not in ("future", "outside_window"):
                db.execute("DELETE FROM outbox WHERE device=? AND kind=? AND sequence=? AND packet=?",
                           (key, p.kind, p.sequence, payload))
            return status


@contextmanager
def snapshot(path=DATABASE):
    """A read-only snapshot that never initializes or repairs a database."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=2,
                                 check_same_thread=False)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        _check(db)
        yield db


def overview(db, now=None):
    stamp = utc_ms() if now is None else now
    devices = []
    for key, state in db.execute("SELECT device,checkpoint FROM devices ORDER BY device"):
        rx = _restore(key, state)
        devices.append(dict(**asdict(rx.schedule.identity), interval_ms=rx.schedule.interval_ms,
                            **asdict(rx.health(stamp))))
    return dict(source=STREAM, is_simulated=True, as_of_ms=stamp, devices=devices,
                counts=dict(db.execute("SELECT status,total FROM counts")),
                queued=db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0])


def history(db, device, after=0, limit=50):
    row = db.execute("SELECT checkpoint FROM devices WHERE device=?", (device,)).fetchone()
    if not row:
        return None
    schedule = _restore(device, row[0]).schedule
    result = []
    for event in db.execute("SELECT * FROM events WHERE device=? AND id>? ORDER BY id LIMIT ?",
                            (device, after, limit)):
        item = dict(event)
        raw = item.pop("packet")
        if raw is not None:
            packet = decode(raw)
            if (packet.identity != schedule.identity or packet.kind != item["kind"]
                    or packet.sequence != item["first_seq"]):
                raise ValueError("Stored telemetry identity mismatch")
            item["measurements"] = json.loads(raw)["measurements"]
            item["timestamp_ms"] = packet.timestamp_ms
            item["clock_error_ms"] = packet.clock_error_ms
        item["flags"] = json.loads(item["flags"])
        result.append(item)
    return dict(**asdict(schedule.identity), is_simulated=True, interval_ms=schedule.interval_ms,
                events=result, next_after=result[-1]["id"] if result else after)
