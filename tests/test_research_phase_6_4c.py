"""Regression checks for CEEW forecasting and anomaly evaluation."""

import unittest

import numpy as np
import pandas as pd

from src.detection.research_phase_6_4c import (
    ANOMALY, FORECAST_FEATURES, FORECASTS, TARGET, audit_split, forecast_metrics, prepare, rank_scores,
)


def fixture():
    dates = pd.date_range("2021-01-01", periods=24)
    return pd.DataFrame({
        "meter": "BR01", "date": dates, TARGET: 2. + np.arange(24) / 10,
        "valid_energy_slots": 480, "conflict_slots": 0, "missing_telemetry_slots": 0,
        "voltage_v_count": 480, "current_a_count": 480, "frequency_hz_count": 480,
        "voltage_v_mean": 230., "current_a_mean": 1., "frequency_hz_mean": 50.,
    })


class CEEWMLBaselineTests(unittest.TestCase):
    def test_forecast_inputs_exclude_target_day_and_future_features(self):
        original = fixture()
        changed = original.copy()
        changed.loc[15:, [TARGET, "voltage_v_mean", "current_a_mean", "frequency_hz_mean"]] = 100.
        a, b = [prepare(frame).iloc[15] for frame in (original, changed)]
        pd.testing.assert_series_equal(a[FORECAST_FEATURES], b[FORECAST_FEATURES])
        self.assertNotEqual(a[f"{TARGET}_deviation"], b[f"{TARGET}_deviation"])

    def test_previous_week_requires_actual_calendar_day(self):
        rows = fixture()
        rows.loc[8, ["valid_energy_slots", TARGET]] = [0, np.nan]
        prepared = prepare(rows)
        self.assertTrue(prepared.loc[15, "eligible_target"])
        self.assertFalse(prepared.loc[15, "eligible_forecast"])
        self.assertTrue(np.isnan(prepared.loc[15, "previous_week"]))

    def test_split_rejects_household_overlap(self):
        rows = fixture().assign(energy_coverage=1.)
        manifest = rows[["meter", "date"]].assign(
            chronological=["train"] * 8 + ["validation"] * 8 + ["test"] * 8,
            household_grouped=["train"] * 7 + ["excluded"] + ["validation"] * 8 + ["test"] * 8,
        )
        with self.assertRaisesRegex(ValueError, "meter crosses"):
            audit_split(rows, manifest)

    def test_mase_for_unseen_meter_is_undefined(self):
        prepared = prepare(fixture())
        train = prepared.iloc[:12]
        test = prepared.iloc[16:].assign(meter="BR02")
        predictions = test[["meter", "date", TARGET, "previous_day", "previous_week"]].copy()
        predictions["ridge"] = predictions["hist_gradient_boosting"] = predictions[TARGET] + .5
        metrics, per_meter = forecast_metrics(test, predictions, train)
        self.assertEqual(metrics["metrics"]["ridge"]["mae"], .5)
        self.assertTrue(all(metrics["metrics"][method]["seasonal_mase"] is None for method in FORECASTS))
        self.assertTrue(per_meter.mase.isna().all())

    def test_fixed_ranking_budget_uses_common_scores_and_stable_ties(self):
        scores = pd.DataFrame({
            "meter": ["BR03", "BR02", "BR01"], "date": pd.to_datetime(["2021-01-01"] * 3),
            "robust": [100., 2., 2.], "isolation_forest": [100., 2., 1.],
            "forecast_residual": [np.nan, 0., 1.],
        })
        ranked, overlap, cases = rank_scores(scores, 1)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked.loc[ranked.meter.eq("BR01"), "robust_rank"].iloc[0], 1)
        self.assertEqual(overlap["robust_vs_isolation_forest"]["intersection"], 0)
        self.assertEqual(len(cases), 2 * len(ANOMALY))
