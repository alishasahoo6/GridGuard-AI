"""Focused tests for the SQLite commit boundary and live local QoS 1 transport."""
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from src.telemetry.adapters import topic
from src.telemetry.broker import ROOT, binaries
from src.telemetry.journal import Journal, QUEUE_LIMIT, history, overview, snapshot
from src.telemetry.live import plans
from src.telemetry.mqtt import Connection
from src.telemetry.receiver import ClockSync, Receiver
from src.telemetry.schema import DEVICE, INTERVAL, Packet, Sample
from src.telemetry.validation import benchmark, recovery


START = 1_000_000
DEVICE_NAME = "SIM_CONS_001"


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "fleet.db"
        self.schedules = plans([DEVICE_NAME], START, 1000)
        self.plan = self.schedules[DEVICE_NAME]
        self.db = Journal(self.path)
        self.addCleanup(lambda: self.db.close())
        self.db.provision(self.schedules)

    def restart(self):
        self.db.close()
        self.db = Journal(self.path)
        self.assertEqual(self.db.provision(plans([DEVICE_NAME], START + 8000, 1000)), self.schedules)

    def reading(self, seq):
        return Packet(self.plan.identity, "reading", seq, self.plan.due(seq), 1000, 0,
                      (Sample("current", 0, "A"), Sample("voltage", None, "V")))

    def send(self, p, now, *, qos=1, retained=False, route=None):
        return self.db.receive(route or topic(ROOT, DEVICE_NAME, p.kind), p.encode(),
                               qos=qos, retained=retained, now=now)

    def events(self):
        with snapshot(self.path) as db:
            return history(db, DEVICE_NAME)["events"]

    def test_pending_releases_once_across_two_restarts(self):
        a, b = self.reading(0), self.reading(1)
        self.assertTrue(self.db.stage(a))
        self.assertTrue(self.db.stage(b))
        self.assertEqual(self.send(b, b.timestamp_ms), "buffered")
        self.restart()
        self.assertEqual(self.events(), [])
        self.assertEqual(self.db.outstanding(), [a])
        self.assertFalse(self.db.stage(b))
        self.assertEqual(self.send(b, b.timestamp_ms), "duplicate")
        self.assertEqual(self.send(a, b.timestamp_ms), "accepted")
        self.restart()
        self.assertEqual(self.send(a, b.timestamp_ms), "duplicate")
        self.assertEqual(self.send(replace(b, samples=()), b.timestamp_ms), "conflict")
        self.assertEqual([e["first_seq"] for e in self.events()], [0, 1])
        self.assertEqual(self.db.outstanding(), [])
        self.assertEqual(self.db.cursors()[DEVICE_NAME], (1, -1))

    def test_stale_replay_after_recent_cache_eviction(self):
        for i in range(12):
            self.send(self.reading(i), self.plan.due(i))
        self.restart()
        self.assertEqual(self.send(self.reading(0), self.plan.due(11)), "late")
        self.assertEqual(len(self.events()), 12)

    def test_gap_on_timer_is_final_after_restart(self):
        self.send(self.reading(1), self.plan.due(1))
        self.restart()
        self.db.advance(START + 5001)
        self.restart()
        self.assertEqual(self.send(self.reading(0), START + 5002), "late")
        gap, second = self.events()
        self.assertEqual((gap["kind"], gap["first_seq"], gap["last_seq"]), ("gap", 0, 0))
        self.assertNotIn("measurements", gap)
        self.assertEqual(second["first_seq"], 1)

    def test_heartbeat_high_water_and_inactivity(self):
        beat = Packet(self.plan.identity, "heartbeat", 0, START, 0, 0)
        self.db.stage(beat)
        self.assertEqual(self.send(beat, START), "heartbeat")
        self.restart()
        self.assertEqual(self.send(beat, START + 7000), "duplicate")
        self.assertEqual(self.db.cursors()[DEVICE_NAME], (-1, 0))
        with snapshot(self.path) as db:
            device = overview(db, START + 7000)["devices"][0]
        self.assertTrue(device["data_stale"] and device["heartbeat_overdue"])
        self.assertEqual(device["state"], "offline")

    def test_clock_reference_and_invalid_checkpoint(self):
        rx = Receiver(self.plan)
        anchor = ClockSync(self.plan.identity, START, START + 5000, -1000, 10)
        rx.ingest(replace(self.reading(1), timestamp_ms=START), START + 1000, sync=anchor)
        saved = json.loads(json.dumps(rx.checkpoint()))
        events = Receiver.restore(saved).ingest(self.reading(0), START + 1000).events
        self.assertEqual(events[1].sync, anchor)
        saved["version"] = 2
        with self.assertRaises(ValueError):
            Receiver.restore(saved)
        saved["version"] = 1
        saved["schedule"]["identity"]["session_id"] = "replaced"
        with self.assertRaises(ValueError):
            Receiver.restore(saved)

    def test_sqlite_rollback_preserves_outbox_and_sequence(self):
        p = self.reading(0)
        self.db.stage(p)
        self.db.db.execute("""CREATE TRIGGER fail BEFORE UPDATE OF checkpoint ON devices
                              BEGIN SELECT RAISE(ABORT, 'test rollback'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.send(p, START)
        self.assertEqual(self.events(), [])
        self.assertEqual(self.db.outstanding(), [p])
        self.db.db.execute("DROP TRIGGER fail")
        self.restart()
        self.assertEqual(self.send(p, START), "accepted")
        self.assertEqual(len(self.events()), 1)

    def test_bounded_outbox_and_monotone_publisher_cursor(self):
        for i in range(QUEUE_LIMIT):
            self.assertTrue(self.db.stage(self.reading(i)))
        self.restart()
        self.assertFalse(self.db.stage(self.reading(QUEUE_LIMIT)))
        self.assertEqual(len(self.db.outstanding()), QUEUE_LIMIT)
        self.send(self.reading(0), START)
        self.assertTrue(self.db.stage(self.reading(QUEUE_LIMIT)))
        self.assertFalse(self.db.stage(self.reading(0)))

    def test_source_mismatch_and_untrusted_messages(self):
        p = self.reading(0)
        for wrong in (replace(p.identity, source=DEVICE), replace(p.identity, session_id="other")):
            msg = replace(p, identity=wrong)
            with self.assertRaises(ValueError):
                self.db.stage(msg)
            self.assertEqual(self.send(msg, START), "unprovisioned")
        self.assertEqual(self.send(p, START, qos=0), "invalid_delivery")
        self.assertEqual(self.send(p, START, retained=True), "invalid_delivery")
        self.assertEqual(self.send(p, START, route=ROOT + "/v1/other/reading"), "unprovisioned")
        self.assertEqual(self.db.receive("bad", b"not-json", qos=1, retained=False), "malformed")
        self.assertEqual(self.events(), [])

    def test_incompatible_fleet_or_existing_other_database(self):
        for schedules in (plans([DEVICE_NAME], START, 500), plans(["Other"], START, 1000)):
            with self.assertRaises(ValueError):
                self.db.provision(schedules)
        other = self.path.with_name("other.db")
        with closing(sqlite3.connect(other)) as db:
            db.execute("CREATE TABLE unrelated(a)")
        with self.assertRaises(ValueError):
            Journal(other)
        with self.assertRaises(ValueError):
            self.db.provision({DEVICE_NAME: replace(
                self.plan, identity=replace(self.plan.identity, source=INTERVAL), interval_ms=180000)})

    def test_snapshot_cannot_write_or_create(self):
        with snapshot(self.path) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM devices")
        missing = self.path.with_name("missing.db")
        with self.assertRaises(sqlite3.OperationalError), snapshot(missing):
            pass
        self.assertFalse(missing.exists())


class AcknowledgementTests(unittest.TestCase):
    def test_qos1_ack_only_after_successful_storage(self):
        client, rx = Mock(), Mock()
        msg = Mock(topic="route", payload=b"{", qos=1, retain=False, mid=123)
        rx.journal.receive.side_effect = lambda *a, **kw: client.ack.assert_not_called()
        Connection._message(rx, client, None, msg)
        client.ack.assert_called_once_with(123, 1)
        client.reset_mock()
        rx.journal.receive.side_effect = sqlite3.OperationalError("unavailable")
        Connection._message(rx, client, None, msg)
        client.ack.assert_not_called()
        client.disconnect.assert_called_once()
        self.assertNotIn("unavailable", rx.error)


class BrokerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            binaries()
        except FileNotFoundError as exc:
            raise unittest.SkipTest("Local Mosquitto unavailable") from exc

    def test_authenticated_recovery_over_real_mqtt(self):
        with TemporaryDirectory() as tmp:
            result = recovery(Path(tmp) / "restart.db")
        self.assertEqual(result["stored_sequences"], [0, 1, 2])
        self.assertEqual(result["queued"], 0)
        self.assertEqual(result["counts"]["duplicate"], 3)

    def test_concurrent_qos1_deliveries(self):
        with TemporaryDirectory() as tmp:
            result = benchmark(Path(tmp) / "traffic.db", devices=3, per_device=8)
        self.assertEqual((result["issued"], result["stored"], result["lost"]), (24, 24, 0))
        self.assertGreater(result["committed_per_second"], 0)
