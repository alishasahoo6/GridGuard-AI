"""Synthetic checks for Phase 7.8 exports. Never fit or run the models."""
import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np
import pandas as pd

if importlib.util.find_spec("numba") is None:
    raise unittest.SkipTest("Use the research environment")

from src.detection import research_phase_7_8 as review
from src.detection import research_phase_7_8_baselines as historical


class FrozenReviewTests(unittest.TestCase):
    def setUp(self):
        self.ids = np.array([f"ID{i:04}" for i in range(640)])
        self.y = np.arange(640) % 2
        self.scores = np.where(self.y, .8, .2)
        self.flags = self.scores >= .5
        self.sample = {"clean": (self.scores, self.flags)}
        self.archive = pd.DataFrame(dict(target_label=self.y, old=self.scores),
                                    index=self.ids).iloc[::-1]

    def test_cannot_process_incomplete_run(self):
        with patch.object(review, "FINAL", Path("no-evaluation-here")), \
                patch.object(review.frozen, "verify") as verify:
            with self.assertRaises(ValueError):
                review.completed()
            verify.assert_not_called()

    def test_out_of_order_historical_ids_and_distinct_intersections(self):
        sub = self.archive.iloc[40:]
        keep, arms = historical.match(self.ids, self.y, "phase6", (sub, {"old": .8}), self.sample)
        self.assertEqual(keep.sum(), 600)
        np.testing.assert_array_equal(arms["old"][1], self.y[:600])
        np.testing.assert_array_equal(arms["clean"][0], arms["old"][0])
        with self.assertRaises(ValueError):
            historical.match(self.ids, self.y, "phase71", (sub, {"old": .8}), self.sample)

    def test_inconsistent_historical_proxy_fails(self):
        with self.assertRaises(AssertionError):
            historical.match(self.ids, 1-self.y, "external", (self.archive, {"old": .5}), self.sample)

    def test_duplicate_archived_key_fails(self):
        bad = pd.concat([self.archive, self.archive.iloc[:1]])
        with self.assertRaises(ValueError):
            historical.match(self.ids, self.y, "legacy", (bad, {"old": .5}), self.sample)

    def test_paired_identical_scores_have_zero_deltas(self):
        matched = dict(self.sample, old=(self.scores, self.flags))
        samples = historical.paired(self.y, np.arange(len(self.y))//2, matched, draws=7)
        self.assertEqual(len(samples["clean"]), 7)
        np.testing.assert_array_equal(samples["clean"] - samples["old"], 0.)

    def test_budget_ties_break_by_ascending_id(self):
        scores = np.zeros_like(self.scores)
        row = historical.stats.measure(self.y, scores, self.flags)
        order = review.verify_ranking(self.y[::-1], self.ids[::-1], scores, row)
        np.testing.assert_array_equal(self.ids[::-1][order], self.ids)
        found = list(review.budget_rows({}, self.y, np.arange(len(self.y))))
        self.assertEqual([r["positives_found"] for r in found], [25, 50, 250])
        self.assertEqual(found[-1]["recall"], 250/320)

    def test_nonfinite_and_changed_decisions_rejected(self):
        review.verify_policy(self.scores, self.flags, .8)
        with self.assertRaises(ValueError):
            review.verify_policy(self.scores, self.flags, .81)
        with self.assertRaises(ValueError):
            review.verify_policy(self.scores*np.nan, ~self.flags, .5)

    def test_empty_subgroup_and_large_subgroup_counts(self):
        for mask in (np.zeros(len(self.y), bool), np.ones(len(self.y), bool), self.flags):
            row = review.metrics.group_counts(self.y, self.flags, mask)
            review.confusion(self.y[mask], self.flags[mask], row, subgroup=True)
            row["false_negatives"] += 1
            with self.assertRaises(ValueError):
                review.confusion(self.y[mask], self.flags[mask], row, subgroup=True)

    def test_broken_ci_order_rejected(self):
        fields = dict.fromkeys(review.METRICS, [0., 1.])
        fields["ap"] = [1., 0.]
        report = dict(metrics={"clean/rocket": dict(ap=.5)}, intervals=dict(
            requested=300, valid=300, bounds={"clean/rocket": {"absolute": fields}}))
        with self.assertRaises(ValueError):
            list(review.verify_intervals("synthetic", report))

    def test_descriptive_data_cannot_pass_a_gate(self):
        with self.assertRaises(ValueError):
            list(review.acceptance_rows("external_365", {"decision": {"status": "criteria met"}}))

    def test_strict_ap_and_inclusive_performance_bounds(self):
        baseline = dict(n=640, positives=320, ap=.60, roc=.90, f1=.65, p100=.80, p500=.70,
                        false_positives=10, slices={"high_load": dict(positives=20, negatives=20,
                        false_positive_rate=.10, recall=.50)})
        inputs = {k: baseline.copy() for k in ("clean/clean", "clean/robust", "clean/rocket",
                                               "recent90/robust", "recent90/rocket")}
        inputs["recent90/robust"]["false_positives"] = 20
        ci = {"clean/clean": {"clean/rocket": {"ap": [0., .1]}},
              "recent90/robust": {a: {"ap": [.01, .1]} for a in ("recent90/rocket", "recent90/clean")}}
        report = dict(metrics=inputs, coverage=dict(retained=576, history_eligible=640),
                      intervals=dict(valid=285, requested=300, bounds=ci))
        report["decision"] = review.metrics.acceptance(report, 1035)
        rows = list(review.acceptance_rows("confirmation_1035", report))
        self.assertEqual(len(rows), 20)
        self.assertEqual([r["criterion"] for r in rows if not r["passed"]], ["clean_ap"])
