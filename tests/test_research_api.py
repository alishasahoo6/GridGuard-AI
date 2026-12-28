"""Contracts for the Phase 7.9 archive. No fitted model or evaluation runner is needed."""
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from src.api.app import app
from src.api import research_artifacts as archive


PREFIX = "/api/v1/research/"
PANEL = f"{archive.FINAL}/confirmation_1035.npz"
SEAL = f"{archive.FINAL}/sealed_predictions.json"
ORDER = f"{archive.DEV}/year/predictions/order.csv"
DEV_SCORES = f"{archive.DEV}/year/predictions/clean.npz"


def local_client(peer="127.0.0.1"):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=(peer, 50100),
                      headers={"Authorization": "Bearer test-only"})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def npz(**values):
    stream = io.BytesIO()
    np.savez(stream, **values)
    return stream.getvalue()


class ResearchContractTests(unittest.TestCase):
    """Use the repository freeze and in-memory files with synthetic consumer IDs."""

    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        self.client = local_client()
        self.files = {
            ORDER: b"consumer_id,phase_7_partition,target_label\nother,fold_0,private\n001,fold_1,private\n",
            DEV_SCORES: npz(rocket=[.1, .7], rocket_flag=[False, True],
                            blend_clean=[.1, .8], blend_clean_flag=[False, True],
                            blend_augmented=[.1, .2], blend_augmented_flag=[False, False]),
        }
        lock = json.loads((archive.ROOT / archive.LOCK).read_bytes())
        lock["files"].update({name: sha(data) for name, data in self.files.items()})
        self.files[archive.LOCK] = json.dumps(lock).encode()
        self.cutoff = lock["policies"]["1035_01"]["clean"]["threshold"]
        self.files[PANEL] = npz(
            ids=["A01"], scope=["01"], recent90_removed=[84],
            recent90_rocket=[.6], recent90_rocket_flag=[True],
            recent90_clean=[self.cutoff], recent90_clean_flag=[True],
            recent90_robust=[.05], recent90_robust_flag=[False],
        )
        digest = sha(self.files[archive.LOCK])
        self.files[SEAL] = json.dumps({
            "protocol": "fixture", "inputs": digest, "panels": {"confirmation_1035": sha(self.files[PANEL])},
        }).encode()
        self.files[archive.VERIFICATION] = json.dumps({
            "protocol": "fixture", "lock": digest,
            "sha256": {key: sha(self.files[key]) for key in (PANEL, SEAL)},
        }).encode()
        self.enterContext(patch.dict(archive.PINS, {archive.VERIFICATION: sha(self.files[archive.VERIFICATION])}))

        def read_bytes(path):
            name = path.relative_to(archive.ROOT).as_posix()
            if name not in self.files:
                raise FileNotFoundError(path)
            return self.files[name]

        self.enterContext(patch.object(Path, "read_bytes", read_bytes))

    def test_openapi_is_typed_and_read_only(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        routes = {k: v for k, v in paths.items() if k.startswith(PREFIX)}
        self.assertEqual(len(routes), 9)
        for methods in routes.values():
            self.assertEqual(set(methods), {"get"})
            self.assertEqual(methods["get"]["security"], [{"LocalResearchKey": []}])
            responses = methods["get"]["responses"]
            self.assertIn("$ref", responses["200"]["content"]["application/json"]["schema"])
            self.assertIn("503", responses)
        self.assertEqual(self.client.post(PREFIX + "metrics").status_code, 405)
        self.assertEqual(self.client.get(PREFIX + "predictions").status_code, 404)

    def test_all_research_views_require_local_authorization_before_file_access(self):
        with patch.object(archive.Archive, "_checked") as read:
            for route in ("overview", "models", "metrics", "comparisons", "budgets", "robustness",
                          "subgroups", "acceptance", "predictions/A01"):
                url = PREFIX + route
                self.assertEqual(self.client.get(url, headers={"Authorization": ""}).status_code, 401)
                self.assertEqual(self.client.get(url, headers={"Authorization": "Bearer wrong"}).status_code, 401)
                self.assertEqual(local_client("192.0.2.1").get(url).status_code, 403)
            for headers in ({"Origin": "https://example.org"}, {"Host": "example.org"},
                            {"X-Forwarded-For": "127.0.0.1"}):
                self.assertEqual(self.client.get(PREFIX + "overview", headers=headers).status_code, 403)
            with patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=""):
                self.assertEqual(self.client.get(PREFIX + "overview").status_code, 403)
            read.assert_not_called()
        self.assertEqual(TestClient(app).get("/api/v1/health").status_code, 200)

    def test_development_lookup_preserves_id_and_held_out_scope(self):
        response = self.client.get(PREFIX + "predictions/001?track=development_365")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        body = response.json()
        self.assertEqual(body["consumer_id"], "001")
        self.assertEqual(body["panel"]["stage"], "development")
        self.assertEqual(body["artifacts"][ORDER], sha(self.files[ORDER]))
        self.assertEqual(body["artifacts"][DEV_SCORES], sha(self.files[DEV_SCORES]))
        self.assertNotIn("target_label", response.text)
        self.assertNotIn("private", response.text)
        self.assertNotIn("other", response.text)
        models = {r["fit"]["model"]: r for r in body["items"]}
        self.assertEqual(models["clean"]["score_key"], "blend_clean")
        self.assertEqual(models["clean"]["score"], .8)
        self.assertEqual(models["robust"]["fit"]["training_folds"], "02")
        self.assertFalse(models["robust"]["saved_flag"])
        self.assertEqual(models["rocket"]["fit"]["role"], "reference")

    def test_sealed_lookup_uses_saved_inclusive_flag_and_fold_policy(self):
        with patch.object(np, "load", wraps=np.load) as load:
            response = self.client.get(PREFIX + "predictions/A01?track=confirmation_1035&scenario=recent90")
        self.assertEqual(response.status_code, 200)
        self.assertIs(load.call_args.kwargs["allow_pickle"], False)
        body = response.json()
        self.assertEqual(body["readings_removed"], 84)
        self.assertEqual(body["artifacts"][PANEL], sha(self.files[PANEL]))
        self.assertIn(SEAL, body["artifacts"])
        clean = next(r for r in body["items"] if r["fit"]["model"] == "clean")
        self.assertEqual(clean["score"], self.cutoff)
        self.assertTrue(clean["saved_flag"])
        self.assertEqual(clean["fit"]["training_folds"], "01")
        self.assertEqual(clean["fit"]["cnn_arm"], "stats")
        self.assertEqual(len(clean["fit"]["cnn_sha256"]), 64)
        self.assertEqual(clean["fit"]["threshold"], self.cutoff)

    def test_exact_lookup_never_falls_back_or_returns_a_roster(self):
        for query in ("1?track=development_365", "a01?track=confirmation_1035&scenario=recent90",
                      "001?track=confirmation_1035&scenario=recent90"):
            self.assertEqual(self.client.get(PREFIX + "predictions/" + query).status_code, 404)

    def test_unknown_panels_and_incompatible_scenarios_are_rejected(self):
        self.files.clear()  # Validation must work even without the private archive.
        for query in ("metrics", "metrics?track=external_1035", "metrics?track=../unknown",
                      "comparisons?track=development_365", "budgets?track=confirmation_365&scenario=early90",
                      "predictions/001?track=development_365&scenario=recent14"):
            with self.subTest(query=query):
                response = self.client.get(PREFIX + query)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"][0], "query")

    def test_drift_fails_before_numpy_and_does_not_expose_paths(self):
        for name in (archive.VERIFICATION, archive.LOCK, PANEL, SEAL, ORDER, DEV_SCORES):
            query = "001?track=development_365" if name in (ORDER, DEV_SCORES) else (
                "A01?track=confirmation_1035&scenario=recent90")
            with self.subTest(file=name), patch.dict(self.files, {name: b"changed"}), patch.object(np, "load") as load:
                response = self.client.get(PREFIX + "predictions/" + query)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn(name, response.text)
                load.assert_not_called()

    def test_missing_archive_does_not_affect_operational_routes(self):
        del self.files[archive.VERIFICATION]
        self.assertEqual(self.client.get(PREFIX + "overview").status_code, 503)
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)
        with patch("src.api.routers.consumers._load_rankings_with_features") as rankings:
            self.client.get(PREFIX + "metrics?track=confirmation_365")
            rankings.assert_not_called()


