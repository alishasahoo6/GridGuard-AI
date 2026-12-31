"""Phase 10.5 regressions against independent replay, SQLite and private APIs."""
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.iot_validation.load import stats, TimedJournal
from src.iot_validation.panel import CONFIGS, inputs
from src.iot_validation.recovery import A, B, overflow, process_restart, security
from src.live_diagnostics.validation import summarize
from src.simulator.stream_generator import VirtualStreamGenerator
from src.telemetry.adapters import topic
from src.telemetry.broker import ROOT, binaries
from src.telemetry.journal import Journal
from src.telemetry.live import Fleet, plans
from src.telemetry.receiver import Receiver
from src.telemetry.schema import Packet, Sample


EPOCH = 1_767_225_600_000


def sample(schedule, index):
    return Packet(schedule.identity, "reading", index, schedule.due(index), 1000, 0,
                  (Sample("energy", .001, "kWh"), Sample("voltage", 230, "V")))


def deliver(store, packet, now):
    return store.receive(topic(ROOT, packet.identity.device_id, packet.kind), packet.encode(),
                         now=now, qos=1, retained=False)


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.file = self.root / "live.db"
        self.db = self.enterContext(closing(Journal(self.file)))
        self.plans = self.db.provision(plans([A, B], EPOCH, 1000))
        self.plan = self.plans[A]

    def test_fork_is_independent_under_drain_and_eviction(self):
        rx = Receiver(self.plan)
        rx.ingest(sample(self.plan, 0), EPOCH)
        rx.ingest(sample(self.plan, 2), EPOCH+2000)
        checkpoint = rx.checkpoint()
        other = rx.fork()
        self.assertEqual(len(other.ingest(sample(self.plan, 1), EPOCH+2000).events), 2)
        for i in range(3, 20):
            other.ingest(sample(self.plan, i), self.plan.due(i))
        self.assertEqual(rx.checkpoint(), checkpoint)
        self.assertEqual(rx.health(EPOCH+2000).buffered, 1)
        self.assertEqual(rx.ingest(sample(self.plan, 0), EPOCH+2000).status, "duplicate")

    def test_rollback_cannot_turn_a_retry_into_a_duplicate(self):
        deliver(self.db, sample(self.plan, 0), EPOCH)
        self.db.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON counts
                              BEGIN SELECT RAISE(ABORT,'test rollback'); END""")
        p = sample(self.plan, 1)
        self.assertTrue(self.db.stage(p))
        with self.assertRaises(sqlite3.IntegrityError):
            deliver(self.db, p, p.timestamp_ms)
        self.assertEqual(self.db.outstanding(), [p])
        self.db.db.execute("DROP TRIGGER fail")
        self.assertEqual(deliver(self.db, p, p.timestamp_ms), "accepted")
        self.assertEqual(self.db.outstanding(), [])
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)

    def test_reuse_requires_exact_database_checkpoint(self):
        deliver(self.db, sample(self.plan, 0), EPOCH)
        with patch("src.telemetry.journal._restore", side_effect=AssertionError("unexpected decode")):
            self.assertEqual(deliver(self.db, sample(self.plan, 1), EPOCH+1000), "accepted")
        with closing(Journal(self.file)) as second:
            self.assertEqual(deliver(second, sample(self.plan, 2), EPOCH+2000), "accepted")
        self.assertEqual(deliver(self.db, sample(self.plan, 3), EPOCH+3000), "accepted")
        with self.db.transaction() as db:
            raw = db.execute("SELECT checkpoint FROM devices WHERE device=?", (A,)).fetchone()[0]
            state = json.loads(raw)
            state["schedule"]["identity"]["device_id"] = B
            db.execute("UPDATE devices SET checkpoint=? WHERE device=?", (json.dumps(state), A))
        with self.assertRaises(ValueError):
            deliver(self.db, sample(self.plan, 4), EPOCH+4000)

    def test_cache_and_uncached_store_have_identical_committed_rows(self):
        with closing(TimedJournal(self.root/"other.db", self.plans, "single")) as uncached:
            uncached.provision(self.plans)
            now = EPOCH
            events = [sample(self.plan, i) for i in (0, 2, 2, 1, 4, 5)]
            events.insert(3, replace(events[1], samples=()))
            events.append(Packet(self.plan.identity, "heartbeat", 0, EPOCH+5000, 0, 0))
            events.append(replace(sample(self.plan, 6), timestamp_ms=EPOCH+6100))
            for p in events:
                now = max(now, p.timestamp_ms)
                self.assertEqual(deliver(self.db, p, now), deliver(uncached, p, now))
            for db in (self.db, uncached):
                db.advance(EPOCH+12000)
            for table in ("events", "counts", "outbox", "devices"):
                query = "SELECT * FROM " + table + " ORDER BY rowid"
                self.assertEqual(self.db.db.execute(query).fetchall(), uncached.db.execute(query).fetchall())

    def test_bounded_eviction_preserves_identity_and_deduplication(self):
        with closing(Journal(self.root/"many.db")) as db:
            schedules = db.provision(plans([f"M{i}" for i in range(65)], EPOCH, 1000))
            for plan in schedules.values():
                self.assertEqual(deliver(db, sample(plan, 0), EPOCH), "accepted")
            self.assertEqual(len(db._recent_states), 64)
            self.assertEqual(deliver(db, sample(schedules["M0"], 0), EPOCH), "duplicate")
            self.assertEqual(db.db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 65)

    def test_experimental_batch_rolls_back_bad_packet(self):
        with closing(TimedJournal(self.root/"experiment.db", [A], "grouped")) as db:
            db.provision({A: self.plan})
            with self.assertRaises(ValueError):
                db.stage_many([sample(self.plan, 0), sample(self.plans[B], 0)])
            self.assertEqual(db.cursors()[A], (-1, -1))
            self.assertEqual(db.outstanding(), [])

    def test_stalled_producer_never_backfills_unobserved_slots(self):
        profiles = VirtualStreamGenerator(num_consumers=1).consumer_profiles
        client = Mock()
        published = []

        def send(packet):
            if packet.kind == "reading":
                published.append(packet.sequence)
            deliver(self.db, packet, now)
            return True

        client.publish.side_effect = send
        fleet = Fleet(profiles, {A: self.plan}, self.db, {A: client})
        for now in (EPOCH, EPOCH + 40000):
            with patch("src.telemetry.live.utc_ms", return_value=now), \
                    patch("src.telemetry.journal.utc_ms", return_value=now):
                fleet.step()
        self.db.advance(EPOCH + 45001)
        rows = self.db.db.execute(
            "SELECT kind,first_seq,last_seq FROM events WHERE device=? AND kind!='heartbeat' ORDER BY id",
            (A,)).fetchall()
        self.assertEqual(published, [0, 40])
        self.assertEqual([(lo, hi) for k, lo, hi in rows if k == "reading"], [(0, 0), (40, 40)])
        self.assertEqual([i for k, lo, hi in rows if k == "gap" for i in range(lo, hi+1)], list(range(1, 40)))
        self.assertEqual(self.db.outstanding(), [])


class ProtocolTests(unittest.TestCase):
    def test_timing_uses_matched_samples_and_separates_queueing(self):
        result = stats({1: 0, 2: 0, 3: 0}, {1: 1000000, 2: 2000000},
                       {1: 3000000, 2: 4000000}, {1: 5000000, 2: 6000000}, {2: 6000000})
        self.assertEqual(result["publish_to_report"]["n"], 1)
        self.assertEqual(result["publish_to_report"]["p95_ms"], 4)
        self.assertEqual(result["ready_to_report"]["p95_ms"], 6)
        self.assertEqual(result["waiting_commit_peak"], 2)
        self.assertEqual(result["waiting_publish_peak"], 3)

    def test_shifted_packets_preserve_source_slots(self):
        schedules, packets, truth = inputs(*CONFIGS[0], "skew")
        for device, plan in schedules.items():
            self.assertIn("_skew_", plan.identity.session_id)
            self.assertTrue(all(p.identity == plan.identity for p in packets[device]))
            offsets = {p.timestamp_ms - plan.due(p.sequence) for p in packets[device]}
            self.assertEqual(offsets, {0} if truth[device][0] == "blackout_of_data" else {0, 60000})
            self.assertEqual(truth[device][-1]["outcome"], "insufficient_evidence")

    def test_no_covered_positive_has_no_conditional_accuracy(self):
        row = dict(primary="undervoltage", covered=False, control=False, false_alarm=False,
                   same_outcome=True, same_ranks=True, top1=0, top3=0)
        result = summarize([row])
        self.assertIsNone(result["conditional_top1"])
        self.assertIsNone(result["conditional_top3"])
        self.assertEqual(result["overall_top3"], 0)


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        try:
            binaries()
        except FileNotFoundError:
            self.skipTest("Local Mosquitto is unavailable")
        if not shutil.which("openssl"):
            self.skipTest("TLS test certificate tool is unavailable")
        self.path = Path(self.enterContext(TemporaryDirectory())).resolve() / "isolated.db"

    def test_process_restart_through_authenticated_reports(self):
        result = process_restart(self.path)
        self.assertEqual(result["sag_episodes"], 2)
        self.assertEqual(result["final_active"], 0)

    def test_overflow_and_clock_mismatch_are_not_zero_energy(self):
        result = overflow(self.path)
        self.assertEqual(result["gap"], [(64, 65)])
        self.assertEqual(result["withheld"], 1)

    def test_mqtt_tls_access_and_dc_isolation(self):
        if not shutil.which("g++"):
            self.skipTest("Host C++ compiler unavailable")
        result = security(self.path)
        self.assertEqual(result["forbidden_reads"], 0)
        self.assertEqual(result["rejected_http_requests"], 8)
