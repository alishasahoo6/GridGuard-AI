"""Contract tests for the GridGuard AI FastAPI backend layer."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient

from src.api.app import app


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
        bench_resp = self.client.get("/api/v1/models/benchmark")
        self.assertEqual(bench_resp.status_code, 200)
        bench_body = bench_resp.json()
        self.assertTrue(bench_body["curves"]["available"])
        self.assertGreater(len(bench_body["curves"]["roc_points"]), 10)

        fp_resp = self.client.get("/api/v1/models/false-positives")
        self.assertEqual(fp_resp.status_code, 200)
        self.assertIn("threshold_sensitivity", fp_resp.json()["false_positive_analysis"])

    def test_report_path_traversal_blocked(self) -> None:
        resp = self.client.get("/api/v1/governance/reports/..%2Fapp.py")
        self.assertIn(resp.status_code, (400, 404))

    def test_consumer_timeseries_raw_fallback_and_cors(self) -> None:
        resp = self.client.get(
            "/api/v1/consumers/080CA54802681A67D6A76E838D0B56E7/timeseries?max_points=30",
            headers={"Origin": "http://localhost:3000"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("access-control-allow-origin"), "http://localhost:3000")
        body = resp.json()
        self.assertGreater(body["total_points"], 0)
        self.assertEqual(len(body["points"]), 30)


if __name__ == "__main__":
    unittest.main()
