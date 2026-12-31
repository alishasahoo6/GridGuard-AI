"""Durable, single-device DC receiver. No AC screens or operational scoring."""
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import re
import sqlite3
from threading import Lock

from .adapters import deliver, topic
from .broker import ROOT
from .journal import utc_ms
from .receiver import Gap, Receiver, Schedule
from .schema import DEVICE, INA219_DC, MOCK_DC, STREAM, UNITS, decode


PERIOD = 1000
HEARTBEAT = 5000
LATE_MS = 20_000
FORMAT = 104
UNAVAILABLE = ("frequency", "harmonics", "reactive_power", "power_factor")
SCHEMA = """
CREATE TABLE meter (
    id INTEGER PRIMARY KEY CHECK (id=1), device TEXT NOT NULL, source TEXT NOT NULL,
    origin TEXT NOT NULL, checkpoint TEXT
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY, session TEXT NOT NULL, kind TEXT NOT NULL,
    first_seq INTEGER NOT NULL, last_seq INTEGER NOT NULL, timestamp_ms INTEGER NOT NULL,
    received_ms INTEGER, flags TEXT NOT NULL, packet BLOB,
    voltage_v REAL, current_a REAL, power_w REAL, energy_kwh REAL,
    UNIQUE(session,kind,first_seq)
);
CREATE TABLE counts (status TEXT PRIMARY KEY, total INTEGER NOT NULL);
"""


def database(device, mock):
    _profile(device, mock)
    return Path(__file__).resolve().parents[2] / "database" / f"esp32-{device}.sqlite3"


def _profile(device, mock):
    pattern = r"MOCK_DC_[A-Z0-9]+" if mock else r"DC_[A-Z0-9]+"
    if type(mock) is not bool or not re.fullmatch(pattern, device) or len(device) > 32:
        raise ValueError("Invalid ESP32 account for this mode")
    return device, STREAM if mock else DEVICE, MOCK_DC if mock else INA219_DC


def _plan(identity, profile):
    if (identity.device_id, identity.source, identity.origin) != profile:
        raise ValueError("Unprovisioned ESP32")
    match = re.fullmatch(r"dc([1-9][0-9]{0,9})_([1-9][0-9]{12})", identity.session_id)
    if not match:
        raise ValueError("Invalid DC session")
    boot, start = map(int, match.groups())
    if boot > 2**32 - 1 or start < 1_735_689_600_000 or start % PERIOD:
        raise ValueError("Invalid boot generation or UTC origin")
    return boot, Schedule(identity, start, PERIOD, tuple(UNITS), capacity=32,
                          clock_tolerance_ms=250, lateness_ms=LATE_MS,
                          max_age_ms=LATE_MS + PERIOD, heartbeat_ms=HEARTBEAT)


def _validate(p, schedule):
    if p.kind == "heartbeat":
        delay = p.timestamp_ms - schedule.first_end_ms - p.sequence * HEARTBEAT
        if not 0 <= delay < HEARTBEAT:
            raise ValueError("Unexpected heartbeat time")
        return
    sample = {s.name: s for s in p.samples}
    if p.interval_ms != PERIOD or set(sample) != set(UNITS):
        raise ValueError("Unexpected DC channels or cadence")
    if sample["frequency"].value is not None or sample["frequency"].quality != "invalid":
        raise ValueError("DC has no frequency channel")
    for name, upper in (("voltage", 5.5), ("current", .2), ("energy", 1.1 * 1100 / 3.6e9)):
        entry = sample[name]
        if entry.value is None:
            if entry.quality == "ok":
                raise ValueError("Missing quality indication")
        elif entry.flags or entry.value > upper + 1e-15:
            raise ValueError("Outside DC profile")
    if sample["energy"].value is not None and (
            not p.sequence or any(sample[k].flags for k in ("voltage", "current"))):
        raise ValueError("Energy without usable endpoints")


def _persist(db, receiver, events):
    for event in events:
        if isinstance(event, Gap):
            row = (event.identity.session_id, "gap", event.first, event.last, event.first_end_ms,
                   None, '["missing"]', None, None, None, None, None)
        else:
            packet = event.packet
            v, a = event.usable("voltage"), event.usable("current")
            watts = v * a if v is not None and a is not None else None
            flags = list(event.flags)
            if packet.kind == "reading":
                flags.extend(f"{name}.unsupported" for name in UNAVAILABLE)
            row = (packet.identity.session_id, packet.kind, packet.sequence, packet.sequence,
                   event.effective_ms, event.received_ms, json.dumps(flags), packet.encode(),
                   v, a, watts, event.usable("energy"))
        db.execute("INSERT INTO events VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?)", row)
    db.execute("UPDATE meter SET checkpoint=? WHERE id=1",
               (json.dumps(receiver.checkpoint(), separators=(",", ":"), allow_nan=False),))


