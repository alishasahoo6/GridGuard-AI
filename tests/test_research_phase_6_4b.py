"""Regression tests for CEEW data quality and evaluation boundaries."""

import unittest

import numpy as np
import pandas as pd

from src.detection.research_phase_6_4b import (
    BITS, DAY_KEY, FIELDS, daily_rollup, normalize_intervals, plan_splits, reconcile,
)


def source(rows):
    return pd.DataFrame(rows, columns=list(FIELDS))


class CEEWPreprocessingTests(unittest.TestCase):
    def test_zero_missing_interruption_and_conflicting_duplicate_are_distinct(self):
        rows = source([
            ("2020-01-01 00:00:00", 0, 230, 0, 50, "BR01"),
            ("2020-01-01 00:00:00", 0, 230, 0, 50, "BR01"),
            ("2020-01-01 00:03:00", 0, 0, 0, 0, "BR01"),
            ("2020-01-01 00:06:00", None, 228, 1, 50, "BR01"),
            ("2020-01-01 00:09:00", .2, 230, 1, 50, "BR01"),
            ("2020-01-01 00:09:00", .3, 230, 1, 50, "BR01"),
            ("2020-01-01 00:10:00", .1, 230, 1, 50, "BR01"),
            ("2020-01-03 00:00:00", .1, 230, 1, 50, "BR01"),
        ])
        canonical, observed, overlay, audit = normalize_intervals(rows, "bareilly")
        self.assertEqual(audit["exact_duplicate_extras_removed"], 1)
        self.assertEqual(audit["conflicting_keys"], 1)
        flags = overlay["flags"].tolist()
        self.assertTrue(flags[0] & BITS["zero_energy_with_positive_voltage"])
        self.assertFalse(flags[0] & BITS["candidate_interruption"])
        self.assertTrue(flags[2] & BITS["candidate_interruption"])
        self.assertTrue(flags[3] & BITS["missing_channel"])
        self.assertTrue(flags[6] & BITS["off_grid_timestamp"])
        daily, stats = daily_rollup(canonical, observed)
        first = daily.loc[("BR01", pd.Timestamp("2020-01-01"))]
        self.assertEqual(first["observed_energy_kwh"], 0)
        self.assertEqual(first["missing_telemetry_slots"], 476)
        self.assertEqual(first["conflict_slots"], 1)
        self.assertEqual(first["valid_energy_slots"], 2)
        self.assertEqual(first["candidate_interruption_slots"], 1)
        self.assertTrue(np.isnan(first["complete_energy_kwh"]))
        self.assertEqual(stats["fully_missing_days"], 1)
        self.assertTrue(np.isnan(daily.loc[("BR01", pd.Timestamp("2020-01-02")), "observed_energy_kwh"]))

    def test_power_gate_requires_complete_pairs(self):
        days = pd.date_range("2020-01-01", periods=32)
        key = pd.MultiIndex.from_product([["MH01"], days], names=DAY_KEY)
        daily = pd.DataFrame({"valid_energy_slots": [480] * 30 + [479, 0],
                              "observed_energy_kwh": [5.] * 30 + [4.9, np.nan],
                              "complete_energy_kwh": [5.] * 30 + [np.nan, np.nan]}, index=key)
        published = pd.DataFrame({"published_energy_kwh": [5.] * 32}, index=key)
        _, audit = reconcile(daily, published)
        self.assertTrue(audit["power_semantics_gate_passed"])
        self.assertEqual(audit["partial_paired_days"], 1)
        published.iloc[:2] = 6
        self.assertFalse(reconcile(daily, published)[1]["power_semantics_gate_passed"])

    def test_grouped_splits_are_meter_disjoint_and_forward_in_time(self):
        grid = pd.MultiIndex.from_product([[f"BR{i:02}" for i in range(10)],
                                          pd.date_range("2020-01-01", periods=20)], names=DAY_KEY)
        keys, _ = plan_splits(pd.DataFrame(index=grid), "bareilly")
        included = keys[keys.household_grouped.ne("excluded")]
        self.assertTrue(included.groupby("meter").household_grouped.nunique().eq(1).all())
        self.assertLess(included.loc[included.household_grouped.eq("train"), "date"].max(),
                        included.loc[included.household_grouped.eq("validation"), "date"].min())
        self.assertLess(included.loc[included.household_grouped.eq("validation"), "date"].max(),
                        included.loc[included.household_grouped.eq("test"), "date"].min())
