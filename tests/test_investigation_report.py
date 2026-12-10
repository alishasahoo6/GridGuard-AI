"""Unit tests for forensic investigation report generator and multi-format exports."""

import json
from pathlib import Path
import tempfile
import unittest
import pandas as pd

from src.explainability.investigation_report import (
    InvestigationReport,
    build_investigation_report,
)


class TestInvestigationReport(unittest.TestCase):
    """Test suite for investigation case dossier generation and export serializers."""

    def setUp(self) -> None:
        """Create sample features series."""
        self.features = pd.Series({
            "valid_days_count": 150,
            "total_days": 150,
            "mean_consumption": 22.5,
            "median_consumption": 20.0,
            "std_consumption": 6.2,
            "cv_consumption": 0.28,
            "half_period_drop_ratio": 0.35,  # 65% drop
            "max_zero_streak": 22,
            "max_missing_streak": 5,
            "missing_reading_ratio": 0.03,
            "zero_reading_ratio": 0.15,
            "negative_reading_count": 0,
            "monthly_cv": 0.25,
        })

    def test_build_investigation_report_structure(self) -> None:
        """Verify report creation and strict attribution separation."""
        report = build_investigation_report(
            consumer_id="CONS_INV_TEST",
            source_dataset="data.csv",
            anomaly_score=0.82,
            feature_row=self.features,
            candidate_label=1.0,
            observation_window="2014-2016",
        )

        self.assertIsInstance(report, InvestigationReport)
        self.assertTrue(report.report_id.startswith("GG-INV-"))
        self.assertEqual(report.consumer_id, "CONS_INV_TEST")
        self.assertEqual(report.anomaly_score, 0.82)
        self.assertEqual(report.anomaly_severity, "CRITICAL")
        self.assertEqual(report.candidate_label, 1.0)
        self.assertEqual(report.candidate_label_agreement, "AGREEMENT_ANOMALOUS_POSITIVE")
        self.assertEqual(report.cause_confidence, "NOT_AVAILABLE")
        self.assertTrue(len(report.observed_facts) > 0)
        self.assertTrue(len(report.competing_hypotheses) > 0)
        self.assertTrue(len(report.contributing_features) > 0)

    def test_json_and_csv_serialization(self) -> None:
        """Verify JSON and CSV export formats and round-trip parsing."""
        report = build_investigation_report(
            consumer_id="CONS_SERIALIZE",
            source_dataset="data.csv",
            anomaly_score=0.60,
            feature_row=self.features,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "report.json"
            csv_path = Path(tmpdir) / "report.csv"

            # JSON export
            json_str = report.to_json(output_path=str(json_path))
            self.assertTrue(json_path.exists())
            parsed_json = json.loads(json_str)
            self.assertEqual(parsed_json["consumer_id"], "CONS_SERIALIZE")

            # CSV export
            csv_str = report.to_csv(output_path=str(csv_path))
            self.assertTrue(csv_path.exists())
            self.assertIn("Field,Value", csv_str)
            self.assertIn("CONS_SERIALIZE", csv_str)

    def test_markdown_generation(self) -> None:
        """Verify Markdown generation contains all key forensic sections."""
        report = build_investigation_report(
            consumer_id="CONS_MD",
            source_dataset="Electricity_Theft_Data.csv",
            anomaly_score=0.74,
            feature_row=self.features,
        )

        md = report.to_markdown()
        self.assertIn("# GridGuard AI — Forensic Investigation Report: Consumer `CONS_MD`", md)
        self.assertIn("## 1. Executive Summary & Operational Priority", md)
        self.assertIn("## 2. Telemetry Baseline vs Observed Deviations", md)
        self.assertIn("## 3. Objective Evidence & Hypothesis Analysis", md)
        self.assertIn("## 5. Candidate Label Agreement & Audit Benchmark", md)

    def test_pdf_generation(self) -> None:
        """Verify ReportLab PDF generation builds valid, non-empty binary artifact."""
        report = build_investigation_report(
            consumer_id="CONS_PDF",
            source_dataset="data.csv",
            anomaly_score=0.77,
            feature_row=self.features,
            candidate_label=0.0,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "investigation_report.pdf"
            generated_path = report.generate_pdf(str(pdf_path))

            self.assertTrue(Path(generated_path).exists())
            pdf_bytes = Path(generated_path).read_bytes()
            self.assertGreater(len(pdf_bytes), 1000)
            self.assertTrue(pdf_bytes.startswith(b"%PDF"), "Generated file must be a valid PDF header.")

    def test_anomaly_vs_priority_score_distinction(self) -> None:
        """Verify InvestigationReport clearly distinguishes anomaly_score from priority_score."""
        features = self.features.copy()
        features["mean_consumption"] = 30.0  # VERY_HIGH baseline load (load_weight = 1.0)
        features["max_zero_streak"] = 5  # < 14, not counted as corroborating

        report = build_investigation_report(
            consumer_id="CONS_DISTINCT_TEST",
            source_dataset="data.csv",
            anomaly_score=1.0,
            feature_row=features,
            candidate_label=1.0,
        )

        # Anomaly score is exactly 1.0
        self.assertEqual(report.anomaly_score, 1.0)
        # Priority score is a distinct composite value: 0.45*1.0 + 0.35*(2/4) + 0.20*1.0 = 0.825
        self.assertNotEqual(report.priority_score, 1.0)
        self.assertAlmostEqual(report.priority_score, 0.825, places=3)
        self.assertEqual(f"{report.priority_score:.2f}", "0.82")
        # Rationale specifically references the anomaly score
        self.assertIn("1.00", report.priority_rationale)

        # Markdown representation distinguishes both
        md = report.to_markdown()
        self.assertIn("- **Inspection Priority:**", md)
        self.assertIn("- **Anomaly Score:** `1.0000`", md)
        self.assertIn("(Composite Score: `0.82`)", md)

    def test_consecutive_reports_isolated(self) -> None:
        """Verify building consecutive reports produces isolated objects with no stale state."""
        report_crit = build_investigation_report(
            consumer_id="METER_CRIT",
            source_dataset="data.csv",
            anomaly_score=1.0,
            feature_row=self.features,
        )

        nominal_features = pd.Series({
            "valid_days_count": 100,
            "mean_consumption": 10.0,
            "std_consumption": 1.0,
            "cv_consumption": 0.1,
            "half_period_drop_ratio": 1.0,
            "max_zero_streak": 0,
            "max_missing_streak": 0,
            "missing_reading_ratio": 0.0,
            "zero_reading_ratio": 0.0,
            "negative_reading_count": 0,
            "monthly_cv": 0.1,
        })

        report_norm = build_investigation_report(
            consumer_id="METER_NORM",
            source_dataset="data.csv",
            anomaly_score=0.1,
            feature_row=nominal_features,
        )

        self.assertEqual(report_crit.consumer_id, "METER_CRIT")
        self.assertEqual(report_crit.inspection_priority, "CRITICAL")
        self.assertEqual(report_crit.anomaly_score, 1.0)

        self.assertEqual(report_norm.consumer_id, "METER_NORM")
        self.assertEqual(report_norm.inspection_priority, "ROUTINE")
        self.assertEqual(report_norm.anomaly_score, 0.1)
        self.assertNotEqual(report_crit.report_id, report_norm.report_id)
        self.assertNotIn("CRITICAL", report_norm.priority_rationale)


if __name__ == "__main__":
    unittest.main()

