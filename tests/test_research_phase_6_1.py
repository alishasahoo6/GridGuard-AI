"""Regression coverage for the offline Phase 6.1 experiment."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.detection.research_data import Observation, group_partitions, load_profiles
from src.detection.research_phase_6_1 import fit_detectors, score_rows


class ResearchExperimentTests(unittest.TestCase):
    def test_group_separation_and_mixed_labels(self):
        rows = pd.DataFrame([
            (f"id-{group:03}-{label}", label, f"group-{group}")
            for group in range(100) for label in (0, 1)
        ], columns=["consumer_id", "target_label", "history_group"])
        first = group_partitions(rows, 42)
        second = group_partitions(rows.sample(frac=1, random_state=11), 42)
        pd.testing.assert_frame_equal(first, second)
        self.assertTrue(first.consumer_id.is_unique)
        self.assertTrue(first.groupby("history_group").partition.nunique().eq(1).all())
        self.assertTrue(first.groupby("partition").target_label.mean().eq(.5).all())

    def test_cutoff_missing_day_true_zero_and_conflicting_labels(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            raw = root / "source.csv"
            raw.write_text(
                "CONS_NO,FLAG,2020-01-04,2020-01-03,2020-01-01\n"
                "a,1,999,2,0\nb,0,-999,2,0\nc,0,5,2,\n", encoding="utf-8"
            )
            frame, audit, _ = load_profiles(raw, "FLAG", Observation("2020-01-03", 3, 1, 0),
                                            root / "cache.csv")
            self.assertEqual(audit["missing_calendar_dates"], ["2020-01-02"])
            self.assertEqual(audit["conflicting_groups"], 1)
            self.assertEqual(frame.valid_days_count.tolist(), [2, 2, 1])
            self.assertEqual(frame.mean_consumption.tolist(), [1, 1, 2])
            self.assertEqual(frame.zero_reading_count.tolist(), [1, 1, 0])
            self.assertEqual(frame.history_group.nunique(), 2)
            self.assertEqual(frame.total_days.tolist(), [3, 3, 3])
            self.assertEqual(frame.target_label.tolist(), [1, 0, 0])

    def test_cache_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            raw, cache = root / "source.csv", root / "cache.csv"
            raw.write_text("CONS_NO,FLAG,2020-01-01\na,1,5\n", encoding="utf-8")
            obs = Observation("2020-01-01", 1, 1, 0)
            frame, audit, _ = load_profiles(raw, "FLAG", obs, cache)
            loaded, saved_audit, _ = load_profiles(raw, "FLAG", obs, cache)
            pd.testing.assert_frame_equal(frame, loaded, check_dtype=False)
            self.assertEqual(audit["eligible"], saved_audit["eligible"])
            with self.assertRaisesRegex(ValueError, "Incompatible"):
                load_profiles(raw, "FLAG", Observation("2020-01-02", 1, 1, 0), cache)
            with patch("src.detection.research_data.SCHEMA_VERSION", "changed"):
                with self.assertRaisesRegex(ValueError, "Incompatible"):
                    load_profiles(raw, "FLAG", obs, cache)
            raw.write_text("CONS_NO,FLAG,2020-01-01\na,1,6\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Incompatible"):
                load_profiles(raw, "FLAG", obs, cache)

    def test_validation_and_test_scoring_do_not_refit_preprocessing(self):
        from src.detection.research_data import FEATURES

        train = pd.DataFrame({feature: [1., 2., 3., np.nan] for feature in FEATURES})
        models = fit_detectors(train)
        forest = models["isolation_forest"]
        self.assertTrue(np.all(forest.imputer.statistics_ == 2))
        self.assertTrue(np.all(forest.scaler.center_ == 2))
        baseline = models["statistical"]
        self.assertAlmostEqual(baseline.train_p95_cv, 2.9)
        evaluation = pd.DataFrame({feature: [1e6, 2e6] for feature in FEATURES})
        evaluation = evaluation.assign(consumer_id=["x", "y"], target_label=[0, 1],
                                       history_group=["a", "b"], partition=["validation", "holdout"])
        with (
            patch.object(baseline, "fit", side_effect=AssertionError("unexpected baseline fit")),
            patch.object(forest, "fit", side_effect=AssertionError("unexpected forest fit")),
            patch.object(forest.imputer, "fit", side_effect=AssertionError("unexpected imputer fit")),
            patch.object(forest.scaler, "fit", side_effect=AssertionError("unexpected scaler fit")),
        ):
            result = score_rows(evaluation, models, "fixture")
        self.assertEqual(len(result), 2)
        self.assertTrue(np.all(forest.imputer.statistics_ == 2))
        self.assertTrue(np.all(forest.scaler.center_ == 2))
        self.assertAlmostEqual(baseline.train_p95_cv, 2.9)
