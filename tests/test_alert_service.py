"""Deterministic unit tests for GridGuard AI operational alerting and cooldown service.

Verifies alert rule triggering, strict segregation of telecom dropouts from theft,
cooldown deduplication, suppression handling, and alert history auditing.
"""

import unittest

from src.services.alert_service import (
    AlertCategory,
    AlertRecord,
    AlertSeverity,
    AlertService,
)
from src.simulator.stream_processor import StreamingAssessment


class TestAlertService(unittest.TestCase):
    """Test suite for operational alert dispatching."""

    def setUp(self) -> None:
        self.service = AlertService(cooldown_days=7)

    def test_critical_theft_alert(self) -> None:
        """Verify acute consumption drop with high score triggers CRITICAL theft alert."""
        assessment = StreamingAssessment(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-20",
            consumption_value=2.5,
            window_size=30,
            valid_days_in_window=30,
            anomaly_score=0.88,
            review_priority="CRITICAL",
            priority_score=0.85,
            probable_cause="POSSIBLE_THEFT_OR_TAMPERING",
            cause_confidence="NOT_AVAILABLE",
            contributing_signals=["Severe consumption drop (>80% reduction)"],
            data_quality_warnings=[],
            latency_ms=1.2,
        )

        alert = self.service.evaluate_assessment(assessment)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, AlertSeverity.CRITICAL)
        self.assertEqual(alert.category, AlertCategory.SUSPECTED_THEFT)
        self.assertFalse(alert.is_suppressed)
        self.assertIn("revenue-protection", alert.recommended_action.lower())

    def test_communication_blackout_routes_to_telecom_never_theft(self) -> None:
        """Verify communication blackout raises COMMUNICATION alert, NEVER theft alert."""
        assessment = StreamingAssessment(
            consumer_id="SIM_CONS_002",
            timestamp="2026-01-20",
            consumption_value=None,
            window_size=30,
            valid_days_in_window=10,
            anomaly_score=0.75,
            review_priority="LOW",
            priority_score=0.30,
            probable_cause="COMMUNICATION_FAILURE",
            cause_confidence="NOT_AVAILABLE",
            contributing_signals=[],
            data_quality_warnings=["Prolonged telemetry blackout (20 consecutive missing days)"],
            latency_ms=0.9,
        )

        alert = self.service.evaluate_assessment(assessment)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, AlertSeverity.COMMUNICATION)
        self.assertEqual(alert.category, AlertCategory.COMMUNICATION_DROPOUT)
        self.assertNotEqual(alert.category, AlertCategory.SUSPECTED_THEFT)
        self.assertIn("noc", alert.recommended_action.lower())

    def test_meter_malfunction_data_quality_alert(self) -> None:
        """Verify negative readings trigger DATA_QUALITY / METER_MALFUNCTION alert."""
        assessment = StreamingAssessment(
            consumer_id="SIM_CONS_003",
            timestamp="2026-01-20",
            consumption_value=-15.0,
            window_size=30,
            valid_days_in_window=28,
            anomaly_score=0.60,
            review_priority="MEDIUM",
            priority_score=0.55,
            probable_cause="METER_MALFUNCTION",
            cause_confidence="NOT_AVAILABLE",
            contributing_signals=["Negative readings detected (3 days)"],
            data_quality_warnings=["Physical anomaly: negative consumption readings"],
            latency_ms=1.0,
        )

        alert = self.service.evaluate_assessment(assessment)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, AlertSeverity.DATA_QUALITY)
        self.assertEqual(alert.category, AlertCategory.METER_MALFUNCTION)
        self.assertIn("calibration", alert.recommended_action.lower())

    def test_cooldown_suppression_and_expiration(self) -> None:
        """Verify alerts within 7-day cooldown are suppressed, and fire unsuppressed after cooldown."""
        asm_day1 = StreamingAssessment(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-10",
            consumption_value=2.0,
            window_size=30,
            valid_days_in_window=30,
            anomaly_score=0.85,
            review_priority="CRITICAL",
            priority_score=0.82,
            probable_cause="POSSIBLE_THEFT_OR_TAMPERING",
            cause_confidence="NOT_AVAILABLE",
        )
        alert1 = self.service.evaluate_assessment(asm_day1)
        self.assertFalse(alert1.is_suppressed)

        # Day 12 (2 days later): within 7-day cooldown -> suppressed
        asm_day3 = StreamingAssessment(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-12",
            consumption_value=2.1,
            window_size=30,
            valid_days_in_window=30,
            anomaly_score=0.85,
            review_priority="CRITICAL",
            priority_score=0.82,
            probable_cause="POSSIBLE_THEFT_OR_TAMPERING",
            cause_confidence="NOT_AVAILABLE",
        )
        alert2 = self.service.evaluate_assessment(asm_day3)
        self.assertTrue(alert2.is_suppressed)

        # Day 18 (8 days later): cooldown expired -> unsuppressed
        asm_day9 = StreamingAssessment(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-18",
            consumption_value=1.9,
            window_size=30,
            valid_days_in_window=30,
            anomaly_score=0.87,
            review_priority="CRITICAL",
            priority_score=0.84,
            probable_cause="POSSIBLE_THEFT_OR_TAMPERING",
            cause_confidence="NOT_AVAILABLE",
        )
        alert3 = self.service.evaluate_assessment(asm_day9)
        self.assertFalse(alert3.is_suppressed)

    def test_reset_clears_alerts_and_cooldown(self) -> None:
        """Verify service reset restores empty alert state."""
        asm = StreamingAssessment(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-10",
            consumption_value=2.0,
            window_size=30,
            valid_days_in_window=30,
            anomaly_score=0.85,
            review_priority="CRITICAL",
            priority_score=0.82,
            probable_cause="POSSIBLE_THEFT_OR_TAMPERING",
            cause_confidence="NOT_AVAILABLE",
        )
        self.service.evaluate_assessment(asm)
        self.assertEqual(len(self.service.alert_history), 1)

        self.service.reset()
        self.assertEqual(len(self.service.alert_history), 0)
        self.assertEqual(len(self.service.last_alert_dates), 0)


if __name__ == "__main__":
    unittest.main()

