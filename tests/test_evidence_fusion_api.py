"""Private, GET-only source boundaries and saved ranking reproducibility."""
import csv
import gzip
import os
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import evidence_fusion as router
from src.evidence_fusion import archive
from src.fault_reasoning.archive import DIRECTORY as PRIOR


BASE = "/api/v1/electrical/fusion"


class LocalAccess(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe()
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=self.key))
        self.local = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 54000),
                                headers={"Authorization": "Bearer " + self.key})


class AccessTests(LocalAccess):
    def test_auth_and_method_checks_precede_archive_access(self):
        with patch.object(router, "summary") as read:
            remote = TestClient(app, base_url="http://127.0.0.1:8000", client=("192.0.2.1", 54000),
                                headers={"Authorization": "Bearer " + self.key})
            for path in ("/overview", "/network/cases", "/mathura/cases/1"):
                url = BASE + path
                for method in ("POST", "PUT", "DELETE"):
                    self.assertEqual(self.local.request(method, url).status_code, 405)
                self.assertEqual(remote.get(url).status_code, 403)
                self.assertEqual(self.local.get(url, headers={"Authorization": ""}).status_code, 401)
                wrong = self.local.get(url, headers={"Authorization": "Bearer " + secrets.token_urlsafe()})
                self.assertEqual(wrong.status_code, 401)
                self.assertEqual(self.local.get(url, headers={"X-Forwarded-For": "x"}).status_code, 403)
            with patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=""):
                self.assertEqual(self.local.get(BASE + "/overview").status_code, 403)
            read.assert_not_called()

    def test_input_filters(self):
        with patch.object(router, "summary", return_value={}), patch.object(router, "ranked_page") as read:
            for path in ("/sgcc/cases", "/power_quality/cases?after=-1", "/network/cases?limit=101",
                         "/bareilly/cases?hypothesis=theft", "/mathura/cases?outcome=confirmed",
                         "/network/cases/0"):
                self.assertEqual(self.local.get(BASE + path).status_code, 422, path)
            read.assert_not_called()

    def test_corrupt_or_missing_archive_and_bad_page_fail_closed(self):
        with patch.object(router, "summary", side_effect=OSError("sensitive path")):
            response = self.local.get(BASE + "/overview")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("sensitive path", response.text)
        with patch.object(router, "summary", return_value={}), \
                patch.object(router, "ranked_page", side_effect=ValueError("private evidence")):
            response = self.local.get(BASE + "/network/cases")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private evidence", response.text)


@unittest.skipUnless((archive.DIRECTORY / "summary.json").is_file()
                     and (PRIOR / "summary.json").is_file(), "Private ranking study unavailable")
class SavedTests(LocalAccess):
    def test_study_rejects_changed_inputs_or_policy(self):
        with patch.object(archive.reasoning, "summary", return_value={"case_sha256": "changed"}):
            with self.assertRaises(ValueError):
                archive.summary()
        with patch.object(archive, "policies", return_value={}):
            with self.assertRaises(ValueError):
                archive.summary()

    def test_overview_preserves_independent_counts_and_sensitivity(self):
        response = self.local.get(BASE + "/overview")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        groups = response.json()["groups"]
        self.assertEqual(set(groups), {"bareilly", "mathura", "network", "power_quality"})
        for name, count in (("bareilly", 97560), ("mathura", 21108), ("network", 12), ("power_quality", 8)):
            data = groups[name]
            self.assertEqual(data["cases"], count)
            self.assertEqual(sum(data["outcomes"].values()), count)
            self.assertLessEqual(data["tied_first"], data["simultaneous"])
            self.assertEqual(set(data["sensitivity"]), set(archive.VARIANTS))
        self.assertEqual(groups["network"]["sensitivity"]["fourfold_bound"]["points_changed"], 1)
        self.assertGreater(groups["bareilly"]["sensitivity"]["no_contradiction_cost"]["rank_changed"], 0)

    def test_pagination_retains_all_candidates_and_gap_abstention(self):
        url = BASE + "/bareilly/cases?hypothesis=undervoltage&limit=2"
        first = self.local.get(url).json()
        second = self.local.get(url + f"&after={first['next_after']}").json()
        self.assertGreater(second["cases"][0]["id"], first["cases"][-1]["id"])
        for case in first["cases"] + second["cases"]:
            self.assertFalse(case["scope"]["is_simulated"])
            self.assertIn("undervoltage", [h["hypothesis"] for h in case["hypotheses"]])
        for district in ("mathura", "bareilly"):
            gap = self.local.get(BASE + f"/{district}/cases?outcome=insufficient_evidence&limit=1")
            case = gap.json()["cases"][0]
            self.assertEqual(case["measurements"]["observed"]["value"], 0)
            self.assertEqual(case["hypotheses"], [])
            self.assertTrue(case["verification"])

    def test_detail_matches_ledger_and_cannot_cross_sources(self):
        before = {p: p.stat().st_mtime_ns for d in (archive.DIRECTORY, PRIOR) for p in d.iterdir() if p.is_file()}
        result = self.local.get(BASE + "/network/cases?run=overload&hypothesis=phase_overload").json()
        case = result["cases"][0]
        self.assertEqual([h["rank"] for h in case["hypotheses"]], [1, 1])
        number = case["id"]
        for other in ("mathura", "bareilly", "power_quality"):
            self.assertEqual(self.local.get(BASE + f"/{other}/cases/{number}").status_code, 404)
        full = self.local.get(BASE + f"/network/cases/{number}").json()
        self.assertEqual(full["hypotheses"], case["hypotheses"])
        self.assertTrue(full["scope"]["is_simulated"])
        self.assertEqual(len(full["verification"]), 1)
        with gzip.open(archive.DIRECTORY / "network.csv.gz", "rt", newline="", encoding="utf-8") as handle:
            stored = {r["hypothesis"]: r for r in csv.DictReader(handle) if int(r["case_id"]) == number}
        for h in full["hypotheses"]:
            row = stored[h["hypothesis"]]
            self.assertEqual(int(row["points"]), h["strength"]["points"])
            self.assertEqual(int(row["rank"]), h["rank"])
        self.assertEqual(before, {p: p.stat().st_mtime_ns for d in (archive.DIRECTORY, PRIOR)
                                  for p in d.iterdir() if p.is_file()})