class DcJournal:
    """Allow only the provisioned account and mode, with an increasing NVS boot counter."""

    def __init__(self, path, device, *, mock):
        self.profile = _profile(device, mock)
        self.device = device
        self.lock = Lock()
        self.db = sqlite3.connect(path, timeout=5, check_same_thread=False)
        try:
            if not self.db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                self.db.executescript(f"BEGIN IMMEDIATE;\n{SCHEMA}PRAGMA user_version={FORMAT};")
                self.db.execute("INSERT INTO meter VALUES (1,?,?,?,NULL)", self.profile)
                self.db.commit()
            if (self.db.execute("PRAGMA user_version").fetchone()[0] != FORMAT or
                    self.db.execute("SELECT device,source,origin FROM meter WHERE id=1").fetchone() != self.profile):
                raise ValueError("Incompatible DC database or profile")
            self._restore()
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def _restore(self):
        raw, = self.db.execute("SELECT checkpoint FROM meter WHERE id=1").fetchone()
        if raw is None:
            return 0, None
        rx = Receiver.restore(json.loads(raw))
        generation, plan = _plan(rx.schedule.identity, self.profile)
        if rx.schedule != plan:
            raise ValueError("Unexpected saved DC schedule")
        return generation, rx

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield self.db

    def advance(self, now=None):
        with self.transaction() as db:
            _, rx = self._restore()
            if rx:
                events = rx.advance(utc_ms() if now is None else now)
                if events:
                    _persist(db, rx, events)

    def receive(self, route, payload, *, qos, retained, now=None):
        """Return status and optional application receipt only after the SQLite commit."""
        with self.transaction() as db:
            status, receipt = self._accept(db, route, payload, qos, retained, utc_ms() if now is None else now)
            db.execute("""INSERT INTO counts VALUES (?,1)
                          ON CONFLICT(status) DO UPDATE SET total=total+1""", (status,))
        return status, receipt

    def _accept(self, db, route, payload, qos, retained, now):
        if qos != 1 or retained is not False:
            return "invalid_delivery", None
        try:
            p = decode(payload)
            boot, plan = _plan(p.identity, self.profile)
            _validate(p, plan)
            if route != topic(ROOT, self.device, p.kind):
                raise ValueError("Topic mismatch")
        except ValueError:
            return "invalid_profile", None
        current, old = self._restore()
        if old:
            old.health(now)  # Refuse local clock rollback even at a session change.
        if old and boot == current and old.schedule == plan:
            rx = old
        elif boot > current and (not old or plan.first_end_ms > old.schedule.first_end_ms):
            rx = Receiver(plan)
        else:
            return "retired_session", None
        result = deliver(rx, ROOT, route, payload, received_ms=now, retained=retained)
        status = result.status
        if rx is not old:
            # A malformed, stale or future packet cannot replace a trusted session.
            if status not in ("accepted", "buffered", "heartbeat"):
                return status, None
            if old:
                # Seal the old timeline up to, but excluding, the new session. Retain
                # any acknowledged out-of-order observations from its checkpoint.
                end = plan.first_end_ms - 1
                pending = old.checkpoint()["pending"]
                last, = db.execute("""SELECT MAX(timestamp_ms) FROM events
                                      WHERE session=? AND kind != 'gap'""",
                                   (old.schedule.identity.session_id,)).fetchone()
                if (last is not None and last > end) or any(r["effective"] > end for r in pending):
                    return "overlapping_session", None
                # The retired session cannot deliver any more packets. End its
                # grace period at this boundary without advancing the real clock.
                final_seq = (end - old.schedule.first_end_ms) // PERIOD
                old.schedule = replace(old.schedule, lateness_ms=0,
                                       last_sequence=min(final_seq, old.schedule.last_sequence))
                _persist(db, old, old.advance(now))
        events = result.events
        if status == "heartbeat":
            events += (rx.last_heartbeat,)
        if events or status == "buffered":
            _persist(db, rx, events)
        if p.kind == "reading" and status in ("accepted", "buffered", "duplicate"):
            return status, f"{p.identity.session_id}/{p.sequence}".encode("ascii")
        return status, None