@unittest.skipUnless((archive.ROOT / archive.VERIFICATION).is_file(), "Private Phase 7 archive unavailable")
class SavedResearchTests(unittest.TestCase):
    """Verify the accepted local aggregates without reading any consumer IDs or outcomes."""

    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        cls.client = local_client()

    def get(self, endpoint, **params):
        response = self.client.get(PREFIX + endpoint, params=params)
        self.assertEqual(response.status_code, 200, endpoint)
        body = response.json()
        self.assertTrue(body["research_only"])
        self.assertFalse(body["deployment_ready"])
        self.assertFalse(body["automatic_enforcement"])
        self.assertEqual(body["label_type"], "retrospective_proxy")
        self.assertIn("NOT confirmed theft", body["disclosure"])
        self.assertIn(archive.LOCK, body["artifacts"])
        return body

    def test_panel_roles_and_exposure(self):
        overview = self.get("overview")
        self.assertTrue(overview["phase_7_8_accepted"])
        self.assertEqual(overview["optimization_cycle"], "closed")
        panels = {p["track"]: p for p in overview["panels"]}
        self.assertEqual(len(panels), 7)
        self.assertEqual(panels["development_1035"]["scored"], 12659)
        self.assertEqual(panels["confirmation_1035"]["coverage"]["history_eligible"], 4295)
        self.assertEqual(panels["confirmation_1035"]["scored"], 4222)
        self.assertEqual(panels["external_365"]["proxy"], "CHK_STATE")
        self.assertNotIn("early90", panels["external_365"]["scenarios"])
        self.assertEqual(panels["historical_365"]["decision"], "descriptive only")
        self.assertTrue(overview["limitations"])

    def test_fits_are_the_original_two_comparators_and_reference(self):
        data = self.get("models")
        self.assertEqual(len(data["summary_features"]), 27)
        self.assertEqual(data["verified_input_count"], 67)
        self.assertEqual(len(data["fits"]), 18)
        for fit in data["fits"]:
            self.assertEqual(fit["calibration"], "identity")
            self.assertEqual(fit["cnn_weight"] + fit["rocket_weight"], 1)
            if fit["model"] == "rocket":
                self.assertIsNone(fit["cnn_sha256"])
            else:
                self.assertEqual(fit["role"], "comparator")
                self.assertEqual(fit["rocket_weight"], .5)
                self.assertEqual(fit["phase"], "7.3B")
                clean = "stats" if fit["history_days"] == 1035 else "clean"
                self.assertEqual(fit["cnn_arm"], clean if fit["model"] == "clean" else "augmented")

    def test_development_blends_and_budget_mapping(self):
        for days, ap, hits in [(365, .3623612, 317), (1035, .5811681, 366)]:
            track = f"development_{days}"
            scores = self.get("metrics", track=track)
            clean = next(m for m in scores["items"] if m["model"] == "clean")
            self.assertAlmostEqual(clean["ap"], ap, places=6)
            self.assertEqual({m["model"] for m in scores["items"]}, {"rocket", "clean", "robust"})
            self.assertTrue(all("blend_" not in r["reference"] for r in scores["intervals"]))
            budgets = self.get("budgets", track=track)["items"]
            self.assertEqual(len(budgets), 21)
            self.assertEqual(next(b["positives_found"] for b in budgets
                                  if b["model"] == "clean" and b["inspections"] == 500), hits)
            self.assertEqual(len(self.get("subgroups", track=track)["items"]), 27)
            gaps = self.get("robustness", track=track)["items"]
            gap = next(g for g in gaps if g["scenario"] == "recent90" and g["model"] == "robust")
            damaged = self.get("budgets", track=track, scenario="recent90")["items"]
            self.assertEqual(next(b["precision"] for b in damaged
                                  if b["model"] == "robust" and b["inspections"] == 500), gap["p500"])

    def test_final_tables_cover_every_panel_and_preserve_nulls(self):
        total = Counter()
        nulls = 0
        for p in self.get("overview")["panels"]:
            if p["stage"] != "final":
                continue
            track = p["track"]
            total["coverage"] += 1
            comparison = self.get("comparisons", track=track)
            total["matched"] += len(comparison["items"])
            total["matched_intervals"] += len(comparison["intervals"])
            gaps = self.get("robustness", track=track)["items"]
            total["robustness"] += len(gaps)
            for scenario in p["scenarios"]:
                selection = dict(track=track, scenario=scenario)
                result = self.get("metrics", **selection)
                total["metrics"] += len(result["items"])
                total["intervals"] += len(result["intervals"])
                total["budgets"] += len(self.get("budgets", **selection)["items"])
                groups = self.get("subgroups", **selection)["items"]
                total["subgroups"] += len(groups)
                nulls += sum(r["precision"] is None for r in groups)
                for metric in result["items"]:
                    self.assertEqual(metric["n"], p["scored"])
                    gap = next(g for g in gaps if g["scenario"] == scenario and g["model"] == metric["model"])
                    self.assertEqual(gap["fp"], metric["false_positives"])
                    self.assertEqual(gap["ap"], metric["ap"])
        total["acceptance"] = len(self.get("acceptance")["checks"])
        manifest = json.loads((archive.ROOT / archive.VERIFICATION).read_bytes())
        self.assertEqual(dict(total), manifest["row_counts"])
        self.assertEqual(sum(total.values()), 4880)
        self.assertEqual(nulls, 6)

    def test_unreachable_target_remains_a_failure_alongside_other_failures(self):
        result = self.get("acceptance")
        finding = result["p500_feasibility"]
        self.assertEqual((finding["proxy_positives"], finding["required_positives"]), (307, 350))
        self.assertEqual((finding["ceiling"], finding["target"], finding["observed"]), (.614, .7, .384))
        self.assertFalse(finding["feasible"])
        self.assertFalse(finding["passed"])
        checks = result["checks"]
        self.assertTrue(all(c["panel_status"] == "criteria unmet" for c in checks))
        self.assertEqual({c["track"] for c in checks}, {"confirmation_365", "confirmation_1035"})
        self.assertEqual({c["actual"] for c in checks if c["criterion"] == "fixed_fp_limit" and not c["passed"]},
                         {2085, 810})
        self.assertEqual({c["measure"] for c in checks if c["criterion"] == "long_targets" and not c["passed"]},
                         {"ap", "roc", "f1", "p500"})
