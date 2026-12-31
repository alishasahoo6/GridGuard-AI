"""ESP32 contract, DC isolation, durable delivery and shared C++ firmware checks."""
from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.live_diagnostics.engine import measure
from src.telemetry.adapters import topic
from src.telemetry.broker import READER, ROOT, binaries
from src.telemetry.dc import DcJournal, database
from src.telemetry.dc_mqtt import PrivateBroker
from src.telemetry.dc_validation import DEVICE as NAME, exercise
from src.telemetry.journal import Journal
from src.telemetry.receiver import Schedule
from src.telemetry.schema import DEVICE, INA219_DC, MOCK_DC, STREAM, UNITS, Identity, Packet, Sample, decode


START = 1_767_225_600_000


def reading(seq=0, boot=1, start=START, *, mock=True, volts=5, amps=.1, energy=None):
    identity = Identity(NAME if mock else "DC_001", f"dc{boot}_{start}", STREAM if mock else DEVICE,
                        MOCK_DC if mock else INA219_DC)
    samples = tuple(Sample(name, value, UNITS[name], "invalid" if value is None else "ok")
                    for name, value in (("voltage", volts), ("current", amps), ("energy", energy),
                                        ("frequency", None)))
    return Packet(identity, "reading", seq, start + seq * 1000, 1000, 150, samples)


class DcTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root / "mock.db"
        self.store = self.enterContext(closing(DcJournal(self.path, NAME, mock=True)))

    def send(self, p, now=None, *, store=None, route=None, qos=1, retained=False):
        return (store or self.store).receive(route or topic(ROOT, p.identity.device_id, p.kind),
                                             p.encode(), qos=qos, retained=retained,
                                             now=p.timestamp_ms if now is None else now)

    def rows(self):
        return self.store.db.execute("""SELECT kind,first_seq,last_seq,voltage_v,current_a,power_w,
                                        energy_kwh,packet FROM events ORDER BY id""").fetchall()

    def test_v1_units_and_no_ac_quantities(self):
        data = reading()
        self.assertEqual(decode(data.encode()), data)
        self.assertEqual(self.send(data), ("accepted", b"dc1_1767225600000/0"))
        self.send(reading(1, energy=.5 / 3600000))
        first, last = self.rows()
        self.assertEqual(first[3:7], (5, .1, .5, None))
        self.assertAlmostEqual(last[6], .5 / 3600000, places=15)
        self.assertEqual(decode(first[-1]), data)
        self.assertIn(b'"frequency":{"quality":"invalid","unit":"Hz","value":null}', first[-1])
        flags = json.loads(self.store.db.execute("SELECT flags FROM events ORDER BY id LIMIT 1").fetchone()[0])
        for key in ("frequency", "harmonics", "reactive_power", "power_factor"):
            self.assertIn(key + ".unsupported", flags)

    def test_zero_is_distinct_from_sensor_failure(self):
        self.send(reading(volts=0, amps=0))
        self.send(reading(1, volts=0, amps=0, energy=0))
        self.send(reading(2, volts=None, amps=None))
        first, zero, failed = self.rows()
        self.assertEqual(first[3:7], (0, 0, 0, None))
        self.assertEqual(zero[3:7], (0, 0, 0, 0))
        self.assertEqual(failed[3:7], (None,) * 4)

    def test_reject_wrong_units_frequency_and_bad_profile(self):
        p = reading()
        ac = tuple(Sample("frequency", 50, "Hz") if s.name == "frequency" else s for s in p.samples)
        for wrong in (replace(p, samples=ac), replace(p, samples=()), replace(p, interval_ms=2000),
                      reading(volts=230), reading(amps=-.1), reading(amps=.21), reading(energy=.01),
                      replace(p, identity=replace(p.identity, origin="virtual_fleet")),
                      replace(p, identity=replace(p.identity, session_id="not-a-boot"))):
            self.assertEqual(self.send(wrong), ("invalid_profile", None))
        for raw in (b"bad", p.encode().replace(b'"kWh"', b'"Wh"'), p.encode().replace(b'"Hz"', b'"var"')):
            self.assertEqual(self.store.receive(topic(ROOT, NAME, "reading"), raw,
                                                qos=1, retained=False), ("invalid_profile", None))
        self.assertFalse(self.rows())

    def test_qos_topic_and_retained_message_binding(self):
        p = reading()
        for options in (dict(qos=0), dict(retained=True), dict(route=topic(ROOT, "DC_001", "reading")),
                        dict(route=topic(ROOT, NAME, "heartbeat"))):
            self.assertIsNone(self.send(p, **options)[1])
        self.assertFalse(self.rows())

    def test_only_current_authorized_profile_and_database(self):
        hardware = reading(mock=False)
        self.assertEqual(self.send(hardware), ("invalid_profile", None))
        with self.assertRaises(ValueError):
            DcJournal(self.path, "DC_001", mock=False)
        with closing(DcJournal(self.root / "device.db", "DC_001", mock=False)) as physical:
            self.assertEqual(self.send(reading(), store=physical), ("invalid_profile", None))
            self.assertEqual(self.send(hardware, store=physical)[0], "accepted")
        self.assertNotEqual(database(NAME, True), database("DC_001", False))
        for name in ("../exec", "SIM_CONS_001", "DC_001", "MOCK_DC_#", "MOCK_DC_" + "a" * 60):
            with self.assertRaises(ValueError):
                database(name, True)

    def test_virtual_journal_and_ac_adapter_refuse_dc(self):
        with closing(Journal(self.root / "ac.db")) as journal:
            for p in (reading(), reading(mock=False)):
                plan = Schedule(p.identity, START, 1000, tuple(UNITS), clock_tolerance_ms=250)
                with self.assertRaises(ValueError):
                    journal.provision({p.identity.device_id: plan})
                with self.assertRaises(ValueError):
                    measure(plan, {"device": p.identity.device_id, "first_seq": 0, "last_seq": 0})
        with self.assertRaises(ValueError):
            Journal(self.path)

    def test_pending_duplicate_replay_and_timeout(self):
        p = reading(1)
        self.assertEqual(self.send(p)[0], "buffered")
        self.assertEqual(self.send(p), ("duplicate", b"dc1_1767225600000/1"))
        self.assertEqual(self.send(reading(1, volts=4)), ("conflict", None))
        self.assertFalse(self.rows())
        self.store.close()
        with closing(DcJournal(self.path, NAME, mock=True)) as store:
            store.advance(START + 20001)
            self.assertEqual(self.send(reading(), START + 20002, store=store), ("late", None))
            self.assertEqual(self.send(p, START + 20003, store=store)[0], "duplicate")
            self.assertEqual(store.db.execute("SELECT kind FROM events ORDER BY id").fetchall(),
                             [("gap",), ("reading",)])

    def test_clock_skew_future_and_old_generation_cannot_replace_session(self):
        p = reading()
        self.send(p)
        future = reading(boot=2, start=START + 5000)
        self.assertEqual(self.send(future, START + 1000), ("future", None))
        self.assertEqual(self.send(replace(future, clock_error_ms=None)), ("unsynchronized", None))
        self.assertEqual(self.send(replace(future, timestamp_ms=future.timestamp_ms + 101)),
                         ("timestamp_mismatch", None))
        self.assertEqual(self.send(p, START + 5000)[0], "duplicate")
        self.assertEqual(self.send(future)[0], "accepted")
        self.assertEqual(self.send(p, START + 6000), ("retired_session", None))
        self.assertEqual([row[:3] for row in self.rows()],
                         [("reading", 0, 0), ("gap", 1, 4), ("reading", 0, 0)])

    def test_pending_committed_reading_survives_boot_change(self):
        self.assertEqual(self.send(reading(1))[0], "buffered")
        self.assertEqual(self.send(reading(boot=2, start=START + 1000)), ("overlapping_session", None))
        self.assertEqual(self.send(reading(boot=2, start=START + 2000))[0], "accepted")
        self.assertEqual([r[:3] for r in self.rows()], [("gap", 0, 0), ("reading", 1, 1), ("reading", 0, 0)])

    def test_heartbeat_dedup_and_rollback(self):
        hb = Packet(reading().identity, "heartbeat", 0, START, 0, 150)
        self.assertEqual(self.send(hb), ("heartbeat", None))
        self.assertEqual(self.send(hb), ("duplicate", None))
        self.assertEqual(self.send(replace(hb, sequence=1)), ("invalid_profile", None))
        with self.assertRaises(ValueError):
            self.send(hb, START - 1)
        self.assertEqual(self.rows()[0][3:7], (None,) * 4)

    def test_no_receipt_after_failed_transaction(self):
        self.store.db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON counts
                                  BEGIN SELECT RAISE(ABORT,'failed commit'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.send(reading())
        self.assertFalse(self.rows())
        self.store.db.execute("DROP TRIGGER interrupt")
        self.assertEqual(self.send(reading())[0], "accepted")

    def test_private_tls_configuration(self):
        for host in ("0.0.0.0", "8.8.8.8", "224.0.0.1", "::1", "example.org"):
            with self.assertRaises(ValueError):
                PrivateBroker(host, 8883, "ca.pem")
        broker = PrivateBroker("192.168.1.2", 8883, "ca.pem")
        client = Mock()
        with patch.dict(os.environ, GRIDGUARD_DC_READER_PASSWORD=""):
            with self.assertRaises(ValueError):
                broker.authenticate(client, READER)
        with patch.dict(os.environ, GRIDGUARD_DC_READER_PASSWORD=secrets.token_urlsafe()):
            broker.authenticate(client, READER)
        client.tls_set.assert_called_once_with(ca_certs="ca.pem")
        client.tls_insecure_set.assert_not_called()
        client.username_pw_set.assert_called_once()


class NativeTests(unittest.TestCase):
    def test_host_firmware_to_real_tls_mqtt(self):
        try:
            binaries()
        except FileNotFoundError:
            self.skipTest("Mosquitto is unavailable")
        if not all(shutil.which(tool) for tool in ("openssl", "g++")):
            self.skipTest("C++ and OpenSSL tools are required")
        result = exercise()
        self.assertEqual(result["offline"], {"reading": 16, "gap": 8})
        self.assertEqual(result["tls_mqtt"]["readings"], 9)
        self.assertEqual(result["tls_mqtt"]["final_depth"], 0)
