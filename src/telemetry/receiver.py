"""Single-writer receiver for one provisioned device session. No background clock."""
from collections import OrderedDict
from copy import copy
from dataclasses import asdict, dataclass, replace

from .schema import DAILY, DAY, INTERVAL, MAX_SEQ, UNITS, Identity, Packet, decode, integer


@dataclass(frozen=True)
class Schedule:
    identity: Identity
    first_end_ms: int
    interval_ms: int
    channels: tuple[str, ...]
    last_sequence: int = MAX_SEQ
    capacity: int = 16
    lateness_ms: int = 210_000
    max_age_ms: int = 300_000
    clock_tolerance_ms: int = 1000
    heartbeat_ms: int = 30_000

    def __post_init__(self):
        if not isinstance(self.identity, Identity):
            raise ValueError("Provision a device session")
        integer(self.first_end_ms)
        integer(self.interval_ms, 1, DAY)
        integer(self.last_sequence, high=MAX_SEQ)
        integer(self.capacity, 1, 4096)
        integer(self.max_age_ms, 1)
        integer(self.lateness_ms, 0, self.max_age_ms)
        integer(self.clock_tolerance_ms, 0, (self.interval_ms - 1) // 2)
        integer(self.heartbeat_ms, 1)
        if (type(self.channels) is not tuple or not self.channels
                or any(not isinstance(k, str) or k not in UNITS for k in self.channels)
                or len(self.channels) != len(set(self.channels))):
            raise ValueError("Specify unique expected channels")
        if self.identity.source == DAILY and (self.channels != ("energy",) or self.interval_ms != DAY):
            raise ValueError("Virtual daily session mismatch")
        if self.identity.source == INTERVAL and self.interval_ms != 180_000:
            raise ValueError("Synthetic interval session mismatch")

    def due(self, sequence):
        return self.first_end_ms + sequence * self.interval_ms


@dataclass(frozen=True)
class ClockSync:
    """Independent gateway evidence. Offset is device time minus reference time."""
    identity: Identity
    valid_from_ms: int
    valid_until_ms: int
    offset_ms: int
    error_ms: int

    def __post_init__(self):
        if not isinstance(self.identity, Identity):
            raise ValueError("Clock evidence requires a device session")
        integer(self.valid_from_ms)
        integer(self.valid_until_ms, self.valid_from_ms + 1)
        integer(self.offset_ms, -120_000, 120_000)
        integer(self.error_ms)
        if self.valid_until_ms - self.valid_from_ms > 3_600_000:
            raise ValueError("Refresh independent clock evidence")


@dataclass(frozen=True)
class Observation:
    packet: Packet
    received_ms: int
    effective_ms: int
    sync: ClockSync | None
    flags: tuple[str, ...]

    def usable(self, name):
        """Retain raw values in packet, return only usable readings to a consumer."""
        if "stale_on_release" not in self.flags:
            for sample in self.packet.samples:
                if sample.name == name and not sample.flags:
                    return sample.value
        return None


@dataclass(frozen=True)
class Gap:
    identity: Identity
    first: int
    last: int
    first_end_ms: int
    interval_ms: int

    @property
    def count(self):
        return self.last - self.first + 1


@dataclass(frozen=True)
class Receipt:
    status: str
    events: tuple[Observation | Gap, ...] = ()
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Health:
    state: str
    last_contact_ms: int | None
    last_heartbeat_ms: int | None
    last_usable_ms: int | None
    heartbeat_overdue: bool
    data_stale: bool
    next_sequence: int
    buffered: int
    missing: int


class Receiver:
    """Bounded sequencer. Call advance even when no messages arrive."""

    def __init__(self, schedule: Schedule):
        self.schedule = schedule
        self._now = -1
        self._next = 0
        self._pending: dict[int, Observation] = {}
        self._recent: OrderedDict[int, Packet] = OrderedDict()
        self._heartbeat: Observation | None = None
        self._contact = self._usable = None
        self._missing = 0

    @property
    def last_heartbeat(self) -> Observation | None:
        return self._heartbeat

    def fork(self):
        """Independent mutable state. Schedules, observations and their packets are frozen."""
        other = copy(self)
        other._pending = self._pending.copy()
        other._recent = self._recent.copy()
        return other

    def checkpoint(self) -> dict:
        """Bounded JSON state for a trusted local store. No executable serialization."""
        def observation(item):
            return dict(packet=item.packet.encode().decode(), received=item.received_ms,
                        effective=item.effective_ms, flags=item.flags,
                        sync=asdict(item.sync) if item.sync else None)

        return dict(version=1, schedule=asdict(self.schedule), now=self._now,
                    next_sequence=self._next, missing=self._missing, contact=self._contact,
                    usable=self._usable, heartbeat=observation(self._heartbeat) if self._heartbeat else None,
                    pending=[observation(x) for x in self._pending.values()],
                    recent=[p.encode().decode() for p in self._recent.values()])

    @classmethod
    def restore(cls, state: dict):
        """Restore the same session without replaying history or advancing time."""
        if state["version"] != 1:
            raise ValueError("Unsupported receiver checkpoint")
        config = dict(state["schedule"])
        config["identity"] = Identity(**config["identity"])
        config["channels"] = tuple(config["channels"])
        plan = Schedule(**config)
        rx = cls(plan)
        rx._now, rx._next, rx._missing = state["now"], state["next_sequence"], state["missing"]
        integer(rx._now, -1)
        integer(rx._next, high=plan.last_sequence + 1)
        integer(rx._missing, high=rx._next)
        rx._contact, rx._usable = state["contact"], state["usable"]
        for stamp in (rx._contact, rx._usable):
            if stamp is not None:
                integer(stamp)

        def packet(raw, kind):
            item = decode(raw.encode())
            if (item.identity != plan.identity or item.kind != kind or
                    (kind == "reading" and item.interval_ms != plan.interval_ms)):
                raise ValueError("Checkpoint contains a different session")
            return item

        def observation(row, kind):
            ref = row["sync"]
            if ref:
                ref = ClockSync(**{**ref, "identity": Identity(**ref["identity"])})
                if ref.identity != plan.identity:
                    raise ValueError("Unexpected clock identity")
            integer(row["received"], high=rx._now)
            integer(row["effective"])
            return Observation(packet(row["packet"], kind), row["received"], row["effective"],
                               ref, tuple(row["flags"]))

        if state["heartbeat"]:
            rx._heartbeat = observation(state["heartbeat"], "heartbeat")
        for row in state["pending"]:
            item = observation(row, "reading")
            seq = item.packet.sequence
            if (not rx._next < seq < rx._next + plan.capacity or seq > plan.last_sequence
                    or seq in rx._pending):
                raise ValueError("Invalid pending sequence")
            rx._pending[seq] = item
        for raw in state["recent"]:
            item = packet(raw, "reading")
            if item.sequence >= rx._next or item.sequence in rx._recent:
                raise ValueError("Invalid finalized sequence")
            rx._recent[item.sequence] = item
        if len(rx._recent) > plan.capacity:
            raise ValueError("Oversized deduplication state")
        return rx

    def _time(self, now):
        integer(now)
        if now < self._now:
            raise ValueError("Gateway clock moved backwards")

    def health(self, now: int) -> Health:
        self._time(now)
        s = self.schedule
        hb = self._heartbeat.received_ms if self._heartbeat else None
        idle = now - (self._contact if self._contact is not None else s.first_end_ms)
        if idle > 3 * s.heartbeat_ms:
            state = "offline"
        elif self._contact is None:
            state = "unseen"
        else:
            state = "late" if idle > s.heartbeat_ms else "online"
        overdue = now - (hb if hb is not None else s.first_end_ms) > s.heartbeat_ms
        stale = self._usable is None or now - self._usable > s.max_age_ms
        return Health(state, self._contact, hb, self._usable, overdue, stale,
                      self._next, len(self._pending), self._missing)

    def _drain(self, now):
        """At the deadline an arrival still wins. Compact silence into inclusive ranges."""
        s = self.schedule
        expired = min(s.last_sequence, (now - s.first_end_ms - s.lateness_ms - 1) // s.interval_ms)
        emitted = []
        future = None
        while self._next in self._pending or self._next <= expired:
            if self._next not in self._pending:
                if future is None:
                    future = sorted(self._pending, reverse=True)
                while future and future[-1] < self._next:
                    future.pop()
                end = min(expired, future[-1] - 1) if future else expired
                gap = Gap(s.identity, self._next, end, s.due(self._next), s.interval_ms)
                self._missing += gap.count
                emitted.append(gap)
                self._next = end + 1
                continue
            item = self._pending.pop(self._next)
            if now - item.effective_ms > s.max_age_ms:
                item = replace(item, flags=(*item.flags, "stale_on_release"))
            if any(item.usable(k) is not None for k in s.channels):
                self._usable = item.effective_ms
            emitted.append(item)
            self._recent[self._next] = item.packet
            if len(self._recent) > s.capacity:
                self._recent.popitem(last=False)
            self._next += 1
        return tuple(emitted)

    def advance(self, now: int):
        self._time(now)
        self._now = now
        return self._drain(now)

    def _clock(self, packet, now, sync):
        s = self.schedule
        effective = packet.timestamp_ms
        error = packet.clock_error_ms
        if sync is not None:
            effective -= sync.offset_ms
            if (sync.identity != packet.identity or effective < sync.valid_from_ms
                    or max(effective, now) > sync.valid_until_ms or now < sync.valid_from_ms):
                return None, "invalid_clock_reference"
            error = sync.error_ms
        if error is None or error > s.clock_tolerance_ms:
            return None, "unsynchronized"
        if effective > now + s.clock_tolerance_ms:
            return None, "future"
        if packet.kind == "reading":
            if abs(effective - s.due(packet.sequence)) + error > s.clock_tolerance_ms:
                return None, "timestamp_mismatch"
            age_limit = s.max_age_ms
        else:
            age_limit = s.heartbeat_ms
        if now - effective > age_limit:
            return None, "stale"
        return effective, None

    def ingest(self, packet: Packet, received_ms: int, *, sync: ClockSync | None = None) -> Receipt:
        s = self.schedule
        if not isinstance(packet, Packet) or packet.identity != s.identity:
            raise ValueError("Unprovisioned device, source or session")
        if sync is not None and not isinstance(sync, ClockSync):
            raise ValueError("Expected independent clock evidence")
        if packet.kind == "reading" and (packet.interval_ms != s.interval_ms
                                         or any(m.name not in s.channels for m in packet.samples)):
            raise ValueError("Unexpected measurement profile")
        events = self.advance(received_ms)
        seq = packet.sequence
        heartbeat = packet.kind == "heartbeat"
        prior = self._heartbeat
        if heartbeat:
            old = prior.packet if prior and prior.packet.sequence == seq else None
        else:
            old = self._pending[seq].packet if seq in self._pending else self._recent.get(seq)
        if old is not None:
            return Receipt("duplicate" if old == packet else "conflict", events)
        if heartbeat and prior and seq < prior.packet.sequence:
            return Receipt("late", events)
        if not heartbeat and (seq > s.last_sequence or seq >= self._next + s.capacity):
            return Receipt("outside_window", events)

        effective, error = self._clock(packet, received_ms, sync)
        if not heartbeat and seq < self._next:
            return Receipt("late", events, (error,) if error else ())
        if error:
            return Receipt(error, events)
        flags = ["clock_corrected"] if sync is not None else []
        if heartbeat:
            if prior and effective <= prior.effective_ms:
                return Receipt("heartbeat_regression", events)
            if seq > (prior.packet.sequence + 1 if prior else 0):
                flags.append("heartbeat_gap")
            self._heartbeat = Observation(packet, received_ms, effective, sync, tuple(flags))
            self._contact = received_ms
            return Receipt("heartbeat", events, tuple(flags))

        for sample in packet.samples:
            flags.extend(sample.flags)
        flags.extend(k + ".absent" for k in sorted(set(s.channels) - {m.name for m in packet.samples}))
        if seq != self._next:
            flags.append("out_of_order")
        self._pending[seq] = Observation(packet, received_ms, effective, sync, tuple(flags))
        self._contact = received_ms
        events += self._drain(received_ms)
        return Receipt("buffered" if seq in self._pending else "accepted", events, tuple(flags))
