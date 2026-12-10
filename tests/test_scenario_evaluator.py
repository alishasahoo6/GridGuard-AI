"""Deterministic unit tests for GridGuard AI streaming scenario evaluation harness.

Verifies the execution of the 10 streaming scenarios, milestone tracking,
detection delay instrumentation, and step-by-step trace generation.
"""

from pathlib import Path
import unittest
import pandas as pd

from src.simulator.anomaly_injector import AnomalyScenario
from src.services.alert_service import AlertCategory, AlertService
from src.simulator.stream_generator import StreamReading
from src.simulator.stream_processor import CausalStreamProcessor
from src.simulator.scenario_evaluator import (
    ScenarioEvaluationResult,
    evaluate_all_ten_scenarios,
    evaluate_scenario,
    generate_scenario_evaluation_report,
    trace_sustained_drop_step_by_step,
)


class TestScenarioEvaluator(unittest.TestCase):
    """Test suite for deterministic scenario evaluation."""

    def test_normal_scenario_evaluation(self) -> None:
        """Verify normal scenario evaluates nominal baseline with zero false alerts."""
        res, asms, alerts = evaluate_scenario(
            scenario=AnomalyScenario.NORMAL,
            total_steps=20,
            start_step=10,
            random_seed=42,
        )
        self.assertIsInstance(res, ScenarioEvaluationResult)
        self.assertTrue(res.is_correct)
        self.assertEqual(res.total_alerts_raised, 0)
        self.assertLess(res.final_anomaly_score, 0.25)
        self.assertIn(res.final_review_priority, ["ROUTINE", "LOW"])
        self.assertEqual(len(asms), 20)

    def test_sustained_drop_trace_structure(self) -> None:
        """Verify step-by-step mathematical trace outputs complete 30-step trajectory."""
        df_trace = trace_sustained_drop_step_by_step(
            severity=0.70,
            start_step=15,
            total_steps=30,
            random_seed=42,
        )
        self.assertIsInstance(df_trace, pd.DataFrame)
        self.assertEqual(len(df_trace), 30)
        expected_cols = [
            "step", "date", "is_anomaly_active", "raw_kwh", "injected_kwh",
            "buffer_len", "valid_days", "mean_kwh", "drop_ratio",
            "anomaly_score", "probable_cause", "priority_score",
            "review_priority", "signals_count", "alert_raised", "alert_suppressed",
        ]
        for col in expected_cols:
            self.assertIn(col, df_trace.columns)

        # Before step 15, is_anomaly_active is False
        self.assertFalse(df_trace.loc[14, "is_anomaly_active"])
        # At and after step 15, is_anomaly_active is True
        self.assertTrue(df_trace.loc[15, "is_anomaly_active"])
        self.assertTrue(df_trace.loc[29, "is_anomaly_active"])

    def test_all_ten_scenarios_execution(self) -> None:
        """Verify evaluate_all_ten_scenarios runs across all 10 scenarios without exceptions."""
        results = evaluate_all_ten_scenarios(random_seed=42)
        self.assertEqual(len(results), 10)
        scenario_names = [r.scenario_name for r in results]
        self.assertIn("NORMAL", scenario_names)
        self.assertIn("SUSTAINED_DROP", scenario_names)
        self.assertIn("PROLONGED_ZERO", scenario_names)
        self.assertIn("COMMUNICATION_BLACKOUT", scenario_names)
        self.assertIn("TEMPORARY_REDUCTION", scenario_names)
        self.assertIn("METER_MALFUNCTION", scenario_names)
        self.assertIn("NOISY_READINGS", scenario_names)
        self.assertIn("DUPLICATE_READINGS", scenario_names)
        self.assertIn("OUT_OF_ORDER_READINGS", scenario_names)
        self.assertIn("REVERSE_FLOW", scenario_names)
        self.assertEqual([r.scenario_name for r in results if not r.is_correct], [])

    def test_blackout_routes_before_consumption_history_is_available(self) -> None:
        res, assessments, alerts = evaluate_scenario(
            scenario=AnomalyScenario.COMMUNICATION_BLACKOUT,
            start_step=0,
            total_steps=10,
        )
        self.assertTrue(res.is_correct)
        self.assertEqual(res.alert_delay_days, 2)
        self.assertEqual(assessments[-1].valid_days_in_window, 0)
        self.assertEqual(assessments[-1].probable_cause, "COMMUNICATION_FAILURE")
        self.assertTrue(all(asm.consumption_value is None for asm in assessments))
        self.assertEqual({alert.category for alert in alerts}, {AlertCategory.COMMUNICATION_DROPOUT})

    def test_intermittent_missing_readings_do_not_trigger_blackout(self) -> None:
        processor = CausalStreamProcessor()
        service = AlertService()
        for step, value in enumerate([12.0, None, None, 14.0, None, 13.0, None], start=1):
            assessment = processor.ingest_reading(StreamReading("C1", f"2026-01-{step:02d}", value))
            self.assertNotEqual(assessment.probable_cause, "COMMUNICATION_FAILURE")
            self.assertIsNone(service.evaluate_assessment(assessment))
        self.assertEqual(assessment.valid_days_in_window, 3)

    def test_genuine_zero_readings_keep_consumption_alerts(self) -> None:
        res, assessments, alerts = evaluate_scenario(
            scenario=AnomalyScenario.PROLONGED_ZERO,
            severity=1.0,
        )
        self.assertTrue(res.is_correct)
        self.assertEqual(assessments[-1].consumption_value, 0.0)
        self.assertEqual(assessments[-1].valid_days_in_window, 30)
        self.assertEqual(res.first_alert_category, AlertCategory.ABNORMAL_CONSUMPTION.value)
        self.assertNotIn(AlertCategory.COMMUNICATION_DROPOUT, {alert.category for alert in alerts})

    def test_blackout_clears_on_first_restored_reading(self) -> None:
        _, assessments, alerts = evaluate_scenario(
            scenario=AnomalyScenario.COMMUNICATION_BLACKOUT,
            duration_steps=5,
        )
        self.assertEqual(assessments[19].probable_cause, "COMMUNICATION_FAILURE")
        self.assertIsNotNone(assessments[20].consumption_value)
        self.assertNotEqual(assessments[20].probable_cause, "COMMUNICATION_FAILURE")
        self.assertTrue(alerts)
        self.assertTrue(all(alert.timestamp < assessments[20].timestamp for alert in alerts))

    def test_meter_malfunction_flags_hardware_category(self) -> None:
        """Verify meter malfunction scenario flags METER_MALFUNCTION alert category."""
        res, _, alerts = evaluate_scenario(
            scenario=AnomalyScenario.METER_MALFUNCTION,
            total_steps=20,
            start_step=10,
            random_seed=42,
        )
        self.assertTrue(res.is_correct)
        self.assertGreater(res.total_alerts_raised, 0)
        categories = [a.category.value for a in alerts]
        self.assertIn("METER_MALFUNCTION", categories)

    def test_duplicate_readings_buffer_integrity(self) -> None:
        """Verify duplicate readings scenario deduplicates cleanly without buffer overflow."""
        res, asms, _ = evaluate_scenario(
            scenario=AnomalyScenario.DUPLICATE_READINGS,
            total_steps=25,
            start_step=10,
            window_size=30,
            random_seed=42,
        )
        self.assertTrue(res.is_correct)
        self.assertEqual(asms[-1].window_size, 25)

    def test_report_generation(self) -> None:
        """Verify markdown report generation produces expected sections."""
        results = evaluate_all_ten_scenarios(random_seed=42)
        trace_df = trace_sustained_drop_step_by_step(random_seed=42)
        report = generate_scenario_evaluation_report(results, trace_df)
        self.assertIn("# GridGuard AI — Phase 8.2: Deterministic Streaming Scenario Evaluation Report", report)
        self.assertIn("Summary of All 10 Deterministic Streaming Scenarios", report)
        self.assertIn("Sustained Drop Score and Priority", report)
        self.assertIn("Operational Alert Routing Audit", report)
        self.assertIn("Communication Blackout (PASS)", report)
        blackout = next(r for r in results if r.scenario_name == "COMMUNICATION_BLACKOUT")
        blackout.is_correct = False
        blackout.first_alert_category = None
        blackout.notes = "Target alert categories during the blackout: none."
        failed_report = generate_scenario_evaluation_report(results, trace_df)
        self.assertIn("Communication Blackout (FAIL)", failed_report)
        self.assertIn("First operational alert category **none**", failed_report)


if __name__ == "__main__":
    unittest.main()

