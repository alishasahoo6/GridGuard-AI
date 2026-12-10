"""Focused tests for calendar-aligned research feature extraction."""

import unittest
from io import StringIO
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.detection.research_data import FEATURES, history_fingerprint
from src.detection.research_phase_6_3 import extract_development, feature_sets
from src.features.research_consumption import GROUPS, NAMES, describe


class ConsumptionFeatureTests(unittest.TestCase):
    def test_sustained_drop_and_observed_recovery(self):
        days = np.arange(365) % 7
        x = np.full(365, 10.)
        x[90:120] = 0
        result = dict(zip(NAMES, describe(x, days)))
        self.assertEqual(result["sustained_drop_days"], 30)
        self.assertEqual(result["recovery_fraction"], 1)
        self.assertAlmostEqual(result["largest_level_step"], 1)
        x[100] = np.nan
        result = dict(zip(NAMES, describe(x, days)))
        self.assertEqual(result["sustained_drop_days"], 19)
        x[90:120] = 10
        x[-14:] = 0
        result = dict(zip(NAMES, describe(x, days)))
        self.assertEqual(result["sustained_drop_days"], 14)
        self.assertTrue(np.isnan(result["recovery_fraction"]))

    def test_missing_and_zero_have_distinct_semantics(self):
        days = np.arange(365) % 7
        zeros = dict(zip(NAMES, describe(np.zeros(365), days)))
        missing = dict(zip(NAMES, describe(np.full(365, np.nan), days)))
        self.assertEqual(zeros["median_rolling_cv"], 0)
        self.assertEqual(zeros["direction_transition_entropy"], 0)
        self.assertTrue(np.isnan(missing["median_rolling_cv"]))
        self.assertTrue(np.isnan(missing["direction_transition_entropy"]))
        self.assertTrue(np.isnan(zeros["lag1_autocorrelation"]))

    def test_weekday_and_autocorrelation_capture_distinct_patterns(self):
        days = np.arange(365) % 7
        weekly = dict(zip(NAMES, describe(days.astype(float) + 1, days)))
        alternating = dict(zip(NAMES, describe((np.arange(365) % 2).astype(float) + 1, days)))
        self.assertAlmostEqual(weekly["weekday_variance_fraction"], 1)
        self.assertLess(alternating["weekday_variance_fraction"], .01)
        self.assertAlmostEqual(alternating["lag1_autocorrelation"], -1)
        self.assertAlmostEqual(alternating["direction_transition_entropy"], 0)

    def test_extraction_excludes_future_columns_and_non_development_ids(self):
        raw = "CONS_NO,2020-01-04,2020-01-03,2020-01-01\na,999,3,0\nb,100,2,1\n"
        members = pd.DataFrame({"consumer_id": ["a"], "history_group": [history_fingerprint([0, np.nan, 3])]})
        read_csv = pd.read_csv
        with patch("src.detection.research_phase_6_3.pd.read_csv",
                   side_effect=lambda path, **options: read_csv(StringIO(raw), **options)):
            extracted = extract_development("fixture.csv", members, {"cutoff": "2020-01-03", "days": 3})
        self.assertEqual(extracted.index.tolist(), ["a"])
        self.assertEqual(tuple(extracted.columns), NAMES)

    def test_ablation_preserves_base_features_and_removes_exact_groups(self):
        variants = feature_sets()
        self.assertEqual(variants["base_replay"], FEATURES)
        self.assertEqual(len(set(NAMES)), 7)
        self.assertEqual(variants["all_groups"], FEATURES + NAMES)
        for group, names in GROUPS.items():
            self.assertEqual(variants[f"only_{group}"], FEATURES + names)
            self.assertEqual(set(variants["all_groups"]) - set(variants[f"without_{group}"]), set(names))
