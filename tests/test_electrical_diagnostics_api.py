"""Local-only GET contracts and offline-to-API round trip for the CEEW diagnostics."""
from dataclasses import asdict
import json
import os
import sqlite3
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import electrical_diagnostics as router
from src.electrical import archive
from src.electrical.diagnostics import GUIDANCE, MeterTrace, Policy
from src.electrical.evaluate import distribution, initialize, save_events
from src.electrical.investigation import Investigation
from tests.test_electrical_diagnostics import sample, zero


BASE = "/api/v1/electrical/diagnostics"


def client(peer="127.0.0.1"):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=(peer, 51234),
                      headers={"Authorization": "Bearer local-fixture"})


class DiagnosticApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="local-fixture"))
        self.client = client()
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        trace = MeterTrace.from_samples([sample(0, v=260), zero(1), sample(2, v=270),
                                         sample(3, i=0), sample(5, v=265)])
        save_events(db, "bareilly", "B001", trace, Policy())
        db.commit()
        study = Investigation()
        study.add(trace, "B001")
        district = dict(source=trace.source.value, meter_count=1, observed_slots=5,
                        missing_slots=1, distribution=distribution(db, "bareilly"), sensitivity={},
                        current_profiles={"B001": trace.current_profile(Policy())},
                        zero_current=study.result())
        self.fixture = dict(
            policy=asdict(Policy()), alternative={}, districts={"bareilly": district},
            guidance={k: dict(possible_explanation=r, engineering_check=c) for k, (r, c) in GUIDANCE.items()})
        self.summary = self.enterContext(patch.object(router, "read_summary", return_value=self.fixture))
        connect = sqlite3.connect
        snapshot = db.serialize()

        def memory_copy(database, **kwargs):
            self.assertTrue(database.endswith("events.sqlite3?mode=ro"))
            self.assertTrue(kwargs["uri"])
            copy = connect(":memory:")
            copy.deserialize(snapshot)
            copy.execute("PRAGMA query_only = ON")
            return copy

        self.enterContext(patch.object(archive.sqlite3, "connect", side_effect=memory_copy))

    def test_authorization_precedes_file_access(self):
        url = BASE + "/overview"
        self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer wrong"}).status_code, 401)
        self.assertEqual(client("192.0.2.1").get(url).status_code, 403)
        self.assertEqual(self.client.get(url, headers={"Forwarded": "for=local"}).status_code, 403)
        self.summary.assert_not_called()

    def test_get_only_and_no_store(self):
        for path in ("/events", "/zero-current", "/overview"):
            self.assertEqual(self.client.post(BASE + path).status_code, 405)
        response = self.client.get(BASE + "/overview")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        stats = response.json()["districts"]["bareilly"]["distribution"]
        self.assertEqual(stats["overvoltage"]["events"], 3)
        self.assertIsNone(stats["overcurrent"])

    def test_keyset_filter_integrity_and_review_evidence(self):
        url = BASE + "/events?district=bareilly&meter=B001&kind=overvoltage&limit=2"
        page = self.client.get(url).json()
        remaining = self.client.get(url + f"&after={page['next_after']}&repeated=true").json()
        self.assertEqual(len(page["events"]), 2)
        self.assertIsNone(remaining["next_after"])
        event, = remaining["events"]
        self.assertGreater(event["id"], page["next_after"])
        self.assertTrue(event["repeated"])
        self.assertEqual(event["severity"], "elevated")
        self.assertEqual(event["evidence"]["voltage_v"]["max"], 265)
        self.assertTrue(event["engineering_check"] and event["possible_explanation"])
        self.assertNotIn("BR01", str(page))
        unavailable = self.client.get(BASE + "/events?district=bareilly&kind=overcurrent").json()
        self.assertFalse(unavailable["screen_available"])
        self.assertEqual(unavailable["events"], [])

    def test_quality_investigation_and_validation(self):
        url = BASE + "/zero-current?district=bareilly"
        self.assertEqual(self.client.get(url).json()["counts"]["conflicts"], 1)
        meter = self.client.get(url + "&meter=B001").json()
        self.assertEqual(meter["counts"]["conflicts"], 1)
        self.assertEqual(self.client.get(url + "&meter=M001").status_code, 404)
        unavailable = self.client.get(
            BASE + "/events?district=bareilly&meter=B001&kind=abnormal_current").json()
        self.assertFalse(unavailable["screen_available"])
        for query in ("district=sgcc", "district=bareilly&limit=101", "district=bareilly&meter=BR01",
                      "district=bareilly&kind=unknown", "district=bareilly&after=-1"):
            self.assertEqual(self.client.get(BASE + "/events?" + query).status_code, 422)

    def test_unavailable_artifacts_fail_closed(self):
        self.summary.side_effect = ValueError("private path")
        response = self.client.get(BASE + "/overview")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private path", response.text)


@unittest.skipUnless((archive.ARCHIVE / "summary.json").exists(), "Local CEEW archive unavailable")
class SavedPilotTests(unittest.TestCase):
    def test_examples_and_checksums(self):
        directory = archive.ARCHIVE
        cases = directory / "representative_cases.json"
        manifest = json.loads((directory / "manifest.json").read_bytes())
        self.assertEqual(archive.sha256(cases), manifest["cases_sha256"])
        for row in json.loads(cases.read_bytes()):
            self.assertEqual(row["source"], archive.SOURCES[row["district"]].value)
            self.assertTrue(row["possible_explanation"] and row["engineering_check"])
        with self.assertRaises(ValueError):
            archive._verify(directory / "events.sqlite3", 0, 0, "mismatch")

    def test_real_coverage_and_event_reconciliation(self):
        summary = archive.read_summary()
        for district, expected in (("bareilly", (2919315, 462765, 184728, 38040)),
                                   ("mathura", (550560, 254400, 66550, 215))):
            info = summary["districts"][district]
            counts = info["distribution"]
            self.assertEqual((info["observed_slots"], info["missing_slots"],
                              counts["candidate_interruption"]["slots"],
                              counts["energy_with_zero_reported_current"]["slots"]), expected)
            self.assertEqual(info["zero_current"]["counts"]["conflicts"], expected[-1])
            page = archive.read_events(archive.ARCHIVE, summary, district, kind="missing_telemetry", limit=1)
            self.assertEqual(page["events"][0]["evidence"]["observed_slots"], 0)
