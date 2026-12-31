"""Focused checks for electrical windows, lifecycle, API isolation and atomic replay."""
from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import telemetry
from src.live_diagnostics.engine import CHANNELS, STEP, aggregate, boundary, measure
from src.live_diagnostics.processor import Processor, diagnostics_path, view
from src.live_diagnostics.stress import lifecycle
from src.live_diagnostics.validation import summarize
from src.telemetry.adapters import topic
from src.telemetry.broker import ROOT, binaries
from src.telemetry.journal import Journal, snapshot
from src.telemetry.live import Fleet, READING_CREDIT, plans
from src.telemetry.schema import DEVICE, STREAM, UNITS, Packet, Sample


A, B = "SIM_CONS_001", "SIM_CONS_002"
START = 1_735_689_600_123
NORMAL = (.01, 230, 1, 50)
LOW = (.01, 190, 1, 50)
ZERO = (0, 0, 0, 0)


class LocalStream(unittest.TestCase):
    def setUp(self):
        self.source = Path(self.enterContext(TemporaryDirectory())) / "virtual.db"
        self.journal = self.enterContext(closing(Journal(self.source)))
        self.plans = self.journal.provision(plans([A, B], START + 60_000, 60_000))
        self.next = {A: 0, B: 0}

    def send(self, row=NORMAL, device=A, quality=None, offset=0):
        plan = self.plans[device]
        seq = self.next[device]
        values = tuple(Sample(k, v, UNITS[k], "suspect" if k == quality else "ok")
                       for k, v in zip(CHANNELS, row, strict=True))
        p = Packet(plan.identity, "reading", seq, plan.due(seq) + offset, 60_000, 0, values)
        status = self.journal.receive(topic(ROOT, device, p.kind), p.encode(),
                                      now=plan.due(seq), qos=1, retained=False)
        self.assertEqual(status, "accepted")
        self.next[device] += 1
        return p

    def slot(self, row=NORMAL, device=A, **kwargs):
        for _ in range(3):
            self.send(row, device, **kwargs)

    def drain(self, size=32):
        with closing(Processor(self.source)) as processor:
            while processor.process(size):
                pass
        with view(self.source) as (_, _, status):
            self.assertEqual(status["pending_journal_events"], 0)

    def rows(self, table):
        with view(self.source) as (db, _, _):
            return [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]

    def cases(self):
        return [json.loads(r["reasoning"]) for r in self.rows("investigations")]


