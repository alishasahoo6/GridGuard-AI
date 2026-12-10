"""Regression tests for frozen supervised benchmark boundaries."""

from time import perf_counter
import unittest

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.detection.research_data import FEATURES
from src.detection.research_phase_6_2 import (
    BASELINE, align_cohort, evaluate, fit_models, score, select_candidate,
)


class SupervisedBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            feature: np.arange(40, dtype=float) for feature in FEATURES
        }).assign(consumer_id=[f"id-{i:02}" for i in range(40)],
                  target_label=[0, 1] * 20, partition="train",
                  history_group=[f"group-{i // 2}" for i in range(40)], exclusion="",
                  isolation_forest=np.linspace(0, 1, 40))

    def test_alignment_rejects_label_drift_and_cross_partition_groups(self):
        frame = self.frame.copy()
        frame.loc[20:, "partition"] = "validation"
        identity = ["consumer_id", "target_label", "history_group"]
        manifest = frame[identity + ["partition", "exclusion"]].copy()
        features = frame[identity + ["exclusion", *FEATURES]]
        scores = frame[identity + ["partition", BASELINE]].copy()
        self.assertEqual(len(align_cohort(features, manifest, scores, ("train", "validation"))), 40)
        scores.loc[0, "target_label"] = 1
        with self.assertRaises(AssertionError):
            align_cohort(features, manifest, scores, ("train", "validation"))
        scores.loc[0, "target_label"] = 0
        manifest.loc[0, "partition"] = "validation"
        with self.assertRaisesRegex(ValueError, "crosses partitions"):
            align_cohort(features, manifest, scores, ("train", "validation"))

    def test_scoring_preserves_training_preprocessing(self):
        validation = self.frame.assign(**{column: 1e6 for column in FEATURES}, partition="validation")
        train = self.frame.copy()
        train.loc[0, list(FEATURES)] = np.nan
        with threadpool_limits(limits=1):
            models, _ = fit_models(train)
            scored, _ = score(validation, models)
        imputer = models["logistic_regression"].named_steps["simpleimputer"]
        scaler = models["logistic_regression"].named_steps["standardscaler"]
        np.testing.assert_allclose(imputer.statistics_, 20.)
        np.testing.assert_allclose(scaler.mean_, 20.)
        self.assertTrue(scored[list(models)].apply(lambda col: col.between(0, 1).all()).all())

    def test_validation_selection_uses_ap_and_validation_threshold(self):
        validation = pd.DataFrame({"target_label": [0, 1, 0, 1],
                                   "strong": [.01, .28, .05, .45], "weak": [.8, .2, .7, .3]})
        candidate, choices = select_candidate(validation, ["weak", "strong"])
        self.assertEqual(candidate, "strong")
        self.assertEqual(choices["strong"], {"average_precision": 1., "threshold": .10, "f1": 1.})

    def test_paired_group_bootstrap_identical_predictions(self):
        results = evaluate(self.frame.assign(candidate=self.frame[BASELINE]),
                           {BASELINE: .5, "candidate": .5}, 42, perf_counter() + 20, replicates=10)
        self.assertEqual(results["groups"], 20)
        self.assertEqual(results["metrics"][BASELINE], results["metrics"]["candidate"])
        self.assertTrue(all(bounds == [0, 0] for bounds in
                            results["paired_delta_vs_isolation_forest_ci95"]["candidate"].values()))
