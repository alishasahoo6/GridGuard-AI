"""Unit tests for evaluation metrics, split leakage prevention, and forensic explanations."""

import unittest
import numpy as np
import pandas as pd

from src.detection.evaluation import (
    create_consumer_level_split,
    evaluate_anomaly_scores,
    find_optimal_f1_threshold,
)
from src.explainability.feature_explanations import (
    ReviewPriority,
    determine_review_priority,
    generate_consumer_explanation,
)


class TestModelEvaluation(unittest.TestCase):
    """Test suite for label-aware evaluation and audit trail generators."""

    def test_consumer_level_split_zero_leakage(self) -> None:
        """Verify strict zero consumer leakage between train, val, and test splits."""
        num_consumers = 200
        cids = [f"METER_{i:04d}" for i in range(num_consumers)]
        labels = pd.Series([1 if i % 10 == 0 else 0 for i in range(num_consumers)], index=cids)
        features = pd.DataFrame({
            "consumer_id": cids,
            "feature_1": np.random.randn(num_consumers),
            "feature_2": np.random.rand(num_consumers),
        })

        X_train, X_val, X_test, y_train, y_val, y_test = create_consumer_level_split(
            features, labels, train_size=0.70, val_size=0.15, test_size=0.15, random_state=42
        )

        train_set = set(X_train["consumer_id"])
        val_set = set(X_val["consumer_id"])
        test_set = set(X_test["consumer_id"])

        # Strict disjoint sets
        self.assertEqual(len(train_set.intersection(val_set)), 0)
        self.assertEqual(len(train_set.intersection(test_set)), 0)
        self.assertEqual(len(val_set.intersection(test_set)), 0)

        # Total counts match 70/15/15
        self.assertEqual(len(X_train), 140)
        self.assertEqual(len(X_val), 30)
        self.assertEqual(len(X_test), 30)

        # Label stratification preservation
        self.assertAlmostEqual(y_train.mean(), 0.10, delta=0.03)
        self.assertAlmostEqual(y_val.mean(), 0.10, delta=0.03)
        self.assertAlmostEqual(y_test.mean(), 0.10, delta=0.03)

    def test_consumer_level_split_arrow_backed_ids(self) -> None:
        """Regression test: verify splitting succeeds with PyArrow-backed string index and column."""
        try:
            import pyarrow  # noqa: F401
            has_pyarrow = True
        except ImportError:
            has_pyarrow = False

        if not has_pyarrow:
            self.skipTest("pyarrow not installed")

        num_consumers = 200
        raw_cids = [f"METER_ARROW_{i:04d}" for i in range(num_consumers)]
        arrow_cids = pd.Series(raw_cids, dtype="string[pyarrow]")
        labels = pd.Series([1 if i % 10 == 0 else 0 for i in range(num_consumers)], index=arrow_cids)
        features = pd.DataFrame({
            "consumer_id": arrow_cids,
            "feature_1": np.random.randn(num_consumers),
            "feature_2": np.random.rand(num_consumers),
        })

        # Must not raise "TypeError: only integer scalar arrays can be converted to a scalar index"
        X_train, X_val, X_test, y_train, y_val, y_test = create_consumer_level_split(
            features, labels, train_size=0.70, val_size=0.15, test_size=0.15, random_state=42
        )

        train_set = set(X_train["consumer_id"])
        val_set = set(X_val["consumer_id"])
        test_set = set(X_test["consumer_id"])

        # Disjoint partitions / zero leakage
        self.assertEqual(len(train_set.intersection(val_set)), 0)
        self.assertEqual(len(train_set.intersection(test_set)), 0)
        self.assertEqual(len(val_set.intersection(test_set)), 0)

        # Proportions
        self.assertEqual(len(X_train), 140)
        self.assertEqual(len(X_val), 30)
        self.assertEqual(len(X_test), 30)

        # Feature and label alignment
        self.assertTrue(X_train.index.equals(y_train.index))
        self.assertTrue(X_val.index.equals(y_val.index))
        self.assertTrue(X_test.index.equals(y_test.index))

    def test_consumer_level_split_reproducibility(self) -> None:
        """Verify identical random seeds produce identical partition splits."""
        num_consumers = 60
        cids = [f"METER_REP_{i:04d}" for i in range(num_consumers)]
        labels = pd.Series([1 if i % 6 == 0 else 0 for i in range(num_consumers)], index=cids)
        features = pd.DataFrame({
            "consumer_id": cids,
            "load": np.arange(num_consumers, dtype=float),
        })

        X_tr1, X_val1, X_te1, y_tr1, y_val1, y_te1 = create_consumer_level_split(
            features, labels, train_size=0.70, val_size=0.15, test_size=0.15, random_state=99
        )
        X_tr2, X_val2, X_te2, y_tr2, y_val2, y_te2 = create_consumer_level_split(
            features, labels, train_size=0.70, val_size=0.15, test_size=0.15, random_state=99
        )

        self.assertTrue(X_tr1.index.equals(X_tr2.index))
        self.assertTrue(X_val1.index.equals(X_val2.index))
        self.assertTrue(X_te1.index.equals(X_te2.index))
        self.assertTrue(y_tr1.equals(y_tr2))

    def test_consumer_level_split_feature_label_alignment(self) -> None:
        """Verify feature rows and target labels remain strictly matched for every consumer."""
        num_consumers = 50
        cids = [f"METER_ALIGN_{i:04d}" for i in range(num_consumers)]
        # Map label deterministically to consumer index
        labels = pd.Series([float(i % 2) for i in range(num_consumers)], index=cids)
        features = pd.DataFrame({
            "consumer_id": cids,
            "signature_val": [i * 10.0 for i in range(num_consumers)],
        })

        X_train, X_val, X_test, y_train, y_val, y_test = create_consumer_level_split(
            features, labels, train_size=0.60, val_size=0.20, test_size=0.20, random_state=42
        )

        for X_part, y_part in [(X_train, y_train), (X_val, y_val), (X_test, y_test)]:
            self.assertTrue(X_part.index.equals(y_part.index))
            # Verify signature value aligns with index
            for cid in X_part.index:
                idx_num = int(cid.split("_")[-1])
                self.assertEqual(X_part.loc[cid, "signature_val"], idx_num * 10.0)
                self.assertEqual(y_part.loc[cid], float(idx_num % 2))

    def test_consumer_level_split_small_dataset_safe_fallback(self) -> None:
        """Verify safe fallback to unstratified split when class counts cannot support stratification."""
        num_consumers = 10
        cids = [f"METER_SMALL_{i:04d}" for i in range(num_consumers)]
        # Only 1 positive sample: stratification is mathematically impossible
        labels = pd.Series([1 if i == 0 else 0 for i in range(num_consumers)], index=cids)
        features = pd.DataFrame({
            "consumer_id": cids,
            "feature": np.arange(num_consumers),
        })

        # Should safely fall back without raising ValueError
        X_train, X_val, X_test, y_train, y_val, y_test = create_consumer_level_split(
            features, labels, train_size=0.60, val_size=0.20, test_size=0.20, random_state=42
        )

        train_set = set(X_train["consumer_id"])
        val_set = set(X_val["consumer_id"])
        test_set = set(X_test["consumer_id"])

        self.assertEqual(len(train_set.intersection(val_set)), 0)
        self.assertEqual(len(train_set.intersection(test_set)), 0)
        self.assertEqual(len(val_set.intersection(test_set)), 0)
        self.assertEqual(len(X_train) + len(X_val) + len(X_test), num_consumers)

    def test_evaluate_anomaly_scores(self) -> None:
        """Verify metric calculations against binary ground truth."""
        y_true = pd.Series([0, 0, 1, 1])
        scores = pd.Series([0.1, 0.2, 0.8, 0.9])

        metrics = evaluate_anomaly_scores(y_true, scores, threshold=0.50)
        self.assertEqual(metrics["precision"], 1.0)
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["f1_score"], 1.0)
        self.assertEqual(metrics["roc_auc"], 1.0)
        self.assertEqual(metrics["pr_auc"], 1.0)
        self.assertEqual(metrics["confusion_matrix"]["true_positives"], 2)
        self.assertEqual(metrics["confusion_matrix"]["true_negatives"], 2)

    def test_find_optimal_f1_threshold(self) -> None:
        """Verify optimal threshold search picks highest F1 threshold."""
        y_val = pd.Series([0, 0, 0, 1, 1])
        scores = pd.Series([0.1, 0.2, 0.6, 0.7, 0.8])
        best_t, best_f1 = find_optimal_f1_threshold(y_val, scores, candidate_thresholds=[0.3, 0.65, 0.85])
        # At threshold 0.65, precision=1.0, recall=1.0 => F1=1.0
        self.assertEqual(best_t, 0.65)
        self.assertEqual(best_f1, 1.0)

    def test_generate_consumer_explanation(self) -> None:
        """Verify explanation record separates severity, data quality, and leaves cause confidence unavailable."""
        feature_row = pd.Series({
            "half_period_drop_ratio": 0.20,
            "cv_consumption": 1.80,
            "max_zero_streak": 20,
            "negative_reading_count": 2,
            "valid_days_count": 90,
        })

        rec = generate_consumer_explanation(
            consumer_id="METER_ANOM_01",
            feature_row=feature_row,
            anomaly_score=0.88,
            anomaly_rank=1,
            candidate_label=1.0,
            threshold=0.50,
        )

        self.assertEqual(rec.consumer_id, "METER_ANOM_01")
        self.assertEqual(rec.anomaly_score, 0.88)
        self.assertEqual(rec.review_priority, ReviewPriority.CRITICAL.value)
        self.assertIn("CONCORDANT_FLAGGED", rec.candidate_label_agreement)
        self.assertIn("NOT_AVAILABLE", rec.cause_confidence)
        self.assertTrue(len(rec.forensic_findings) >= 3)
        self.assertIn("NEGATIVE_READINGS", rec.data_quality_flags[0])


if __name__ == "__main__":
    unittest.main()

