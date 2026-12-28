import importlib.util
from contextlib import contextmanager
import shutil
from uuid import uuid4
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

if importlib.util.find_spec("torch") is None:
    raise unittest.SkipTest("Use the isolated Phase 7.3B environment")

from src.detection import research_phase_7_3c as study
from src.detection import research_phase_7_3c_predict as pred
from src.detection import research_phase_7_3c_evaluate as ev
from src.features.consumer_profiles import FEATURE_DEFINITIONS


@contextmanager
def scratch():
    root = Path(__file__).resolve().parents[1]/"scratch"
    path = root/("phase73c-test-"+uuid4().hex)
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        if path.resolve().parent == root.resolve():
            shutil.rmtree(path)


def fake_cohort():
    rows = np.tile(np.arange(365.) % 17, (15, 1))
    rows[0, :3] = np.nan
    ids = np.arange(len(rows))
    cols = list(FEATURE_DEFINITIONS)
    stats = study.d.gaps.compute_profiles(rows, ids, cols)
    frame = pd.DataFrame({"phase_7_partition": [*study.d.FOLDS]*5})
    return SimpleNamespace(name="year", readings=rows, ids=ids, profiles=pd.DataFrame(stats, columns=cols),
                           split=lambda scope: study.d.bank.split(frame, scope))


class TrainingTests(unittest.TestCase):
    def test_final_year_overlap_including_boundary(self):
        raw = np.tile(np.arange(1035.) % 17, (6, 1))
        raw[:, -4] = np.nan
        raw[:, -1] = 0
        copy = raw.copy()
        starts = np.array([0, 663, 664, 682, 945, 1032])
        lengths = np.array([90, 7, 7, 30, 90, 0])
        ids, cols = np.arange(len(raw)), list(FEATURE_DEFINITIONS)
        ix, stats = study.refresh(raw, ids, cols, starts, lengths)
        np.testing.assert_array_equal(ix, [2, 3, 4])
        np.testing.assert_array_equal(raw, copy)
        for row, start, length in zip(copy, starts, lengths):
            row[start:start+length] = np.nan
        expected = study.d.gaps.compute_profiles(copy[:, -365:], ids, cols)
        np.testing.assert_array_equal(stats, expected[ix])
        np.testing.assert_array_equal(stats[:, cols.index("valid_days_count")], [363, 334, 275])
        self.assertEqual(stats.shape, (3, 27))

    def test_reproducible_without_shared_eval_draws(self):
        for width in (365, 1035):
            starts, lengths = study.gap_plan(2048, width, "1", 3)
            self.assertTrue((starts+lengths <= width).all())
            self.assertEqual(set(lengths), {0, 7, 30, 60, 90})
            np.testing.assert_array_equal(starts, study.gap_plan(2048, width, "1", 3)[0])
            self.assertFalse(np.array_equal(starts, study.gap_plan(2048, width, "1", 4)[0]))
        self.assertNotEqual(study.GAP_SEED, study.d.accepted.GAP_SEED)

    def test_training_views_isolated_and_complete(self):
        c = fake_cohort()
        before = c.readings.copy()
        fit, held = c.split("02")
        with scratch() as tmp, patch.object(study, "OUT", tmp):
            signals, profiles = study.training_view(c, "02", 1, fit)
            self.assertFalse((Path(tmp)/"year/training_gaps/1").exists())
            np.testing.assert_array_equal(before, c.readings)
            damaged = before[fit].copy()
            damaged[np.isnan(signals.numpy())] = np.nan
            cols = c.profiles.columns.tolist()
            expected = study.d.gaps.compute_profiles(damaged, c.ids[fit], cols)
            np.testing.assert_array_equal(profiles.numpy(), np.arcsinh(expected).astype(np.float32))
            c.readings[held] = 999
            c.profiles.iloc[held] = -555
            repeated = study.training_view(c, "02", 1, fit)
            for left, right in zip((signals, profiles), repeated):
                np.testing.assert_array_equal(left.numpy(), right.numpy())
            self.assertRaises(AssertionError, study.training_view, c, "02", 1, np.r_[fit, held])
            cache = Path(tmp)/"year/training_gaps/0/01.npz"
            cache.write_bytes(b"incomplete")
            self.assertRaises(ValueError, study.training_view, c, "02", 1, fit)

    def test_early_gap_never_modifies_summaries(self):
        raw = np.ones((3, 1035))
        with patch.object(study.d.gaps, "compute_profiles", side_effect=AssertionError):
            ix, stats = study.refresh(raw, np.arange(3), list(FEATURE_DEFINITIONS),
                                      np.array([30, 580, 854]), np.array([7, 90, 0]))
            self.assertEqual(len(ix), 0)
            self.assertEqual(stats.shape, (0, 27))


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.y = np.array([0, 0, 1, 0, 0, 1, 0, 1])
        self.rocket = np.array([.01, .07, .22, .13, .18, .42, .34, .62])
        self.cnn = np.array([.05, .11, .4, .22, .12, .33, .15, .57])

    def test_half_f1_matches_best_expected_prefix(self):
        p = np.array([.88, .15, .15, .13, .76, .87])
        order = np.sort(p)[::-1]
        best = max(2*order[:k].sum()/(k+p.sum()) for k in range(1, len(p)+1))
        self.assertAlmostEqual(2*pred.half_f1(p), best)
        chosen = p >= pred.half_f1(p)
        self.assertAlmostEqual(2*p[chosen].sum()/(chosen.sum()+p.sum()), best)

    def test_monotone_threshold_and_fusion(self):
        p = pred.fit_policies(self.y, self.rocket, {"hybrid": self.cnn})
        observed = pred.decisions(p, self.rocket, {"hybrid": self.cnn})
        blend = (self.cnn+self.rocket)/2
        np.testing.assert_array_equal(observed["blend_hybrid"], blend)
        np.testing.assert_array_equal(observed["blend_hybrid_flag"],
                                      observed["platt_hybrid"] >= p["blend_hybrid"]["mapped"])
        self.assertEqual(p["blend_hybrid"]["raw"], study.d.cutoff(self.y, blend))
        self.assertEqual(len(p["stack"]["coef"]), 2)

    def test_inner_policy_independent_of_held_fold(self):
        frame = pd.DataFrame({"phase_7_partition": np.repeat(study.d.FOLDS, 4)})
        pool, held = study.d.bank.split(frame, "12")
        y = np.r_[np.ones(4), self.y]
        source = {f: np.r_[np.full(4, 999.), self.cnn] for f in "12"}
        ref = {f: np.r_[np.full(4, 999.), self.rocket] for f in "12"}

        def fit():
            return pred.fit_policies(y[pool], study.d.inner_scores(frame, "12", ref),
                                     {"hybrid": study.d.inner_scores(frame, "12", source)})
        baseline = fit()
        y[held] = 0
        for f in "12":
            source[f][held] = ref[f][held] = np.nan
        self.assertEqual(baseline, fit())

    def test_decisions_are_pointwise_under_shift(self):
        policy = pred.fit_policies(self.y, self.rocket, {"hybrid": self.cnn})
        all_rows = pred.decisions(policy, self.rocket, {"hybrid": self.cnn})
        one = pred.decisions(policy, self.rocket[:1], {"hybrid": self.cnn[:1]})
        for k in one:
            np.testing.assert_allclose(one[k], all_rows[k][:1], atol=1e-14)
        self.assertRaises(ValueError, pred.design, np.array([np.nan]))

    def test_calibration_bins_and_zero_one(self):
        s = ev.calibration(self.y, self.y.astype(float))
        self.assertEqual(s["ece"], 0.)
        self.assertEqual(s["brier"], 0.)
        self.assertTrue(np.isfinite(s["log_loss"]))


