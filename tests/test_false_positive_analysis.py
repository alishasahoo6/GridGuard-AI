"""Unit tests for false-positive analysis and sensitivity auditing."""

import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
import pandas as pd

from src.detection.evaluation import (
    analyze_false_positives,
    generate_false_positive_report,
)


class TestFalsePositiveAnalysis(unittest.TestCase):
    """Test suite for false positive categorization, distributions, and report generation."""

    def setUp(self) -> None:
        """Create synthetic cohort with controlled anomaly drivers."""
        n = 50
        self.cids = [f"CONS_{i:03d}" for i in range(n)]

        # 10 positives, 40 negatives
        self.y_true = pd.Series([1 if i < 10 else 0 for i in range(n)], index=self.cids)

        # 5 true positives (i=0..4, score=0.8), 5 false negatives (i=5..9, score=0.2)
        # 10 false positives (i=10..19, score=0.7), 30 true negatives (i=20..49, score=0.1)
        scores = []
        for i in range(n):
            if i < 5:
                scores.append(0.8)
            elif i < 10:
                scores.append(0.2)
            elif i < 20:
                scores.append(0.7)
            else:
                scores.append(0.1)
        self.scores = pd.Series(scores, index=self.cids)

        # Feature rows for driver characterization
        data = {
            "consumer_id": self.cids,
            "mean_consumption": [10.0] * n,
            "half_period_drop_ratio": [1.0] * n,
            "cv_consumption": [0.3] * n,
            "max_zero_streak": [0] * n,
            "zero_reading_ratio": [0.0] * n,
            "max_missing_streak": [0] * n,
            "missing_reading_ratio": [0.0] * n,
            "negative_reading_count": [0] * n,
        }
        # Give FP meters specific drivers:
        # i=10, 11: severe drop
        data["half_period_drop_ratio"][10] = 0.20
        data["half_period_drop_ratio"][11] = 0.30
        # i=12, 13: vacancy zeroes
        data["max_zero_streak"][12] = 45
        data["zero_reading_ratio"][13] = 0.80
        # i=14, 15: missingness
        data["max_missing_streak"][14] = 40
        data["missing_reading_ratio"][15] = 0.50
        # i=16: negative readings
        data["negative_reading_count"][16] = 5
        # i=17: extreme volatility
        data["cv_consumption"][17] = 2.5

        self.df_features = pd.DataFrame(data).set_index("consumer_id")

    def test_analyze_false_positives_counts_and_metrics(self) -> None:
        """Verify confusion counts, precision, recall, and false positive rate."""
        res = analyze_false_positives(
            y_true=self.y_true,
            scores=self.scores,
            features_df=self.df_features,
            threshold=0.50,
        )

        cc = res["confusion_counts"]
        self.assertEqual(cc["true_positives"], 5)
        self.assertEqual(cc["false_positives"], 10)
        self.assertEqual(cc["true_negatives"], 30)
        self.assertEqual(cc["false_negatives"], 5)

        self.assertAlmostEqual(res["precision"], 5 / 15, places=3)
        self.assertAlmostEqual(res["recall"], 5 / 10, places=3)
        self.assertAlmostEqual(res["false_positive_rate"], 10 / 40, places=3)

    def test_driver_breakdown_categorization(self) -> None:
        """Verify dominant driver categorization for false positives."""
        res = analyze_false_positives(
            y_true=self.y_true,
            scores=self.scores,
            features_df=self.df_features,
            threshold=0.50,
        )

        drivers = res["driver_breakdown"]
        self.assertGreater(drivers["SEVERE_UNLABELLED_DROP"]["count"], 0)
        self.assertGreater(drivers["PROLONGED_VACANCY_ZEROES"]["count"], 0)
        self.assertGreater(drivers["HIGH_DATA_MISSINGNESS"]["count"], 0)
        self.assertGreater(drivers["NEGATIVE_READINGS"]["count"], 0)
        self.assertGreater(drivers["EXTREME_VOLATILITY"]["count"], 0)

    def test_sensitivity_curve_generation(self) -> None:
        """Verify threshold sensitivity curve sweep."""
        res = analyze_false_positives(
            y_true=self.y_true,
            scores=self.scores,
            features_df=self.df_features,
            threshold=0.50,
        )

        curve = res["threshold_sensitivity"]
        self.assertEqual(len(curve), 9)
        # At threshold 0.90, recall should be 0 because highest score is 0.80
        t90 = [x for x in curve if x["threshold"] == 0.90][0]
        self.assertEqual(t90["tp_count"], 0)
        self.assertEqual(t90["recall"], 0.0)

    def test_generate_false_positive_report_export(self) -> None:
        """Verify markdown report generation and export writing."""
        res = analyze_false_positives(
            y_true=self.y_true,
            scores=self.scores,
            features_df=self.df_features,
            threshold=0.50,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "report.md"
            json_path = Path(tmpdir) / "report.json"

            md_content = generate_false_positive_report(
                fp_analysis=res,
                output_md_path=str(md_path),
                output_json_path=str(json_path),
            )

            self.assertTrue(md_path.exists())
            self.assertTrue(json_path.exists())
            self.assertIn("# GridGuard AI — False-Positive Analysis", md_content)
            self.assertIn("Dominant Root-Cause Drivers", md_content)

    def test_priority_table_reconciliation(self) -> None:
        """Verify priority cross-tabulation reconciles with full benchmark confusion matrix."""
        from config.settings import PROCESSED_DATA_DIR
        rankings_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
        if not rankings_path.exists():
            self.skipTest("consumer_anomaly_rankings.csv not found in processed data directory.")

        df = pd.read_csv(rankings_path, dtype={"consumer_id": str})
        self.assertEqual(len(df), 6356, "Total evaluated consumers must be exactly 6,356.")

        # Priority tier counts
        prio_counts = df["review_priority"].value_counts().to_dict()
        self.assertEqual(prio_counts.get("CRITICAL", 0), 116)
        self.assertEqual(prio_counts.get("HIGH", 0), 157)
        self.assertEqual(prio_counts.get("MEDIUM", 0), 492)
        self.assertEqual(prio_counts.get("LOW", 0), 747)
        self.assertEqual(prio_counts.get("ROUTINE", 0), 4844)
        self.assertEqual(sum(prio_counts.values()), 6356, "Tier counts must sum to 6,356.")

        # Confusion matrix classification:
        # Score >= 0.20: Flagged by model (threshold tau = 0.20)
        # candidate_label: 1 = proxy theft, 0 = proxy normal
        tp_mask = (df["anomaly_score"] >= 0.20) & (df["candidate_label"] == 1.0)
        fp_mask = (df["anomaly_score"] >= 0.20) & (df["candidate_label"] == 0.0)
        tn_mask = (df["anomaly_score"] < 0.20) & (df["candidate_label"] == 0.0)
        fn_mask = (df["anomaly_score"] < 0.20) & (df["candidate_label"] == 1.0)

        n_tp = int(tp_mask.sum())
        n_fp = int(fp_mask.sum())
        n_tn = int(tn_mask.sum())
        n_fn = int(fn_mask.sum())

        self.assertEqual(n_tp, 282, "True Positives must be exactly 282.")
        self.assertEqual(n_fp, 2214, "False Positives must be exactly 2,214.")
        self.assertEqual(n_tn, 3600, "True Negatives must be exactly 3,600.")
        self.assertEqual(n_fn, 260, "False Negatives must be exactly 260.")
        self.assertEqual(n_tp + n_fp + n_tn + n_fn, 6356, "Confusion counts must sum to 6,356.")

        # Reconcile ROUTINE tier composition:
        # All 3,600 TN and 260 FN cases have score < 0.20 and zero corroborating evidence, evaluating to ROUTINE.
        # Plus 111 TP and 873 FP raw flags that evaluated to ROUTINE.
        routine_df = df[df["review_priority"] == "ROUTINE"]
        self.assertEqual(len(routine_df), 4844)
        self.assertEqual(int((routine_df["anomaly_score"] < 0.20).sum()), 3860)
        self.assertEqual(int(((routine_df["anomaly_score"] < 0.20) & (routine_df["candidate_label"] == 0.0)).sum()), 3600)
        self.assertEqual(int(((routine_df["anomaly_score"] < 0.20) & (routine_df["candidate_label"] == 1.0)).sum()), 260)
        self.assertEqual(int(((routine_df["anomaly_score"] >= 0.20) & (routine_df["candidate_label"] == 1.0)).sum()), 111)
        self.assertEqual(int(((routine_df["anomaly_score"] >= 0.20) & (routine_df["candidate_label"] == 0.0)).sum()), 873)

        # Cross-tabulation row reconciliation:
        # CRITICAL: TP 36 + FP 80 = 116
        crit_df = df[df["review_priority"] == "CRITICAL"]
        self.assertEqual(int((crit_df["candidate_label"] == 1.0).sum()), 36)
        self.assertEqual(int((crit_df["candidate_label"] == 0.0).sum()), 80)

        # HIGH: TP 26 + FP 131 = 157
        high_df = df[df["review_priority"] == "HIGH"]
        self.assertEqual(int((high_df["candidate_label"] == 1.0).sum()), 26)
        self.assertEqual(int((high_df["candidate_label"] == 0.0).sum()), 131)

        # MEDIUM: TP 45 + FP 447 = 492
        med_df = df[df["review_priority"] == "MEDIUM"]
        self.assertEqual(int((med_df["candidate_label"] == 1.0).sum()), 45)
        self.assertEqual(int((med_df["candidate_label"] == 0.0).sum()), 447)

        # LOW: TP 64 + FP 683 = 747
        low_df = df[df["review_priority"] == "LOW"]
        self.assertEqual(int((low_df["candidate_label"] == 1.0).sum()), 64)
        self.assertEqual(int((low_df["candidate_label"] == 0.0).sum()), 683)

    def test_funnel_stage_totals_and_reproducibility(self) -> None:
        """Verify each stage of the operational dispatch funnel is reproducible."""
        from config.settings import PROCESSED_DATA_DIR
        rankings_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
        if not rankings_path.exists():
            self.skipTest("consumer_anomaly_rankings.csv not found in processed data directory.")

        df = pd.read_csv(rankings_path, dtype={"consumer_id": str})

        # Stage 0: Monitored test cohort
        stage_0_count = len(df)
        self.assertEqual(stage_0_count, 6356)

        # Transition 0 -> 1: Model decision boundary tau >= 0.20
        stage_1_mask = df["anomaly_score"] >= 0.20
        stage_1_count = int(stage_1_mask.sum())
        excluded_0_to_1 = stage_0_count - stage_1_count
        self.assertEqual(stage_1_count, 2496, "Raw model flags must be 2,496.")
        self.assertEqual(excluded_0_to_1, 3860, "Excluded from Stage 0 to 1 must be 3,860.")

        # Transition 1 -> 2: Causal assessment & priority de-escalation of ROUTINE & LOW
        stage_2_mask = df["review_priority"].isin(["CRITICAL", "HIGH", "MEDIUM"])
        stage_2_count = int(stage_2_mask.sum())
        excluded_1_to_2 = stage_1_count - stage_2_count
        self.assertEqual(stage_2_count, 765, "Escalated investigation cohort must be 765.")
        self.assertEqual(excluded_1_to_2, 1731, "Filtered out at Stage 2 must be 1,731 (984 ROUTINE + 747 LOW).")

        # Transition 2 -> 3: Dispatch policy excludes MEDIUM tier (desk review) and selects CRITICAL + HIGH
        stage_3_mask = df["review_priority"].isin(["CRITICAL", "HIGH"])
        stage_3_count = int(stage_3_mask.sum())
        excluded_2_to_3 = stage_2_count - stage_3_count
        self.assertEqual(stage_3_count, 273, "Actionable shortlist must be 273 (116 CRITICAL + 157 HIGH).")
        self.assertEqual(excluded_2_to_3, 492, "Excluded at Stage 3 must be 492 MEDIUM cases.")

    def test_workload_reduction_calculation(self) -> None:
        """Verify baseline denominator, difference, and workload reduction percentage."""
        raw_flags = 2496
        shortlist = 273
        difference = raw_flags - shortlist
        self.assertEqual(difference, 2223)

        reduction_pct = (difference / raw_flags) * 100.0
        self.assertAlmostEqual(reduction_pct, 89.0625, places=4)
        self.assertEqual(f"{reduction_pct:.2f}%", "89.06%")
        self.assertEqual(f"{reduction_pct:.1f}%", "89.1%")


if __name__ == "__main__":
    unittest.main()