class ElectricalTests(LocalStream):
    def test_incomplete_live_window_preserves_measurements_across_restart(self):
        self.send()
        self.send()
        self.drain()
        self.assertEqual(self.cases(), [])
        first = json.loads(self.rows("measurements")[0]["body"])
        self.assertAlmostEqual(first["mean_active_kw"], .6)
        self.assertEqual(first["voltage"]["status"], "within")
        self.assertEqual(first["start_ms"], START)
        self.send()
        self.drain()
        row, = self.rows("investigations")
        slot = json.loads(row["slot"])
        self.assertAlmostEqual(slot["values"]["energy"], .03)
        self.assertEqual(slot["model_offset_ms"], START % STEP)
        self.assertEqual((row["start_ms"], row["end_ms"]), (START, START + STEP))
        self.assertEqual(row["outcome"], "no_rule_triggered")
        self.assertEqual(self.rows("alerts"), [])

    def test_zero_interruption_restoration_and_report_evidence(self):
        self.slot(ZERO)
        self.slot()
        self.drain()
        down, up = self.cases()
        self.assertEqual(down["hypotheses"][0]["hypothesis"], "supply_interruption")
        self.assertEqual(up["hypotheses"][0]["hypothesis"], "supply_recovery")
        alert, = self.rows("alerts")
        self.assertEqual((alert["state"], alert["hits"]), ("recovered", 1))
        self.assertEqual(alert["recovery_report"], 6)
        report = self.rows("investigations")[0]["report"]
        for field in (A, self.plans[A].identity.session_id, down["scope"]["provenance"],
                      "supply_interruption", "Engineering checks"):
            self.assertIn(field, report)

    def test_bad_channel_withholds_only_dependent_checks(self):
        self.slot((.02, 230, None, 50))
        self.slot((.02, 190, None, 50))
        self.slot((.02, 230, 0, 50))
        self.drain()
        insufficient, independent, conflict = self.cases()
        self.assertEqual(insufficient["outcome"], "insufficient_evidence")
        self.assertNotIn("current_min", independent["measurements"])
        self.assertEqual([r["hypothesis"] for r in independent["hypotheses"]], ["undervoltage"])
        self.assertEqual(conflict["hypotheses"][0]["hypothesis"], "meter_inconsistency")

    def test_suspect_off_grid_and_mixed_slots_never_assert_a_fault(self):
        self.slot(LOW, quality="voltage")
        self.slot(LOW, offset=5)
        self.send(LOW)
        self.send()
        self.send()
        self.drain()
        self.assertTrue(all(c["outcome"] == "insufficient_evidence" for c in self.cases()))
        measurements = [json.loads(r["body"]) for r in self.rows("measurements")]
        self.assertIn("voltage.suspect", measurements[0]["flags"])
        self.assertIsNone(measurements[3]["mean_active_kw"])
        self.assertEqual(measurements[6]["voltage"]["status"], "low")
        self.assertEqual(self.rows("alerts"), [])

    def test_simultaneous_screens_keep_ties_and_counterevidence(self):
        self.slot((.01, 190, 1, 58))
        self.slot((.01, 190, 1, 0))
        self.drain()
        both, conflict = self.cases()
        self.assertEqual([h["rank"] for h in both["hypotheses"]], [1, 1])
        self.assertEqual([h["hypothesis"] for h in conflict["hypotheses"]],
                         ["meter_inconsistency", "undervoltage"])
        self.assertTrue(conflict["hypotheses"][1]["contradictory_evidence"])
        self.assertEqual(conflict["measurements"]["voltage_excess"]["value"], 51)

    def test_dedup_escalation_gap_unknown_recovery_and_recurrence(self):
        for _ in range(5):
            self.slot(LOW)
        self.drain(size=2)
        end = self.plans[A].due(17) + 5001
        self.journal.advance(end)
        self.next[A] = 18
        self.drain()
        alert, = self.rows("alerts")
        self.assertEqual((alert["state"], alert["severity"], alert["hits"]), ("unverified", "elevated", 5))
        self.slot(LOW)
        self.slot()
        self.slot(LOW)
        self.drain()
        first, second = self.rows("alerts")
        self.assertEqual(first["state"], "recovered")
        self.assertEqual(second["state"], "active")
        self.assertEqual([r["state"] for r in self.rows("transitions")],
                         ["active", "active", "unverified", "active", "recovered", "active"])

    def test_million_slot_gap_is_compact_and_does_not_produce_zero(self):
        self.journal.advance(self.plans[A].due(999_999) + 5001)
        self.drain()
        self.assertEqual(len(self.cases()), 2)
        for row in self.rows("investigations"):
            self.assertEqual(row["outcome"], "insufficient_evidence")
            self.assertEqual(json.loads(row["slot"])["slots"], 333_333)
        self.assertEqual(self.rows("alerts"), [])

    def test_second_consumer_cannot_create_duplicate_reports(self):
        self.slot(LOW)
        with closing(Processor(self.source)) as first, closing(Processor(self.source)) as other:
            first.process()
            with self.assertRaises(RuntimeError):
                other.process()
        self.drain()
        self.assertEqual(len(self.rows("alerts")), 1)
        self.assertEqual(len(self.rows("diagnostic_events")), 1)
        self.assertEqual(len(self.cases()), 1)

    def test_incompatible_cadence_cannot_borrow_energy_across_boundaries(self):
        plan = replace(self.plans[A], interval_ms=7000)
        edge = boundary(plan, {"first_seq": 25, "last_seq": 25})
        self.assertEqual(edge["slots"], 1)
        data = aggregate(plan, edge, [])
        self.assertIn("incompatible_cadence", data["issues"])
        self.assertEqual(data["values"], {})

    def test_long_run_escalates_without_reopening_or_double_counting(self):
        for _ in range(21):
            self.slot(LOW)
        self.drain()
        episode, = self.rows("diagnostic_events")
        alert, = self.rows("alerts")
        self.assertEqual((episode["kind"], episode["severity"]), ("undervoltage", "high"))
        self.assertEqual((alert["severity"], alert["hits"]), ("high", 21))
        self.assertEqual([r["severity"] for r in self.rows("transitions")], ["review", "elevated", "high"])
        self.assertEqual(self.cases()[-1]["measurements"]["observed"]["value"], 20)

    def test_expired_outbox_only_retires_finalized_ranges(self):
        plan = self.plans[A]
        for i in range(6):
            self.journal.stage(Packet(plan.identity, "reading", i, plan.due(i), 60_000, 0))
        self.journal.advance(plan.due(2) + plan.lateness_ms)
        self.assertEqual([p.sequence for p in self.journal.outstanding()], [2, 3, 4, 5])
        self.journal.advance(plan.due(2) + plan.lateness_ms + 1)
        self.assertEqual([p.sequence for p in self.journal.outstanding()], [3, 4, 5])
        self.journal.stage(Packet(plan.identity, "heartbeat", 0, START, 0, 0))
        self.journal.stage(Packet(plan.identity, "heartbeat", 1, START + 3000, 0, 0))
        with snapshot(self.source) as db:
            counts = dict(db.execute("SELECT status,total FROM counts"))
        self.assertEqual(counts, {"expired_at_gap": 3, "expired_heartbeat": 1})

    def test_transmitter_limits_outstanding_readings_without_blocking_heartbeat(self):
        journal, link = Mock(), Mock()
        plan = self.plans[A]
        journal.cursors.return_value = {A: (9, 0)}
        pending = [Packet(plan.identity, "reading", i, plan.due(i), 60_000, 0) for i in range(10)]
        beat = Packet(plan.identity, "heartbeat", 0, START, 0, 0)
        journal.outstanding.return_value = [*pending, beat]
        fleet = Fleet({}, {A: plan}, journal, {A: link})
        with patch("src.telemetry.live.utc_ms", return_value=plan.due(0)):
            fleet.step()
            fleet.step()
            self.assertEqual([c.args[0] for c in link.publish.call_args_list], [*pending[:READING_CREDIT], beat])
            journal.outstanding.return_value = pending[1:]
            fleet.step()
            self.assertEqual(link.publish.call_args.args[0].sequence, READING_CREDIT)

    def test_rollback_restores_cursor_window_and_alert(self):
        self.slot(LOW)
        with closing(Processor(self.source)) as p:
            p.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON alerts BEGIN
                            SELECT RAISE(ABORT, 'test rollback'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                p.process()
            self.assertEqual(p.cursor, 0)
            self.assertEqual(p.db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0], 0)
            p.db.execute("DROP TRIGGER fail")
        self.drain()
        self.assertEqual(len(self.rows("transitions")), 1)

    def test_physical_or_substituted_packet_is_rejected(self):
        p = self.send()
        with snapshot(self.source) as db:
            event = dict(db.execute("SELECT * FROM events").fetchone())
        for identity in (replace(p.identity, source=DEVICE), self.plans[B].identity):
            with self.assertRaises(ValueError):
                measure(self.plans[A], dict(event, packet=replace(p, identity=identity).encode()))

    def test_conditional_accuracy_excludes_abstention_but_includes_quiet_miss(self):
        base = dict(primary="undervoltage", covered=True, top1=1, top3=1, control=False,
                    false_alarm=False, same_ranks=True, same_outcome=True)
        lost = dict(base, covered=False)
        result = summarize([base, lost, dict(base, top1=0, top3=0)])
        self.assertEqual(result["conditional_top1"], .5)
        self.assertEqual(result["overall_top3"], 1 / 3)
        self.assertIsNone(summarize([lost])["conditional_top1"])


