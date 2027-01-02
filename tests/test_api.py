"""Contract tests for the GridGuard AI FastAPI backend layer."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import consumers, governance, models


class TestGridGuardAPI(unittest.TestCase):
    """Verify FastAPI endpoints, validation, and disclosure contracts."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/api/v1/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["app_name"], "GridGuard AI")

    def test_consumer_rankings_contract(self) -> None:
        resp = self.client.get("/api/v1/consumers/rankings?limit=5&offset=0")
        self.assertIn(resp.status_code, (200, 404))
        if resp.status_code == 200:
            body = resp.json()
            self.assertIn("disclosure", body)
            self.assertIn("NOT confirmed theft", body["disclosure"])
            self.assertIn("items", body)

    def test_accounting_topology_and_reconcile(self) -> None:
        topo_resp = self.client.get("/api/v1/accounting/topology?num_meters=5&seed=42")
        self.assertEqual(topo_resp.status_code, 200)
        self.assertIn("topology", topo_resp.json())

        rec_resp = self.client.post(
            "/api/v1/accounting/reconcile",
            json={
                "transformer_id": "DT_NORTH_01",
                "feeder_id": "FEEDER_TEST_01",
                "num_meters": 5,
                "input_energy_kwh": 1000.0,
                "technical_loss_method": "EMPIRICAL_LOSS_FACTOR",
                "technical_loss_rate": 0.05,
            },
        )
        self.assertEqual(rec_resp.status_code, 200)
        body = rec_resp.json()
        self.assertIn("simulation_notice", body)
        result = body["reconciliation"]
        self.assertEqual(result["technical_loss_kwh"], 50.0)
        self.assertEqual(result["transformer_id"], "DT_NORTH_01")
        tx0 = topo_resp.json()["topology"]["transformers"][0]
        self.assertAlmostEqual(
            result["downstream_metered_kwh"],
            sum(m["total_kwh"] for m in tx0["meters"]),
            places=1,
        )

    def test_consumer_investigation_uses_features_and_exports_pdf(self) -> None:
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "consumer_anomaly_rankings.csv").write_text(
                "consumer_id,source_dataset,anomaly_score,candidate_label\n001,data.csv,0.9,0\n",
                encoding="utf-8",
            )
            (directory / "features_dataset_a.csv").write_text(
                "consumer_id,mean_consumption,valid_days_count\n001,12.5,90\n",
                encoding="utf-8",
            )
            with (
                patch("src.api.routers.consumers.PROCESSED_DATA_DIR", directory),
                patch("src.api.routers.consumers.REPORTS_DIR", directory),
            ):
                response = self.client.post(
                    "/api/v1/consumers/001/investigation", json={"include_pdf_export": True}
                )
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["report"]["actual_vs_baseline_summary"]["mean_consumption"], 12.5)
            self.assertEqual(body["report"]["candidate_label"], 0.0)
            self.assertTrue(Path(body["pdf_path"]).read_bytes().startswith(b"%PDF-"))

    def test_accounting_reconcile_validation_error(self) -> None:
        resp = self.client.post(
            "/api/v1/accounting/reconcile",
            json={"input_energy_kwh": -10.0},
        )
        self.assertEqual(resp.status_code, 422)

    def test_streaming_simulate_contract(self) -> None:
        resp = self.client.post(
            "/api/v1/streaming/simulate",
            json={"num_meters": 3, "num_steps": 5, "scenario": "NONE"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["readings_processed"], 15)
        self.assertIn("simulation_notice", body)

        response = self.client.post(
            "/api/v1/streaming/simulate",
            json={"num_meters": 2, "num_steps": 2, "scenario": "DUPLICATE_READINGS",
                  "target_meter_id": "SIM_CONS_001"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["readings_processed"], 5)

    def test_governance_data_health_and_reports(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(governance, "PROCESSED_DATA_DIR", directory))
        self.enterContext(patch.object(governance, "REPORTS_DIR", directory / "reports"))
        (directory / "model_evaluation_results.json").write_text(
            '{"isolation_forest": {}}', encoding="utf-8"
        )
        health_resp = self.client.get("/api/v1/governance/data-health")
        self.assertEqual(health_resp.status_code, 200)
        self.assertIn("quarantined_records", health_resp.json())

        reports_resp = self.client.get("/api/v1/governance/reports")
        self.assertEqual(reports_resp.status_code, 200)
        reports = reports_resp.json()["reports"]
        self.assertGreater(len(reports), 0)

        preview_resp = self.client.get("/api/v1/governance/reports/model_evaluation_results.json/preview")
        self.assertEqual(preview_resp.status_code, 200)
        self.assertIn("isolation_forest", preview_resp.text)

    def test_model_benchmark_curves_and_fp_audit(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(models, "PROCESSED_DATA_DIR", directory))
        models._compute_real_curves.cache_clear()
        self.addCleanup(models._compute_real_curves.cache_clear)
        self.assertEqual(self.client.get("/api/v1/models/benchmark").status_code, 404)
        (directory / "model_evaluation_results.json").write_text(
            '{"isolation_forest": {}}', encoding="utf-8"
        )
        (directory / "false_positive_analysis.json").write_text(
            '{"threshold_sensitivity": []}', encoding="utf-8"
        )
        (directory / "consumer_anomaly_rankings.csv").write_text(
            "candidate_label,anomaly_score\n" + "".join(f"{i % 2},{i / 20}\n" for i in range(20)),
            encoding="utf-8",
        )
        bench_resp = self.client.get("/api/v1/models/benchmark")
        self.assertEqual(bench_resp.status_code, 200)
        bench_body = bench_resp.json()
        self.assertTrue(bench_body["curves"]["available"])
        self.assertEqual(bench_body["curves"]["sample_count"], 20)
        self.assertGreater(len(bench_body["curves"]["roc_points"]), 10)

        fp_resp = self.client.get("/api/v1/models/false-positives")
        self.assertEqual(fp_resp.status_code, 200)
        self.assertIn("threshold_sensitivity", fp_resp.json()["false_positive_analysis"])

    def test_report_path_traversal_blocked(self) -> None:
        resp = self.client.get("/api/v1/governance/reports/..%2Fapp.py")
        self.assertIn(resp.status_code, (400, 404))

    def test_consumer_timeseries_raw_fallback_and_cors(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(consumers, "RAW_DATA_DIR", directory))
        self.enterContext(patch.object(consumers, "PROCESSED_DATA_DIR", directory))
        settings = self.enterContext(patch.object(consumers, "get_settings"))
        settings.return_value.sqlite_db_path = directory / "absent.db"
        consumers._lookup_raw_consumer_timeseries.cache_clear()
        self.addCleanup(consumers._lookup_raw_consumer_timeseries.cache_clear)
        dates = ",".join(f"2015/1/{day}" for day in range(1, 32))
        values = ",".join(["5"] * 29 + ["0", ""])
        (directory / "data.csv").write_text(
            f"CONS_NO,FLAG,{dates}\nDEMO,0,{values}\n", encoding="utf-8"
        )
        resp = self.client.get(
            "/api/v1/consumers/DEMO/timeseries?max_points=30",
            headers={"Origin": "http://localhost:3000"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("access-control-allow-origin"), "http://localhost:3000")
        body = resp.json()
        self.assertEqual(body["total_points"], 31)
        self.assertEqual(len(body["points"]), 30)
        self.assertEqual(body["points"][0]["timestamp"], "2015-01-02")
        self.assertEqual(body["points"][-2]["consumption_value"], 0)
        self.assertIsNone(body["points"][-1]["consumption_value"])


if __name__ == "__main__":
    unittest.main()
