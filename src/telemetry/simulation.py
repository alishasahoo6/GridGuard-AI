"""Hardware-free reliability trials on the existing two virtual input formats."""
from collections import Counter
from datetime import timezone

from src.diagnostic_validation.protocol import CATALOG, Trial
from src.diagnostic_validation.signals import generate
from src.simulator import AnomalyScenario, StreamAnomalyInjector, VirtualStreamGenerator

from .adapters import deliver, topic, unix_ms, virtual_packet
from .diagnostics import review
from .receiver import ClockSync, Gap, Observation, Receiver, Schedule
from .schema import DAY, INTERVAL, UNITS, Identity, Packet, Sample


ROOT = "gridguard/telemetry/meters"
STEP = 180_000
# New seeds and focal lengths for the meter path. No Phase 9.3 trial is regenerated.
PROFILES = ((1301, 3), (1303, 4), (1307, 5), (1319, 6),
            (1321, 7), (1327, 8), (1361, 9), (1367, 10))
CONDITIONS = ("clean", "noise", "duplicate_retry", "lost", "late_retry",
              "partial_current", "skew", "residual_skew", "verified_offset", "mixed")


def send(rx, packet, now, sync=None):
    return deliver(rx, ROOT, topic(ROOT, packet.identity.device_id, packet.kind), packet.encode(),
                   received_ms=now, retained=False, sync=sync)


def daily_replay():
    """Exercise the real generator and duplicate injector without invoking a scorer."""
    generator = VirtualStreamGenerator(num_consumers=5, random_seed=101)
    history = generator.generate_history(30)
    totals = Counter()
    for device in generator.consumer_profiles:
        injector = StreamAnomalyInjector(scenario=AnomalyScenario.DUPLICATE_READINGS,
                                         target_consumer_id=device, start_step=0)
        source = [r for r in history if r.consumer_id == device]
        first = virtual_packet(source[0], "daily", generator.start_date)
        schedule = Schedule(first.identity, first.timestamp_ms, DAY, ("energy",), last_sequence=29,
                            capacity=4, lateness_ms=DAY + 10_000, max_age_ms=2 * DAY)
        rx = Receiver(schedule)
        consumed = []
        for step in range(0, len(source), 2):
            now = schedule.due(step + 1) + 1000
            for index in (step + 1, step):
                for reading in injector.transform_reading(source[index], index):
                    receipt = send(rx, virtual_packet(reading, "daily", generator.start_date), now)
                    totals[receipt.status] += 1
                    consumed.extend(receipt.events)
        if (any(not isinstance(e, Observation) for e in consumed)
                or [e.packet.sequence for e in consumed] != list(range(30))
                or [e.usable("energy") for e in consumed] != [r.consumption_value for r in source]):
            raise ValueError("Daily replay changed the input history")
        totals["emitted"] += len(consumed)
    return dict(totals)


def heartbeat_replay():
    identity = Identity("meter1", "boot1", INTERVAL, "heartbeat_demo")
    rx = Receiver(Schedule(identity, STEP, STEP, tuple(UNITS)))
    states = []
    for offset, seq in ((0, 0), (31_000, None), (91_000, None), (220_000, 2)):
        now = STEP + offset
        if seq is not None:
            result = send(rx, Packet(identity, "heartbeat", seq, now, 0, 0), now)
            flags = result.flags
        else:
            rx.advance(now)
            flags = ()
        status = rx.health(now)
        states.append(dict(offset_ms=offset, state=status.state, overdue=status.heartbeat_overdue,
                           data_stale=status.data_stale, gaps=status.missing, flags=list(flags)))
    return states


def _deliveries(schedule, samples, first, last, fault):
    pending = []
    anchor = ClockSync(schedule.identity, schedule.due(first) - STEP, schedule.due(last) + STEP,
                       -60_000, 100)
    for point, start, energy, voltage, current, frequency in samples:
        if point != "sim/" + schedule.identity.session_id or start.tzinfo is not None:
            raise ValueError("Unexpected synthetic device or clock basis")
        end = unix_ms(start.replace(tzinfo=timezone.utc)) + STEP
        seq, residual = divmod(end - schedule.first_end_ms, STEP)
        if residual:
            raise ValueError("Generator must supply exact slots before transport perturbations")
        focal = first <= seq <= last
        if seq == first and fault == "lost":
            continue
        if seq == first and fault == "partial_current":
            current = None
        channels = dict(energy=energy, voltage=voltage, current=current, frequency=frequency)
        readings = tuple(Sample(k, v, UNITS[k]) for k, v in channels.items())
        skewed = focal and fault in ("skew", "verified_offset")
        stamp = end - 60_000 if skewed else end
        if focal and fault == "residual_skew":
            stamp -= 500
        sync = anchor if focal and fault == "verified_offset" else None
        packet = Packet(schedule.identity, "reading", seq, stamp, STEP, 100, readings)
        delay = 1000
        if seq == first and fault in ("duplicate_retry", "late_retry"):
            delay = 185_000 if fault == "duplicate_retry" else 215_000
        pending.append((end + delay, packet, sync))
        if focal and fault == "duplicate_retry":
            pending.append((end + delay + 2000, packet, sync))
    return sorted(pending, key=lambda row: row[0])


def simulate(scenario, index, condition):
    if condition not in CONDITIONS:
        raise ValueError("Unknown transport trial")
    seed, slots = PROFILES[index]
    fault = ("clean", "duplicate_retry", "lost", "verified_offset")[index % 4] if condition == "mixed" else condition
    # Unused network and waveform parameters remain absent.
    trial = Trial("meter", scenario, (seed, None, None, slots, None, None),
                  "noise" if fault == "noise" else "clean")
    run = f"s{list(CATALOG['meter']).index(scenario)}_{index}_{CONDITIONS.index(condition)}"
    raw = generate(trial, run).payload
    first_end = unix_ms(raw["samples"][0][1].replace(tzinfo=timezone.utc)) + STEP
    first = (unix_ms(raw["start"].replace(tzinfo=timezone.utc)) - first_end) // STEP + 1
    last = (unix_ms(raw["end"].replace(tzinfo=timezone.utc)) - first_end) // STEP
    identity = Identity("virtual1", run, INTERVAL, "household_generator")
    schedule = Schedule(identity, first_end, STEP, tuple(UNITS), last_sequence=last + 1, capacity=4)
    rx = Receiver(schedule)
    events, counts = [], Counter()
    for now, packet, sync in _deliveries(schedule, raw["samples"], first, last, fault):
        receipt = send(rx, packet, now, sync)
        if receipt.status not in ("accepted", "buffered", "duplicate", "late", "timestamp_mismatch"):
            raise ValueError(f"Unexpected simulated packet status {receipt.status}")
        events.extend(receipt.events)
        counts[receipt.status] += 1
        counts.update(receipt.flags)
    events.extend(rx.advance(schedule.due(schedule.last_sequence) + schedule.lateness_ms + 1))
    counts["gaps"] = sum(e.count for e in events if isinstance(e, Gap))
    result = review(schedule, events, first, last)
    if result.received + counts["gaps"] != result.expected:
        raise ValueError("Unaccounted target slot or loss outside the watch")
    return result, counts
