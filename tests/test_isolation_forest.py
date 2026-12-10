"""Unit tests for Isolation Forest Detector."""

from pathlib import Path
import tempfile
import unittest
import numpy as np
import pandas as pd

from src.detection.isolation_forest import IsolationForestDetector


class TestIsolationForestDetector(unittest.TestCase):
    """Test suite for Isolation Forest detector and preprocessing pipeline."""

    def setUp(self) -> None:
        np.random.seed(42)
        # Synthetic feature cohort: 100 normal consumers, 10 extreme anomalies
        normal_data = np.random.normal(10.0, 2.0, (100, 5))
        anom_data = np.random.normal(50.0, 10.0, (10, 5))
        all_data = np.vstack([normal_data, anom_data])

        cids = [f"NORM_{i:03d}" for i in range(100)] + [f"ANOM_{i:03d}" for i in range(10)]
        self.df_train = pd.DataFrame(
            all_data,
            columns=["mean_consumption", "std_consumption", "cv_consumption", "max_zero_streak", "iqr_consumption"],
        )
        self.df_train["consumer_id"] = cids

    def test_fit_and_predict_schema_and_ranks(self) -> None:
        detector = IsolationForestDetector(n_estimators=50, random_state=42)
        detector.fit(self.df_train)

        self.assertTrue(detector.is_fitted)

        # Test prediction on unseen test sample
        df_test = pd.DataFrame({
            "consumer_id": ["TEST_NORM", "TEST_ANOM"],
            "mean_consumption": [10.2, 85.0],
            "std_consumption": [2.1, 35.0],
            "cv_consumption": [0.2, 3.5],
            "max_zero_streak": [1, 50],
            "iqr_consumption": [2.5, 40.0],
        })

        scores_df = detector.predict_scores(df_test)
        self.assertEqual(len(scores_df), 2)
        self.assertEqual(scores_df.iloc[0]["consumer_id"], "TEST_ANOM")
        self.assertEqual(scores_df.iloc[0]["anomaly_rank"], 1)
        self.assertGreaterEqual(scores_df.iloc[0]["anomaly_score"], 0.0)
        self.assertLessEqual(scores_df.iloc[0]["anomaly_score"], 1.0)

    def test_reproducibility_with_seed(self) -> None:
        """Verify identical random seed produces identical predictions."""
        m1 = IsolationForestDetector(n_estimators=50, random_state=123).fit(self.df_train)
        m2 = IsolationForestDetector(n_estimators=50, random_state=123).fit(self.df_train)

        s1 = m1.predict_scores(self.df_train.head(10))["anomaly_score"].values
        s2 = m2.predict_scores(self.df_train.head(10))["anomaly_score"].values
        np.testing.assert_array_almost_equal(s1, s2)

    def test_save_and_load_persistence(self) -> None:
        """Verify model serialization and deserialization."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            model_file = Path(tmp_dir) / "test_iforest.joblib"
            m = IsolationForestDetector(n_estimators=20, random_state=42).fit(self.df_train)
            m.save(model_file)

            self.assertTrue(model_file.exists())
            loaded = IsolationForestDetector.load(model_file)
            self.assertTrue(loaded.is_fitted)

            s_orig = m.predict_scores(self.df_train.head(5))["anomaly_score"].values
            s_loaded = loaded.predict_scores(self.df_train.head(5))["anomaly_score"].values
            np.testing.assert_array_almost_equal(s_orig, s_loaded)


if __name__ == "__main__":
    unittest.main()

