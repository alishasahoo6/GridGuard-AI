"""Unit tests for operational inspection prioritization engine."""

import unittest
import pandas as pd

from src.classification.cause_assessment import (
    CauseAssessmentResult,
    CauseCategory,
    assess_probable_cause,
)
from src.classification.inspection_priority import (
    InspectionPriority,
    InspectionPriorityAssignment,
    assign_inspection_priority,
)


class TestInspectionPriority(unittest.TestCase):
    """Test suite for Inspection Priority assignment, score synthesis, and safety guardrails."""

    def setUp(self) -> None:
        """Create standard base features."""
        self.base_features = pd.Series({
            "valid_days_count": 120,
            "total_days": 120,
            "mean_consumption": 12.0,
            "std_consumption": 3.0,
            "cv_consumption": 0.25,
            "half_period_drop_ratio": 1.0,
            "max_zero_streak": 0,
            "max_missing_streak": 0,
            "missing_reading_ratio": 0.0,
            "zero_reading_ratio": 0.0,
            "negative_reading_count": 0,
            "monthly_cv": 0.15,
        })

    def test_critical_priority_escalation(self) -> None:
        """High anomaly score + multiple corroborating signals + large load -> CRITICAL."""
        crit_features = self.base_features.copy()
        crit_features["half_period_drop_ratio"] = 0.20  # 80% drop
        crit_features["mean_consumption"] = 35.0  # Large baseline load
        crit_features["max_zero_streak"] = 25

        cause = assess_probable_cause("METER_CRIT", crit_features, anomaly_score=0.88)
        prio = assign_inspection_priority("METER_CRIT", 0.88, crit_features, cause)

        self.assertEqual(prio.priority, InspectionPriority.CRITICAL)
        self.assertGreaterEqual(prio.priority_score, 0.75)
        self.assertGreaterEqual(prio.corroborating_evidence_count, 2)
        self.assertEqual(prio.baseline_load_tier, "VERY_HIGH")

    def test_routine_priority_for_normal_behaviour(self) -> None:
        """Normal consumption profile routed to ROUTINE."""
        cause = assess_probable_cause("METER_NORM", self.base_features, anomaly_score=0.15)
        prio = assign_inspection_priority("METER_NORM", 0.15, self.base_features, cause)

        self.assertEqual(prio.priority, InspectionPriority.ROUTINE)
        self.assertIn("Nominal consumption", prio.priority_rationale)

    def test_insufficient_history_safety_downgrade(self) -> None:
        """Insufficient history (< 30 days) MUST NOT be CRITICAL or HIGH."""
        short_features = self.base_features.copy()
        short_features["valid_days_count"] = 14
        short_features["half_period_drop_ratio"] = 0.10

        # Even with high raw anomaly score, it must be capped at LOW or ROUTINE
        cause = assess_probable_cause("METER_SHORT", short_features, anomaly_score=0.90)
        prio = assign_inspection_priority("METER_SHORT", 0.90, short_features, cause)

        self.assertIn(prio.priority, [InspectionPriority.LOW, InspectionPriority.ROUTINE])
        self.assertIn("insufficient telemetry history", prio.priority_rationale.lower())
        self.assertTrue(len(prio.data_quality_concerns) > 0)

    def test_telecom_communication_failure_routing(self) -> None:
        """Suspected comm failure routes to AMI telecom queue rather than revenue audit."""
        comm_features = self.base_features.copy()
        comm_features["missing_reading_ratio"] = 0.65
        comm_features["max_missing_streak"] = 60

        cause = assess_probable_cause("METER_COMM", comm_features, anomaly_score=0.70)
        prio = assign_inspection_priority("METER_COMM", 0.70, comm_features, cause)

        self.assertIn(prio.priority, [InspectionPriority.MEDIUM, InspectionPriority.LOW])
        self.assertIn("telecom maintenance", prio.priority_rationale.lower())

    def test_priority_score_bounds(self) -> None:
        """Priority score must strictly stay within [0.0, 1.0]."""
        prio = assign_inspection_priority("METER_BOUNDS", 0.50, self.base_features)
        self.assertGreaterEqual(prio.priority_score, 0.0)
        self.assertLessEqual(prio.priority_score, 1.0)

    def test_anomaly_vs_priority_score_separation(self) -> None:
        """Verify anomaly_score and priority_score remain distinct, uncoupled metrics."""
        crit_features = self.base_features.copy()
        crit_features["half_period_drop_ratio"] = 0.20  # Corroborating signal 1
        crit_features["mean_consumption"] = 35.0  # VERY_HIGH baseline load (weight 1.0)
        crit_features["max_zero_streak"] = 0  # < 14, not counted

        # Anomaly score is 1.00 (Corroborating signal 2 -> count = 2)
        cause = assess_probable_cause("METER_SEP", crit_features, anomaly_score=1.0)
        prio = assign_inspection_priority("METER_SEP", 1.0, crit_features, cause)

        # Priority score is composite: 0.45*1.0 + 0.35*(2/4) + 0.20*1.0 = 0.825
        self.assertNotEqual(prio.priority_score, 1.0)
        self.assertAlmostEqual(prio.priority_score, 0.825, places=3)
        # Verify banker's rounding to 2 decimals gives 0.82
        self.assertEqual(f"{prio.priority_score:.2f}", "0.82")
        # Rationale must explicitly reference the detector anomaly score
        self.assertIn("1.00", prio.priority_rationale)
        self.assertIn("High anomaly score (1.00)", prio.priority_rationale)

    def test_consecutive_consumer_evaluations_independent(self) -> None:
        """Verify evaluating consecutive consumers does not leak state or retain stale scores."""
        crit_features = self.base_features.copy()
        crit_features["half_period_drop_ratio"] = 0.20
        crit_features["mean_consumption"] = 35.0

        prio_high = assign_inspection_priority("CONSUMER_A", 1.0, crit_features)
        prio_low = assign_inspection_priority("CONSUMER_B", 0.15, self.base_features)

        self.assertEqual(prio_high.consumer_id, "CONSUMER_A")
        self.assertGreater(prio_high.priority_score, 0.70)
        self.assertEqual(prio_low.consumer_id, "CONSUMER_B")
        self.assertLess(prio_low.priority_score, 0.40)
        self.assertNotEqual(prio_high.priority_score, prio_low.priority_score)
        self.assertNotIn("1.00", prio_low.priority_rationale)


if __name__ == "__main__":
    unittest.main()