class DiagnosticAccessTests(LocalStream):
    def setUp(self):
        super().setUp()
        token = secrets.token_urlsafe()
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=token))
        self.enterContext(patch.object(telemetry, "DATABASE", self.source))
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8000",
                                                  client=("127.0.0.1", 45100),
                                                  headers={"Authorization": "Bearer " + token}))
        self.base = "/api/v1/telemetry/simulated/devices/" + A

    def test_private_read_only_and_no_implicit_database(self):
        for route in ("measurements", "diagnostic-events", "alerts", "alerts/1/transitions",
                      "investigations", "investigations/3"):
            path = self.base + "/" + route
            self.assertEqual(self.client.get(path, headers={"Authorization": ""}).status_code, 401)
            self.assertEqual(self.client.get(path, headers={"Forwarded": "for=localhost"}).status_code, 403)
            self.assertEqual(self.client.post(path).status_code, 405)
            self.assertEqual(self.client.get(path).status_code, 503)
        self.assertFalse(diagnostics_path(self.source).exists())

    def test_paging_source_isolation_and_progress(self):
        self.slot(LOW)
        self.drain()
        self.send(device=B)
        response = self.client.get(self.base + "/measurements?after=1&limit=1")
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        body = response.json()
        self.assertTrue(body["is_simulated"])
        self.assertEqual(body["source"], STREAM)
        self.assertEqual(body["progress"]["pending_journal_events"], 1)
        self.assertEqual(body["next_after"], 2)
        self.assertEqual(body["items"][0]["source_id"], 2)
        for route in ("diagnostic-events", "alerts?state=active", "investigations", "alerts/1/transitions"):
            self.assertEqual(len(self.client.get(self.base + "/" + route).json()["items"]), 1)
        report = self.client.get(self.base + "/investigations/3").json()
        self.assertEqual(report["case"]["outcome"], "hypotheses")
        self.assertIn("undervoltage", report["report"])
        for route in ("/investigations/3", "/alerts/1/transitions"):
            self.assertEqual(self.client.get(self.base.replace(A, B) + route).status_code, 404)
        for route in ("/measurements?limit=101", "/alerts?state=other", "/investigations?after=-1"):
            self.assertEqual(self.client.get(self.base + route).status_code, 422)
        self.assertEqual(self.client.get(self.base.replace("simulated", "real") + "/alerts").status_code, 404)

    def test_changed_telemetry_session_cannot_show_old_investigation(self):
        self.slot(LOW)
        self.drain()
        with self.journal.transaction() as db:
            state = json.loads(db.execute("SELECT checkpoint FROM devices WHERE device=?", (B,)).fetchone()[0])
            state["schedule"]["identity"]["session_id"] = "other"
            db.execute("UPDATE devices SET checkpoint=? WHERE device=?", (json.dumps(state), B))
        self.assertEqual(self.client.get(self.base + "/investigations").status_code, 503)
        with self.assertRaises(ValueError):
            Processor(self.source)


class LiveTransportTests(unittest.TestCase):
    def test_real_mqtt_replay_and_restart(self):
        try:
            binaries()
        except FileNotFoundError:
            self.skipTest("Mosquitto is not installed")
        with TemporaryDirectory() as root:
            result = lifecycle(Path(root) / "stream.db")
        self.assertEqual((result["reports"], result["abstained"]), (16, 3))
        self.assertEqual(result["sag_transitions"][-1][0], "recovered")
