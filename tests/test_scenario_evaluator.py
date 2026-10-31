"""Deterministic unit tests for GridGuard AI streaming scenario evaluation harness.

Verifies the execution of the 10 streaming scenarios, milestone tracking,
detection delay instrumentation, and step-by-step trace generation.
"""

from pathlib import Path
import unittest
import pandas as pd

from src.simulator.anomaly_injector import AnomalyScenario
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
        self.assertIn("Root-Cause Explanation: Why Score is ~0.3754 and Priority is LOW", report)
        self.assertIn("Operational Alert Routing Audit", report)


if __name__ == "__main__":
    unittest.main()

