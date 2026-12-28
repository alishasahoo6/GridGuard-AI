"""Synthetic checks for the Phase 7.5 electrical experiment."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

if any(importlib.util.find_spec(name) is None for name in ("numba", "lightgbm")):
    raise unittest.SkipTest("Use the isolated Phase 7.3B research environment")

from src.detection import research_phase_7_5 as study
from src.detection import research_phase_7_5_features as f
from src.detection import research_phase_7_5_evaluate as ev
from src.detection import research_phase_7_5_ablation as ablation
from src.detection import research_phase_7_5_review as review
from src.features.consumer_profiles import FEATURE_DEFINITIONS


DATES = study.d.source.CALENDAR


class ElectricalTests(unittest.TestCase):
    def test_missing_is_never_a_zero_week(self):
        x = np.full((4, 365), np.nan)
        x[0] = 0.
        x[2, -5:] = 0.
        x[3, -4:] = 7.
        fields, w = f.local(x, DATES[-365:])
        self.assertTrue((w[0] == 0.).all())
        self.assertEqual(w[2, -1], 0.)
        self.assertTrue(np.isnan(w[[1, 3]]).all())
        self.assertTrue(fields.iloc[1].isna().all())
        self.assertTrue(fields.positive_floor.isna().all())
        self.assertFalse(np.isinf(fields.to_numpy()).any())

    def test_calendar_month_pairs_include_leap_year_and_first_partial_year(self):
        values = DATES.month.to_numpy().astype(float)
        raw = np.tile(values, (3, 1))
        raw[0, DATES >= "2015-11-01"] /= 2
        raw[1, DATES < "2015-11-01"] = np.nan
        raw[2, (DATES.year == 2015) & (DATES.month <= 10)] = np.nan
        x, _ = f.local(raw, DATES)
        self.assertAlmostEqual(x.annual_shift[0], -.5)
        self.assertAlmostEqual(x.annual_shape[0], 1.)
        self.assertTrue(np.isnan(x.annual_shift[1]))
        self.assertAlmostEqual(x.annual_shift[2], 0.)
        one, _ = f.local(raw[:, -365:], DATES[-365:])
        self.assertNotIn("annual_shift", one)
        self.assertNotIn("annual_shape", one)

    def test_month_trough_needs_both_neighbors(self):
        dates = DATES[-365:]
        x = np.full((2, 365), 10.)
        x[:, dates.month == 6] = 0.
        x[1, dates.month == 5] = np.nan
        out, _ = f.local(x, dates)
        np.testing.assert_array_equal(out.month_trough, [1., 0.])

    def test_drop_cycles_require_observed_recovery(self):
        row = [10., 10., 2., 0., 10., 10., 0., 0., 0., 10., 10.]
        w = np.tile(row, (3, 1))
        w[1, 7] = np.nan
        w[2, 4:6] = np.nan
        result = f.episodes(w, np.full(3, 10.))
        # The third row has no six-week span in which a cycle could be observed.
        np.testing.assert_allclose(result, [[3, 1., 2], [2, .9, 1], [3, 1., np.nan]])
        observed = np.column_stack([w[2:], [[10.]]])
        self.assertEqual(f.episodes(observed, np.array([10.]))[0, 2], 0.)

    def test_change_persistence_and_censoring(self):
        w = np.tile([10.]*4 + [2.]*8 + [10.]*4, (3, 1))
        w[1, 9] = np.nan
        w[2, 12:] = 2.
        x = f.changes(w, np.full(3, 10.))
        np.testing.assert_allclose(x[0], [.8, .8, 12, 1., .2])
        self.assertTrue(np.isnan(x[1, 3:]).all())
        self.assertEqual(x[2, 4], 0.)
        self.assertTrue(np.isnan(f.changes(w[:1, :10], np.array([10.]))[0, 4]))

    def test_repeatable_week_and_load_invariance(self):
        dates = DATES[-365:]
        row = dates.dayofweek.to_numpy().astype(float)+1.
        x, _ = f.local(np.vstack([row, row*100]), dates)
        self.assertAlmostEqual(x.weekday_repeat[0], 1.)
        self.assertAlmostEqual(x.weekend_contrast[0], (6.5-3)/(6.5+3))
        np.testing.assert_allclose(x.iloc[0], x.iloc[1], atol=1e-12, equal_nan=True)

    def test_invalid_calendar_cannot_compress_missing_days(self):
        with self.assertRaises(ValueError):
            f.local(np.zeros((1, 365)), DATES[-366:].delete(16))


class PeerTests(unittest.TestCase):
    def setUp(self):
        self.stats = pd.DataFrame(dict(mean_consumption=np.ones(32), cv_consumption=np.zeros(32)))
        self.w = np.ones((32, 16))
        self.w[:2] = 0.
        self.bank = f.Peers.fit(self.stats, self.w)

    def test_remove_whole_training_component_and_require_30_others(self):
        groups = np.arange(32)
        groups[1] = 0
        x = self.bank.transform(self.stats, self.w, groups)
        np.testing.assert_allclose(x.peer_shortfall[:2], .5)
        groups[2] = 0
        sparse = self.bank.transform(self.stats, self.w, groups)
        self.assertTrue(sparse.peer_shortfall[:3].isna().all())

    def test_no_companion_held_out_row_changes_a_peer_score(self):
        expected = self.bank.transform(self.stats.iloc[:1], self.w[:1])
        data = self.w.copy()
        data[1:] = 1000.
        x = self.bank.transform(self.stats, data)
        pd.testing.assert_frame_equal(x.iloc[:1], expected)
        np.testing.assert_allclose(x.peer_shortfall[0], .5*30/32)
        np.testing.assert_array_equal(self.bank.counts[0], 32)

    def test_peer_weekly_support_excludes_missing_but_counts_zeros(self):
        self.w[2:5] = np.nan
        self.bank = f.Peers.fit(self.stats, self.w)
        np.testing.assert_array_equal(self.bank.counts[0], 29)
        self.assertTrue(self.bank.transform(self.stats, self.w).isna().all().all())


class ProtocolTests(unittest.TestCase):
    def test_leave_one_group_out_keeps_all_original_fields_and_no_audit_flags(self):
        orig = pd.DataFrame(columns=list(FEATURE_DEFINITIONS))
        for width, count in ((365, 16), (1035, 18)):
            x, _ = f.local(np.ones((1, width)), DATES[-width:])
            specs = study.columns(orig, x)
            self.assertEqual(specs["baseline"], list(orig.columns))
            self.assertEqual(len(set(specs["full"])), 27+count)
            for group, cols in f.GROUPS.items():
                self.assertEqual(specs["minus_"+group], [k for k in specs["full"] if k not in cols])
            with self.assertRaises(ValueError):
                study.columns(orig, x.assign(unanimous_fn=True))

    def test_inner_mapping_ignores_outer_and_in_sample_predictions(self):
        frame = pd.DataFrame(dict(phase_7_partition=list(study.d.FOLDS)*2))
        paths = {"0": np.array([np.nan, .23, 12., np.nan, .45, 12.]),
                 "1": np.array([.31, np.nan, 12., .14, np.nan, 12.])}
        np.testing.assert_array_equal(study.d.inner_scores(frame, "01", paths), [.31, .23, .14, .45])
        paths["0"][1] = np.nan
        with self.assertRaises(ValueError):
            study.d.inner_scores(frame, "01", paths)

    def test_inner_fit_and_fixed_blend_math(self):
        rng = np.random.default_rng(134)
        y = np.arange(100) % 2
        r, clean, gap, base, added = rng.uniform(.01, .99, size=(5, len(y)))
        trees = {"baseline": base, "full": added}
        policy = study.policy(y, trees, r, clean, gap)
        result = study.combine(trees, r, clean, gap, policy["stacks"])
        np.testing.assert_array_equal(result["frozen_clean"], (r+clean)/2)
        np.testing.assert_allclose(result["fusion_clean"], .4*r+.4*clean+.2*added)
        np.testing.assert_allclose(result["control_gap"], .4*r+.4*gap+.2*base)
        for arm, score in result.items():
            self.assertEqual(policy["thresholds"][arm], study.d.cutoff(y, score))
        after = study.combine(trees, r, clean, 1-gap, policy["stacks"])
        np.testing.assert_array_equal(after["fusion_clean"], result["fusion_clean"])
        with self.assertRaises(ValueError):
            study.logits(np.array([1.01]))

    def test_stress_recomputes_latest_inputs_and_checks_positions(self):
        cols = list(FEATURE_DEFINITIONS)
        raw = np.ones((2, 1035))
        raw[0, -365:-300] = 0.
        ids = np.arange(2)
        profiles = pd.DataFrame(study.d.gaps.compute_profiles(raw[:, -365:], ids, cols), columns=cols)
        cohort = SimpleNamespace(readings=raw, ids=ids, profiles=profiles)
        deleted = dict(start=np.full(2, 670), removed=np.full(2, 90))
        altered, _, weeks, _ = study.stress(cohort, "recent90", np.zeros(2), deleted)
        np.testing.assert_array_equal(altered.valid_days_count, 275)
        np.testing.assert_array_equal(altered.zero_reading_count, 0)
        self.assertTrue(np.isnan(weeks[:, -51:-40]).all())
        self.assertEqual(profiles.zero_reading_count.iloc[0], 65)
        with self.assertRaises(AssertionError):
            study.stress(cohort, "recent90", np.full(2, .5), deleted)
        deleted["start"][:] = 0
        same, _, weeks, _ = study.stress(cohort, "early90", np.zeros(2), deleted)
        pd.testing.assert_frame_equal(same, profiles)
        self.assertTrue(np.isnan(weeks[:, :10]).all())

    def test_component_bootstrap_pairs_and_preserves_ties(self):
        groups = np.array([0, 0, 1, 2, 2, 3])
        weights = ev.component_draws(groups, 40)
        np.testing.assert_array_equal(weights[:, 0], weights[:, 1])
        np.testing.assert_array_equal(weights[:, 3], weights[:, 4])
        np.testing.assert_array_equal(weights, ev.component_draws(groups, 40))
        y = np.array([0, 1, 0, 1, 0, 1])
        score = np.array([.8, .8, .5, .2, .2, .1])
        flags = score >= .5
        point = ev.metrics.measure(y, score, flags)
        np.testing.assert_allclose(ev.metrics.Ranked(y, score, flags).draw(np.ones(6, int)),
                                   [point[k] for k in ev.metrics.FIELDS])
        selected = ev.selections(y, score, flags, 1)
        np.testing.assert_array_equal(selected["clean_tp"], [1, 1, 0, 0, 0, 0])

    def test_recovery_does_not_hide_displacement(self):
        y = np.array([1, 1, 0, 0])
        before = np.array([0, 1, 1, 0], bool)
        after = ~before
        masks = dict(persistent_fn=~before & (y == 1), persistent_high_fp=before & (y == 0),
                     high_load=np.ones(4, bool), abrupt=y == 1)
        row = ev.movements(y, after, before, masks)
        for key in ("recovered", "cleared", "abrupt_recovered", "gained_tp", "lost_tp",
                    "new_fp", "removed_fp", "high_new_fp", "high_removed_fp"):
            self.assertEqual(row[key], 1)


@unittest.skipUnless((study.OUT/"ablation/manifest.json").exists(), "Run the private study first")
class ExportTests(unittest.TestCase):
    def test_sealed_outputs_and_fusion_controls(self):
        ev.verify()
        root = study.OUT
        results = study.read(root/"results.json")
        check = study.read(root/"verification.json")
        self.assertEqual(check["reviewer"], study.digest(Path(review.__file__)))
        self.assertEqual(check["results"], study.digest(root/"results.json"))
        self.assertEqual(results["predictions"], study.digest(root/"predictions.json"))
        for key, expected in results["tables"].items():
            self.assertEqual(study.digest(root/key), expected)
        meta = study.read(root/"ablation/manifest.json")
        self.assertEqual(meta["source"], study.digest(Path(ablation.__file__)))
        self.assertEqual(meta["evaluator"], study.digest(Path(ev.__file__)))
        self.assertEqual(meta["inputs"], results["predictions"])
        for key, expected in meta["files"].items():
            self.assertEqual(study.digest(root/"ablation"/key), expected)
        effects = pd.read_csv(root/"ablation/effects.csv")
        self.assertEqual(set(effects.omitted), {"all", *f.GROUPS})
        controls = effects[effects.omitted == "all"].copy()
        controls["model"] = "fusion_"+controls.fusion
        controls["reference"] = controls.scenario+"/control_"+controls.fusion
        joined = controls.merge(pd.read_csv(root/"intervals.csv"), validate="one_to_one",
                                on=["cohort", "scenario", "model", "reference", "metric"])
        self.assertEqual(len(joined), 11*2*16)
        for a, b in (("difference", "estimate"), ("low_x", "low_y"), ("high_x", "high_y")):
            np.testing.assert_allclose(joined[a], joined[b], atol=1e-12, rtol=0)

    def test_diagnostic_join_and_net_changes(self):
        focus = pd.read_csv(study.OUT/"diagnostic_cases.csv", dtype={"consumer_id": str})
        old = pd.read_csv(ev.audit.OUT/"common_cases.csv", dtype={"consumer_id": str})
        ix = old.unanimous_fn | (old.unanimous_fp & old.high_load)
        np.testing.assert_array_equal(focus.consumer_id, old.consumer_id[ix])
        pos = focus.target_label.eq(1)
        self.assertEqual((pos.sum(), (~pos).sum()), (246, 72))
        changes = pd.read_csv(study.OUT/"transitions.csv")
        rows = changes[(changes.cohort == "common") & (changes.scenario == "clean") &
                       (changes.reference == "frozen_clean") & (changes.rule == "locked")]
        for row in rows.itertuples():
            flag = focus[row.model+"_flag"]
            self.assertEqual(row.recovered, (pos & flag).sum())
            self.assertEqual(row.cleared, (~pos & ~flag).sum())
            self.assertEqual(row.abrupt_recovered, (pos & flag & focus.abrupt).sum())
            self.assertEqual(row.true_positives, 507+row.gained_tp-row.lost_tp)
            self.assertEqual(row.false_positives, 399+row.new_fp-row.removed_fp)


if __name__ == "__main__":
    unittest.main()