class EvaluationTests(unittest.TestCase):
    def test_abstention_accounts_for_all_misses(self):
        y = np.array([1, 0, 1, 1, 0, 1])
        flags = np.array([1, 1, 1, 0, 0, 0], bool)
        observed = np.array([274, 273, 270, 300, 365, 201])
        a = ev.selective(y, flags, observed, .75)
        self.assertEqual(a["deferred_positives"], 2)
        self.assertEqual(a["coverage"], .5)
        self.assertEqual(a["lost_tp"], 1)
        self.assertEqual(a["avoided_fp"], 1)
        self.assertEqual(a["missed_without_review"], 3)
        self.assertEqual(a["effective_recall"], .25)
        self.assertEqual(a["accepted_recall"], .5)

    def test_zero_coverage_is_explicit(self):
        a = ev.selective(np.array([1, 0]), np.array([True, False]), np.array([275, 274]), .85)
        self.assertEqual(a["coverage"], 0.)
        self.assertTrue(np.isnan(a["accepted_f1"]))
        self.assertEqual(a["missed_without_review"], 1)

    def test_identical_methods_have_zero_paired_differences(self):
        y = np.tile([1, 0], 30)
        c = SimpleNamespace(name="test", frame=pd.DataFrame({"audit_group": np.repeat(np.arange(30), 2)}), y=y)
        score = np.linspace(.1, .9, len(y))
        arms = {("clean", name): (score, score >= .5) for name in
                ["blend_stats", "blend_augmented", "blend_hybrid", "stats", "augmented", "hybrid"]}
        points = {k: dict(**ev.metrics.measure(y, v[0], v[1]), **ev.calibration(y, v[0]))
                  for k, v in arms.items()}
        rows = pd.DataFrame(ev.paired(c, arms, points, draws=12))
        self.assertTrue((rows[rows.reference != ""][["estimate", "low", "high"]] == 0.).all().all())


if __name__ == "__main__":
    unittest.main()
