"""Read-only virtual telemetry access requires both local transport and research authorization."""
from contextlib import closing
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import telemetry
from src.telemetry.adapters import topic
from src.telemetry.broker import ROOT
from src.telemetry.journal import Journal, utc_ms
from src.telemetry.live import plans
from src.telemetry.schema import STREAM, Packet, Sample


BASE = "/api/v1/telemetry/simulated/devices"
NAME = "SIM_CONS_001"


class TelemetryApiTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "virtual.sqlite3"
        self.enterContext(patch.object(telemetry, "DATABASE", self.path))
        key = secrets.token_urlsafe()
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=key))
        self.headers = {"Authorization": "Bearer " + key}
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8000",
                                                  client=("127.0.0.1", 54000), headers=self.headers))
        self.events = f"{BASE}/{NAME}/events"

    def test_authentication_precedes_sqlite_and_methods_are_read_only(self):
        with patch.object(telemetry, "snapshot") as read:
            remote = TestClient(app, base_url="http://127.0.0.1:8000", client=("192.0.2.1", 55555),
                                headers=self.headers)
            for url in (BASE, self.events):
                self.assertEqual(remote.get(url).status_code, 403)
                self.assertEqual(self.client.get(url, headers={"Authorization": ""}).status_code, 401)
                self.assertEqual(self.client.get(url, headers={"X-Forwarded-For": "x"}).status_code, 403)
                for method in ("POST", "PUT", "PATCH", "DELETE"):
                    self.assertEqual(self.client.request(method, url).status_code, 405)
                with patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=""):
                    self.assertEqual(self.client.get(url).status_code, 403)
            read.assert_not_called()

    def test_missing_or_corrupt_store_never_created_or_exposed(self):
        self.assertEqual(self.client.get(BASE).status_code, 503)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"inconsistent file")
        response = self.client.get(self.events)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(self.path), response.text)

    def test_paginated_events_context_and_distinct_zero_null_and_gap(self):
        start = utc_ms() - 9000
        with closing(Journal(self.path)) as store:
            plan = store.provision(plans([NAME], start, 1000))[NAME]
            reading = Packet(plan.identity, "reading", 0, start, 1000, 0,
                             (Sample("current", 0, "A"), Sample("energy", None, "kWh")))
            store.receive(topic(ROOT, NAME, "reading"), reading.encode(), now=start, qos=1, retained=False)
            store.advance(start + 7001)
            response = self.client.get(BASE)
            self.assertEqual(response.headers["Cache-Control"], "private, no-store")
            data = response.json()
            self.assertTrue(data["is_simulated"])
            self.assertEqual(data["source"], STREAM)
            self.assertEqual(data["devices"][0]["missing"], 2)
            first = self.client.get(self.events, params={"limit": 1}).json()
            self.assertNotIn("checkpoint", response.text)
            self.assertEqual(first["session_id"], plan.identity.session_id)
            item, = first["events"]
            self.assertIsNone(item["measurements"]["energy"]["value"])
            self.assertEqual(item["measurements"]["current"]["value"], 0)
            self.assertIn("voltage.absent", item["flags"])
            later = self.client.get(self.events, params={"after": first["next_after"]}).json()
            gap, = later["events"]
            self.assertEqual((gap["kind"], gap["first_seq"], gap["last_seq"]), ("gap", 1, 2))
            self.assertNotIn("measurements", gap)
            self.assertEqual(self.client.get(self.events + "?limit=101").status_code, 422)
            self.assertEqual(self.client.get(self.events + "?after=-1").status_code, 422)
            self.assertEqual(self.client.get(BASE + "/unknown/events").status_code, 404)
            self.assertEqual(self.client.get(BASE.replace("simulated", "real")).status_code, 404)
