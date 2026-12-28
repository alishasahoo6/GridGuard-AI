"""GET, authorization, evidence integrity and source boundaries."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import fault_reasoning as router
from src.fault_reasoning.archive import DIRECTORY, page, summary
from src.fault_reasoning.guidance import GUIDES


BASE = "/api/v1/electrical/reasoning"


def client(host="127.0.0.1"):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=(host, 54000),
                      headers={"Authorization": "Bearer test-only"})


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        self.local = client()

    def test_access_precedes_artifact_read(self):
        with patch.object(router, "summary") as read:
            for endpoint in ("/overview", "/bareilly/cases", "/network/cases/1"):
                url = BASE + endpoint
                self.assertEqual(self.local.post(url).status_code, 405)
                self.assertEqual(self.local.get(url, headers={"Authorization": "Bearer wrong"}).status_code, 401)
                self.assertEqual(client("192.0.2.1").get(url).status_code, 403)
            read.assert_not_called()

    def test_missing_snapshot_fails_closed(self):
        with patch.object(router, "summary", side_effect=ValueError("private path")):
            response = self.local.get(BASE + "/overview")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private path", response.text)

    def test_query_validation(self):
        with patch.object(router, "summary", return_value={"rules": list(GUIDES)}):
            for endpoint in ("/sgcc/cases", "/network/cases?hypothesis=theft",
                             "/bareilly/cases?limit=101", "/power_quality/cases?after=-1"):
                self.assertEqual(self.local.get(BASE + endpoint).status_code, 422)


@unittest.skipUnless((DIRECTORY / "summary.json").is_file(), "Local 9.1 case archive unavailable")
class SavedTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        self.local = client()
        self.saved = summary(DIRECTORY)

    def test_saved_totals_and_rule_coverage(self):
        response = self.local.get(BASE + "/overview")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        groups = response.json()["groups"]
        self.assertEqual(set().union(*(set(g["hypotheses"]) for g in groups.values())), set(GUIDES))
        for district, count in (("bareilly", 97560), ("mathura", 21108)):
            self.assertEqual(groups[district]["cases"], count)
            result = page(DIRECTORY, district, outcome="insufficient_evidence", limit=1)["cases"][0]
            self.assertEqual(result["measurements"]["observed"]["value"], 0)
            self.assertFalse(result["hypotheses"])

    def test_group_scoped_case_and_simultaneous_signals(self):
        number = self.saved["groups"]["network"]["scenario_cases"]["phase_imbalance"]
        for other in ("mathura", "bareilly", "power_quality"):
            self.assertEqual(self.local.get(BASE + f"/{other}/cases/{number}").status_code, 404)
        result = self.local.get(BASE + f"/network/cases/{number}").json()
        self.assertTrue(result["scope"]["is_simulated"])
        self.assertEqual(len(result["hypotheses"]), 2)
        phases = next(h for h in result["hypotheses"] if h["hypothesis"] == "phase_overload")
        self.assertTrue(phases["contradictory_evidence"])

    def test_page_and_filter(self):
        url = BASE + "/bareilly/cases?hypothesis=undervoltage&limit=2"
        first = self.local.get(url).json()
        second = self.local.get(url + f"&after={first['next_after']}").json()
        self.assertEqual(len(first["cases"]), 2)
        self.assertGreater(second["cases"][0]["id"], first["cases"][-1]["id"])
        for case in first["cases"] + second["cases"]:
            self.assertFalse(case["scope"]["is_simulated"])
            self.assertIn("undervoltage", [h["hypothesis"] for h in case["hypotheses"]])
