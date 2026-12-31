"""End-to-end boundary tests using only virtual instruments and deterministic clocks."""
from dataclasses import replace
from datetime import date, datetime, timezone
from itertools import permutations
import json
import unittest
from unittest.mock import Mock

from src.diagnostic_validation.protocol import HELD_OUT, PREVIEW
from src.simulator.stream_generator import StreamReading
from src.telemetry.adapters import deliver, topic, unix_ms, virtual_packet
from src.telemetry.diagnostics import review
from src.telemetry.receiver import ClockSync, Gap, Observation, Receiver, Schedule
from src.telemetry.schema import DAILY, DAY, DEVICE, INTERVAL, UNITS, Identity, Packet, Sample, decode
from src.telemetry.simulation import PROFILES, ROOT, STEP, daily_replay, heartbeat_replay, simulate
from src.telemetry.study import baseline, evaluate, summarize


DEVICE_ID = Identity("Meter-01", "boot.1", DEVICE, "rig")
PLAN = Schedule(DEVICE_ID, 10 * STEP, STEP, tuple(UNITS), capacity=4)
START = PLAN.first_end_ms
ENERGY = Sample("energy", 0, "kWh")


def reading(seq=0, *samples):
    return Packet(DEVICE_ID, "reading", seq, PLAN.due(seq), STEP, 0, samples or (ENERGY,))


def heartbeat(seq, now):
    return Packet(DEVICE_ID, "heartbeat", seq, now, 0, 0)


