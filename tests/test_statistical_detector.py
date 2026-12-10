"""Unit tests for Statistical Anomaly Detector."""

import unittest
import pandas as pd

from src.detection.statistical_detector import StatisticalAnomalyDetector


class TestStatisticalDetector(unittest.TestCase):
    """Test suite for statistical anomaly scoring rules."""

    def setUp(self) -> None:
        self.detector = StatisticalAnomalyDetector()
        self.sample_train = pd.DataFrame({
            "consumer_id": ["C1", "C2", "C3", "C4"],
            "cv_consumption": [0.3, 0.4, 0.5, 0.6],
            "max_zero_streak": [0, 2, 5, 10],
            "max_missing_streak": [1, 2, 3, 4],
            "half_period_drop_ratio": [1.0, 0.95, 1.05, 0.90],
            "negative_reading_count": [0, 0, 0, 0],
            "valid_days_count": [100, 100, 100, 100],
        })
        self.detector.fit(self.sample_train)

    def test_fit_learns_quantiles(self) -> None:
        self.assertTrue(self.detector.is_fitted)
        self.assertGreater(self.detector.train_p95_cv, 0.0)

    def test_predict_scores_schema_and_bounds(self) -> None:
        df_test = pd.DataFrame({
            "consumer_id": ["TEST_NORMAL", "TEST_ANOMALOUS"],
            "cv_consumption": [0.3, 2.5],
            "max_zero_streak": [0, 45],
            "max_missing_streak": [0, 10],
            "half_period_drop_ratio": [1.0, 0.15],
            "negative_reading_count": [0, 5],
            "valid_days_count": [100, 100],
        })

        scores_df = self.detector.predict_scores(df_test)
        self.assertEqual(len(scores_df), 2)
        expected_cols = [
            "consumer_id",
            "source_dataset",
            "anomaly_score",
            "anomaly_rank",
            "detection_window",
            "contributing_features",
            "data_quality_warnings",
            "model_version",
        ]
        self.assertEqual(list(scores_df.columns), expected_cols)

        # Anomalous consumer should have significantly higher score and rank 1
        anom_row = scores_df[scores_df["consumer_id"] == "TEST_ANOMALOUS"].iloc[0]
        norm_row = scores_df[scores_df["consumer_id"] == "TEST_NORMAL"].iloc[0]

        self.assertGreater(anom_row["anomaly_score"], norm_row["anomaly_score"])
        self.assertEqual(anom_row["anomaly_rank"], 1)
        self.assertGreaterEqual(anom_row["anomaly_score"], 0.0)
        self.assertLessEqual(anom_row["anomaly_score"], 1.0)
        self.assertIn("Severe consumption drop", anom_row["contributing_features"])

    def test_insufficient_history_warning(self) -> None:
        df_short = pd.DataFrame({
            "consumer_id": ["SHORT_HISTORY"],
            "cv_consumption": [0.3],
            "max_zero_streak": [0],
            "max_missing_streak": [0],
            "half_period_drop_ratio": [1.0],
            "negative_reading_count": [0],
            "valid_days_count": [15],  # Below min_history_days (30)
        })
        res = self.detector.predict_scores(df_short)
        self.assertIn("INSUFFICIENT_HISTORY", res.iloc[0]["data_quality_warnings"])


if __name__ == "__main__":
    unittest.main()

