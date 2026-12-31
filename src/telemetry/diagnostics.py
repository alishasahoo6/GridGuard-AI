"""Explicit simulation-only bridge to the frozen 9.3 household diagnostic path."""
from dataclasses import asdict, dataclass
from datetime import timedelta
from hashlib import sha256
import json

from src.diagnostic_validation.pipeline import infer
from src.diagnostic_validation.signals import ReadingBlock
from src.evidence_fusion import rank
from src.fault_reasoning.model import METER_DEMO, Scope, canonical

from .adapters import EPOCH
from .receiver import Gap, Observation, Schedule
from .schema import INTERVAL, UNITS, Identity


@dataclass(frozen=True)
class Review:
    identity: Identity
    case: dict
    trace_sha256: str
    received: int
    aligned: int
    complete: int
    expected: int
    path: str


def _stamp(ms):
    # Only the synthetic meter clock uses this explicit UTC to naive conversion.
    return (EPOCH + timedelta(milliseconds=ms)).replace(tzinfo=None)


def review(schedule: Schedule, events, first: int, last: int) -> Review:
    """Review an inclusive sequence range, including context on both sides.

    Accept only finalized events in sequence order. A partial-duration watch
    cannot support a full-window assertion. Incomplete channels never imply zero.
    """
    identity = schedule.identity
    if (identity.source != INTERVAL or set(schedule.channels) != set(UNITS)
            or not 0 < first <= last < schedule.last_sequence):
        raise ValueError("Expected a bounded synthetic interval watch with context")
    # A boot counter can be shared by many devices. Bind the engine's synthetic
    # run name to the entire identity, and retain the source fields alongside it.
    run = "telemetry_" + sha256(json.dumps(asdict(identity), sort_keys=True).encode()).hexdigest()
    point = "sim/" + run
    start = _stamp(schedule.due(first) - schedule.interval_ms)
    end = _stamp(schedule.due(last))
    samples, watch = [], []
    context_ok = first >= 120
    received = 0
    trace = sha256(json.dumps(asdict(schedule), sort_keys=True).encode())
    cursor = 0
    for event in events:
        trace.update(json.dumps(asdict(event), sort_keys=True, allow_nan=False).encode())
        if isinstance(event, Gap):
            if (event.identity != identity or event.first != cursor or event.count < 1
                    or event.first_end_ms != schedule.due(cursor) or event.interval_ms != schedule.interval_ms):
                raise ValueError("Invalid finalized gap")
            if event.first < first or event.last > last:
                context_ok = False
            cursor = event.last + 1
            continue
        if not isinstance(event, Observation):
            raise ValueError("Expected a finalized observation or gap")
        packet = event.packet
        if (packet.identity != identity or packet.sequence != cursor or packet.kind != "reading"
                or packet.interval_ms != schedule.interval_ms):
            raise ValueError("Incompatible observation")
        focal = first <= cursor <= last
        received += int(focal)
        # A tolerable transport jitter is still not a synchronized electrical window.
        if event.effective_ms == schedule.due(cursor) and "stale_on_release" not in event.flags:
            values = tuple(event.usable(k) for k in ("energy", "voltage", "current", "frequency"))
            samples.append((point, _stamp(event.effective_ms - schedule.interval_ms), *values))
            if focal:
                watch.append(values)
            elif None in values:
                context_ok = False
        elif not focal:
            context_ok = False
        cursor += 1
    if cursor != schedule.last_sequence + 1:
        raise ValueError("Unfinished session")
    count = last - first + 1
    complete = sum(None not in values for values in watch)
    fingerprint = trace.hexdigest()
    if context_ok and complete == count:
        block = ReadingBlock("meter", run, dict(start=start, end=end, samples=samples))
        case, _ = infer(block)
        path = "full"
    else:
        # No padding and no claim of a meter defect based on transport failure.
        # Only complete V and Hz ranges can independently trigger these screens.
        values = dict(observed=len(watch))
        path = "gap"
        if len(watch) == count:
            path = "partial"
            for name, column in (("voltage", 1), ("frequency", 3)):
                series = [row[column] for row in watch]
                if None not in series:
                    values[name + "_min"] = min(series)
                    values[name + "_max"] = max(series)
        scope = Scope(METER_DEMO, run, point, fingerprint, start, end)
        case = rank(canonical(scope, **values))
    return Review(identity, case, fingerprint, received, len(watch), complete, count, path)