class ContractTests(unittest.TestCase):
    def test_canonical_round_trip_and_timestamp_precision(self):
        packet = reading(2, Sample("voltage", None, "V"), ENERGY)
        self.assertEqual(packet, decode(packet.encode()))
        self.assertEqual(packet.encode(), replace(packet, samples=packet.samples[::-1]).encode())
        self.assertEqual(unix_ms(datetime(1970, 1, 1, tzinfo=timezone.utc)), 0)
        for stamp in (datetime(2026, 1, 1), datetime(2026, 1, 1, microsecond=1, tzinfo=timezone.utc)):
            with self.assertRaises(ValueError):
                unix_ms(stamp)

    def test_reject_ambiguous_or_unsupported_input(self):
        raw = reading().encode()
        data = json.loads(raw)
        invalid = [b"", b" " * 4097, b"\xff", b"null", b'{"kind":"reading",' + raw[1:],
                   raw.replace(b'"value":0', b'"value":0,"value":1'),
                   raw.replace(b'"value":0', b'"value":NaN'),
                   raw.replace(b'"value":0', b'"value":1e400'),
                   raw.replace(b'"value":0', b'"value":1e-400'),
                   raw.replace(b"kWh", b"Wh"), raw.replace(b"ok", b"unknown"),
                   raw.replace(b'"quality":"ok",', b"")]
        for changes in (dict(schema="v2"), dict(sequence=True), dict(sequence=-1),
                        dict(sequence=2**32), dict(timestamp_ms=0.1), dict(device_id="bad/+"),
                        dict(interval_ms=0), dict(source="CEEW"), dict(source="SGCC"),
                        dict(clock_error_ms=-1), dict(extra="field"), dict(measurements=[]),
                        dict(kind="heartbeat", interval_ms=0), dict(kind="event")):
            invalid.append(json.dumps({**data, **changes}).encode())
        for item in invalid:
            with self.subTest(item=item[:30]), self.assertRaises(ValueError):
                decode(item)
        with self.assertRaises(ValueError):
            reading(0, ENERGY, ENERGY)
        with self.assertRaises(ValueError):
            Sample("current", True, "A")

    def test_provisioned_route_and_retained_replay(self):
        rx = Receiver(PLAN)
        channel = topic(ROOT, DEVICE_ID.device_id, "reading")
        self.assertEqual(channel, ROOT + "/v1/Meter-01/reading")
        for target, retained in ((channel, True), (channel + "s", False),
                                 (channel.replace("reading", "heartbeat"), False)):
            with self.assertRaises(ValueError):
                deliver(rx, ROOT, target, reading().encode(), received_ms=START, retained=retained)
        with self.assertRaises(ValueError):
            topic("root/+", DEVICE_ID.device_id, "reading")
        for fields in (dict(session_id="next"), dict(origin="other"),
                       dict(source=INTERVAL), dict(device_id="other")):
            with self.assertRaises(ValueError):
                rx.ingest(replace(reading(), identity=replace(DEVICE_ID, **fields)), START)
        self.assertEqual(rx.health(START).state, "unseen")

    def test_virtual_date_missing_and_source(self):
        day = date(2026, 5, 1)
        base = StreamReading("M1", "2026-05-02", 0, data_quality_flags="ZERO_READING")
        packet = virtual_packet(base, "s", day)
        self.assertEqual((packet.identity.source, packet.identity.origin), (DAILY, base.feeder_id))
        self.assertEqual((packet.sequence, packet.interval_ms, packet.samples), (1, DAY, (ENERGY,)))
        self.assertEqual(packet.timestamp_ms, unix_ms(datetime(2026, 5, 3, tzinfo=timezone.utc)))
        missing = replace(base, consumption_value=None, data_quality_flags="MISSING_VALUE")
        self.assertEqual(virtual_packet(missing, "s", day).samples[0].flags, ("energy.missing",))
        suspect = replace(base, consumption_value=5)
        self.assertEqual(virtual_packet(suspect, "s", day).samples[0].quality, "suspect")
        with self.assertRaises(ValueError):
            virtual_packet(replace(base, is_simulated=False), "s", day)

    def test_v1_session_limits(self):
        for changes in (dict(capacity=0), dict(capacity=4097), dict(lateness_ms=PLAN.max_age_ms + 1),
                        dict(clock_tolerance_ms=STEP // 2), dict(channels=("energy", "energy")),
                        dict(channels=("power",)), dict(heartbeat_ms=0)):
            with self.assertRaises(ValueError):
                replace(PLAN, **changes)
        with self.assertRaises(ValueError):
            Receiver(PLAN).ingest(replace(reading(), interval_ms=1), START)
        with self.assertRaises(ValueError):
            Receiver(replace(PLAN, channels=("voltage",))).ingest(reading(), START)


class ReceiverTests(unittest.TestCase):
    def test_all_four_slot_arrival_orders_with_retries(self):
        plan = replace(PLAN, last_sequence=3, lateness_ms=3 * STEP, max_age_ms=4 * STEP)
        for order in permutations(range(4)):
            rx = Receiver(plan)
            emitted = []
            for seq in order:
                first = rx.ingest(reading(seq), plan.due(3))
                emitted.extend(first.events)
                retry = rx.ingest(reading(seq), plan.due(3))
                self.assertEqual((retry.status, retry.events), ("duplicate", ()))
                self.assertLess(rx.health(plan.due(3)).buffered, plan.capacity)
            self.assertEqual([e.packet.sequence for e in emitted], [0, 1, 2, 3])
            self.assertEqual(rx.health(plan.due(3)).missing, 0)

    def test_explicit_sync_cannot_be_supplied_by_the_wire(self):
        rx = Receiver(PLAN)
        fast = replace(reading(), timestamp_ms=START + 60_000, clock_error_ms=None)
        self.assertEqual(rx.ingest(fast, START).status, "unsynchronized")
        forged = dict(json.loads(fast.encode()), offset_ms=60_000)
        with self.assertRaises(ValueError):
            decode(json.dumps(forged).encode())
        reference = ClockSync(DEVICE_ID, START, START + STEP, 60_000, 10)
        obs, = rx.ingest(fast, START, sync=reference).events
        self.assertEqual((obs.effective_ms, obs.packet.timestamp_ms), (START, START + 60_000))

    def test_null_absent_suspect_negative_and_zero_stay_distinct(self):
        rx = Receiver(PLAN)
        first = rx.ingest(reading(0, ENERGY, Sample("voltage", None, "V"),
                                  Sample("current", -8, "A", "suspect")), START)
        obs, = first.events
        self.assertEqual(set(obs.flags), {"voltage.missing", "current.negative",
                                          "current.suspect", "frequency.absent"})
        self.assertEqual(obs.usable("energy"), 0)
        self.assertEqual(obs.packet.samples[0].value, -8)
        for name in ("voltage", "current", "frequency"):
            self.assertIsNone(obs.usable(name))
        second = rx.ingest(reading(1, Sample("energy", 4, "kWh", "invalid")), START + STEP)
        self.assertIsNone(second.events[0].usable("energy"))
        self.assertEqual(rx.health(START + STEP).last_usable_ms, START)
        self.assertEqual(rx.health(START + STEP).missing, 0)

    def test_reorder_retry_conflicts_and_finalized_history(self):
        rx = Receiver(PLAN)
        now = START + STEP
        self.assertEqual(rx.ingest(reading(1), now).status, "buffered")
        conflict = reading(1, replace(ENERGY, value=2))
        self.assertEqual(rx.ingest(reading(1), now).status, "duplicate")
        self.assertEqual(rx.ingest(conflict, now).status, "conflict")
        pair = rx.ingest(reading(), START + PLAN.lateness_ms).events
        self.assertEqual([e.packet.sequence for e in pair], [0, 1])
        self.assertIn("out_of_order", pair[1].flags)
        self.assertEqual(pair[1].usable("energy"), 0)
        self.assertEqual(rx.ingest(conflict, now + 31_000).status, "conflict")
        self.assertEqual(rx.ingest(reading(1), now + 32_000).status, "duplicate")
        for i in range(2, 9):
            self.assertEqual(len(rx.ingest(reading(i), PLAN.due(i)).events), 1)
        expired = rx.ingest(reading(1), PLAN.due(8))
        self.assertEqual((expired.status, expired.events), ("late", ()))
        self.assertEqual(rx.health(PLAN.due(8)).next_sequence, 9)

    def test_capacity_rejection_retry_and_final_sequence(self):
        rx = Receiver(replace(PLAN, capacity=1, last_sequence=1))
        self.assertEqual(rx.ingest(reading(1), START + STEP).status, "outside_window")
        self.assertEqual(rx.health(START + STEP).buffered, 0)
        self.assertEqual(rx.ingest(reading(), START + STEP).status, "accepted")
        self.assertEqual(rx.ingest(reading(1), START + STEP).status, "accepted")
        self.assertEqual(rx.ingest(reading(2), START + 2 * STEP).status, "outside_window")
        self.assertEqual(rx.advance(START + 10 * STEP), ())

    def test_missing_prefix_deadline_and_silent_tail(self):
        rx = Receiver(PLAN)
        rx.ingest(reading(1), START + STEP)
        self.assertEqual(rx.advance(START + PLAN.lateness_ms), ())
        # Even a rejected arrival can coincide with independently expired events.
        late = rx.ingest(reading(), START + PLAN.lateness_ms + 1)
        gap, obs = late.events
        self.assertEqual((late.status, gap.first, gap.last, obs.packet.sequence), ("late", 0, 0, 1))
        now = PLAN.due(1_000_000) + PLAN.lateness_ms + 1
        tail, = rx.advance(now)
        self.assertIsInstance(tail, Gap)
        self.assertEqual((tail.first, tail.last, tail.count), (2, 1_000_000, 999_999))
        self.assertEqual(rx.health(now).missing, 1_000_000)
        self.assertEqual(rx.advance(now), ())

    def test_interleaved_expirations_and_stale_on_release(self):
        plan = replace(PLAN, lateness_ms=4 * STEP, max_age_ms=4 * STEP)
        rx = Receiver(plan)
        for i in (3, 1):
            rx.ingest(reading(i), plan.due(3))
        events = rx.advance(plan.due(9))
        self.assertEqual([e.first if isinstance(e, Gap) else e.packet.sequence for e in events],
                         [0, 1, 2, 3, 4])
        self.assertEqual(rx.health(plan.due(9)).missing, 3)
        for e in events[1::2]:
            self.assertIn("stale_on_release", e.flags)
            self.assertIsNone(e.usable("energy"))
        late = rx.ingest(reading(0), plan.due(9))
        self.assertEqual((late.status, late.flags), ("late", ("stale",)))

    def test_reference_freshness_uncertainty_and_scope(self):
        rx = Receiver(PLAN)
        skewed = replace(reading(), timestamp_ms=START - 60_000)
        sync = ClockSync(DEVICE_ID, START - 1000, START + 1000, -60_000, 40)
        self.assertEqual(rx.ingest(skewed, START).status, "timestamp_mismatch")
        self.assertEqual(rx.ingest(replace(reading(), clock_error_ms=None), START).status, "unsynchronized")
        self.assertEqual(rx.ingest(reading(1), START).status, "future")
        for bad in (replace(sync, identity=replace(DEVICE_ID, session_id="next")),
                    replace(sync, valid_until_ms=START - 1)):
            self.assertEqual(rx.ingest(skewed, START, sync=bad).status, "invalid_clock_reference")
        uncertain = replace(sync, error_ms=1001)
        self.assertEqual(rx.ingest(skewed, START, sync=uncertain).status, "unsynchronized")
        obs, = rx.ingest(skewed, START, sync=sync).events
        self.assertEqual((obs.effective_ms, obs.packet, obs.sync), (START, skewed, sync))
        self.assertIn("clock_corrected", obs.flags)
        with self.assertRaises(ValueError):
            replace(sync, valid_until_ms=START + 3_600_000)
        with self.assertRaises(ValueError):
            rx.advance(START - 1)

    def test_clock_error_and_residual_share_a_budget(self):
        rx = Receiver(PLAN)
        sample = replace(reading(), timestamp_ms=START - 500, clock_error_ms=501)
        self.assertEqual(rx.ingest(sample, START).status, "timestamp_mismatch")
        sample = replace(sample, clock_error_ms=500)
        self.assertEqual(rx.ingest(sample, START).events[0].effective_ms, START - 500)

    def test_heartbeat_retries_do_not_extend_liveness_or_supply_data(self):
        rx = Receiver(PLAN)
        hb = heartbeat(0, START)
        rx.ingest(hb, START)
        self.assertEqual(rx.ingest(hb, START + 91_000).status, "duplicate")
        self.assertEqual(rx.health(START + 91_000).state, "offline")
        self.assertEqual(rx.ingest(heartbeat(1, START + 1), START + 91_000).status, "stale")
        now = START + 92_000
        self.assertIn("heartbeat_gap", rx.ingest(heartbeat(2, now), now).flags)
        self.assertEqual(rx.ingest(heartbeat(3, now), now).status, "heartbeat_regression")
        self.assertEqual(rx.ingest(hb, now).status, "late")
        self.assertTrue(rx.health(now).data_stale)
        self.assertEqual(rx.health(now).next_sequence, 0)
        rx.ingest(reading(), now)
        self.assertFalse(rx.health(now).data_stale)
        self.assertTrue(rx.health(now + PLAN.heartbeat_ms + 1).heartbeat_overdue)

    def test_readings_and_heartbeat_freshness_are_independent(self):
        rx = Receiver(PLAN)
        rx.ingest(reading(), START)
        rx.ingest(reading(1), START + STEP)
        health = rx.health(START + STEP)
        self.assertEqual(health.state, "online")
        self.assertTrue(health.heartbeat_overdue)
        self.assertFalse(health.data_stale)
        now = START + STEP + PLAN.max_age_ms + 1
        rx.ingest(heartbeat(0, now), now)
        self.assertTrue(rx.health(now).data_stale)
        self.assertFalse(rx.health(now).heartbeat_overdue)


class ReplayTests(unittest.TestCase):
    def test_existing_virtual_stream_and_connection_cycle(self):
        self.assertEqual(daily_replay(), dict(buffered=75, duplicate=150, accepted=75, emitted=150))
        history = heartbeat_replay()
        self.assertEqual([h["state"] for h in history], ["online", "late", "offline", "online"])
        self.assertTrue(all(h["data_stale"] for h in history))
        self.assertEqual(history[-1]["gaps"], 1)
        self.assertEqual(history[-1]["flags"], ["heartbeat_gap"])

    def test_diagnostic_identity_and_finalization(self):
        with self.assertRaises(ValueError):
            review(PLAN, [], 1, 2)
        schedule = replace(PLAN, identity=replace(DEVICE_ID, source=INTERVAL), last_sequence=3)
        with self.assertRaises(ValueError):
            review(schedule, [], 1, 2)
        with self.assertRaises(ValueError):
            review(schedule, [Observation(reading(), START, START, None, ())], 1, 2)
        gap = Gap(schedule.identity, 0, 3, START, STEP)
        result = review(schedule, [gap], 1, 2)
        self.assertEqual(result.identity, schedule.identity)
        other = replace(schedule, identity=replace(schedule.identity, device_id="Meter-02"))
        second = review(other, [replace(gap, identity=other.identity)], 1, 2)
        self.assertNotEqual(result.case["scope"]["run"], second.case["scope"]["run"])
        with self.assertRaises(ValueError):
            review(schedule, [gap, gap], 1, 2)

    def test_paired_recovery_is_deterministic_and_does_not_change_evidence(self):
        self.assertTrue({p[0] for p in PROFILES}.isdisjoint(p[0] for p in (*PREVIEW, *HELD_OUT)))
        clean, _ = simulate("interruption", 0, "clean")
        for mode, counter in (("duplicate_retry", "duplicate"), ("verified_offset", "clock_corrected")):
            replay, counts = simulate("interruption", 0, mode)
            self.assertEqual((replay.complete, counts[counter], replay.path), (3, 3, "full"))
            self.assertEqual(clean.case["measurements"], replay.case["measurements"])
            self.assertEqual(replay.case["hypotheses"][0]["hypothesis"], "supply_interruption")
            self.assertNotEqual(clean.trace_sha256, replay.trace_sha256)
            self.assertEqual((replay, counts), simulate("interruption", 0, mode))

    def test_loss_expiry_unverified_or_residual_skew_withhold_diagnosis(self):
        for mode, received in (("lost", 2), ("late_retry", 2), ("skew", 0), ("residual_skew", 3)):
            result, _ = simulate("interruption", 0, mode)
            self.assertEqual((result.received, result.path), (received, "gap"))
            self.assertEqual(result.case["outcome"], "insufficient_evidence")
            self.assertEqual(result.case["hypotheses"], [])
        result, _ = simulate("blackout_of_data", 7, "verified_offset")
        self.assertEqual((result.aligned, result.complete), (0, 0))
        self.assertEqual(result.case["outcome"], "insufficient_evidence")

    def test_incomplete_channels_only_support_independent_screens(self):
        for scenario in ("interruption", "lost_current", "vacant"):
            result, _ = simulate(scenario, 0, "partial_current")
            self.assertEqual(result.case["outcome"], "insufficient_evidence")
            self.assertNotIn("current_min", result.case["measurements"])
        row = evaluate("conflict", 0, "partial_current")
        self.assertEqual((row["aligned"], row["complete"], row["path"]), (3, 2, "partial"))
        self.assertEqual((row["ranked"], row["top3"]), ("1=undervoltage", 0))

    def test_coverage_denominators_include_missed_quiet_decisions(self):
        hit = evaluate("sag", 0, "clean")
        quiet = dict(hit, outcome="no_rule_triggered", top1=0, top3=0)
        abstention = evaluate("sag", 0, "lost")
        negative = evaluate("normal", 0, "clean")
        scores = summarize([hit, quiet, abstention, negative])
        self.assertEqual((scores["coverage"], scores["abstention"]), (.75, .25))
        self.assertEqual(scores["positive_coverage"], 2 / 3)
        self.assertEqual(scores["conditional_top1"], .5)
        self.assertEqual(scores["overall_top3"], 1 / 3)
        self.assertIsNone(summarize([abstention])["conditional_top3"])
        self.assertIsNone(summarize([negative])["overall_top1"])
        for source in ("CEEW", "SGCC", DEVICE):
            with self.assertRaises(ValueError):
                summarize([dict(hit, source=source)])
        with self.assertRaises(ValueError):
            baseline(Mock(read_bytes=lambda: b"changed ledger"))
