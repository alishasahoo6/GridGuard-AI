"""Focused tests for retrospective accounting. No fitting or external data."""
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.detection import research_phase_7_4 as audit


class ErrorTests(unittest.TestCase):
    def test_ranking_loss_handles_ties_and_unflagged_negatives(self):
        y = np.array([1, 0, 0, 1])
        scores = np.array([.8, .8, .3, .1])
        loss = audit.losses(y, scores, np.array([1, 1, 0, 0], bool))
        np.testing.assert_allclose(loss["ap_on_positive"], [.25, 0, 0, .25])
        np.testing.assert_allclose(loss["ap_on_negative"], [0, .375, .125, 0])
        np.testing.assert_allclose(loss["f1_loss"], [0, .25, 0, .25])
        np.testing.assert_array_equal(loss["rank"], [1, 2, 3, 4])

    def test_fractional_groups_sum_once(self):
        y = np.array([1, 0, 1, 0])
        flags = np.array([1, 1, 0, 0], bool)
        loss = audit.losses(y, np.array([.9, .8, .5, .1]), flags)
        traits = dict.fromkeys(("high_load", "long_zero", "quality_gap", "abrupt", "variable_months"),
                               np.array([False, True, False, False]))
        results = pd.DataFrame(audit.allocate(traits, y, flags, loss))
        self.assertAlmostEqual(results.fp.sum(), 1.)
        self.assertAlmostEqual(results.fn.sum(), 1.)
        self.assertAlmostEqual(results.fp.iat[0], .2)
        self.assertAlmostEqual(results.f1_loss_share.sum(), 1.)

    def test_change_requires_measured_support(self):
        raw = np.full((3, 365), np.nan)
        raw[:, :28] = 10.
        raw[0, 28:56] = 0.
        raw[1, 28:48] = 0.
        raw[2, 28:49] = 20.
        valid, rise, drop, _, _ = audit.weekly_changes(raw, np.array([5.,5.,15.]))
        np.testing.assert_array_equal(valid, [True, False, True])
        np.testing.assert_array_equal(rise, [False, False, True])
        np.testing.assert_array_equal(drop, [True, False, False])

    def test_same_months_across_leap_year(self):
        months = audit.frozen.source.CALENDAR.month.to_numpy().astype(float)
        raw = np.vstack([months, np.ones(len(months)), months])
        raw[2, :-365] = np.nan
        _, corr = audit.seasonality(raw)
        self.assertAlmostEqual(corr[0], 1.)
        self.assertTrue(np.isnan(corr[1:]).all())
        self.assertTrue(np.isnan(audit.seasonality(raw[:, -365:])[1]).all())

    def test_duplicate_multiplicity_conflict_and_boundary(self):
        df = pd.DataFrame(dict(consumer_id=["a", "b", "c"], phase_7_partition=["fold_0"]*3,
                               audit_group=[1,1,1], target_label=[0,0,1]))
        raw = np.array([[0.,1.,2.,3.,4.], [0.,1.,2.,3.,4.], [np.nan,1.,2.,3.,4.]])
        summary, pairs, flags = audit.duplicate_audit(df, raw, 5)
        self.assertEqual(len(pairs), 3)
        self.assertEqual(summary[0]["pairs"], 1)
        self.assertEqual(summary[1]["opposite_label_pairs"], 2)
        self.assertTrue(flags["conflict"].all())
        df.loc[2, "phase_7_partition"] = "fold_1"
        self.assertRaises(ValueError, audit.duplicate_audit, df, raw, 5)

    def test_budget_precision_and_marginal_return(self):
        rows = list(audit.capacity(np.array([1,0,1,0]), np.array([.7,.3,.3,.1]), (2,3)))
        self.assertTrue(rows[0]["tied_boundary"])
        self.assertEqual(rows[0]["precision"], .5)
        self.assertEqual(rows[1]["marginal"], 1.)
        self.assertEqual(rows[1]["recall"], 1.)


@unittest.skipUnless((audit.OUT/"manifest.json").exists(), "Run private development audit first")
class ExportTests(unittest.TestCase):
    def test_output_integrity_and_reconciliation(self):
        manifest = audit.read(audit.OUT/"manifest.json")
        self.assertEqual(manifest["source"], audit.digest(Path(audit.__file__)))
        for file, checksum in manifest["outputs"].items():
            self.assertEqual(audit.digest(audit.OUT/file), checksum)
        for cohort in audit.HASHES:
            cases = pd.read_csv(audit.OUT/(cohort+"_cases.csv"), dtype={"consumer_id":str})
            origin = pd.read_csv(audit.C/cohort/"predictions/order.csv", dtype={"consumer_id":str})
            pd.testing.assert_frame_equal(cases[origin.columns], origin)
            self.assertFalse(cases.quarantine.any())
            self.assertTrue(cases.groupby("audit_group").phase_7_partition.nunique().eq(1).all())
            labels = cases.target_label.to_numpy()
            decisions = cases[[m+"_flag" for m in audit.PANEL]].to_numpy()
            np.testing.assert_array_equal(cases.unanimous_fp, (labels == 0) & decisions.all(axis=1))
            np.testing.assert_array_equal(cases.unanimous_fn, (labels == 1) & ~decisions.any(axis=1))
            for model in audit.PANEL[:2]:
                order = cases.sort_values(model, ascending=False, kind="stable")
                budgets = pd.read_csv(audit.OUT/"budgets.csv")
                for row in budgets[(budgets.model == model) & (budgets.cohort == cohort)].itertuples():
                    self.assertEqual(row.tp, order.target_label.iloc[:row.budget].sum())
                comb = pd.read_csv(audit.OUT/"combinations.csv")
                parts = comb[(comb.model==model) & (comb.cohort==cohort)]
                self.assertEqual(parts.n.sum(), len(cases))
                self.assertAlmostEqual(parts.ap_on_negative_share.sum(), 1.)
                self.assertAlmostEqual(parts.f1_loss_share.sum(), 1.)

    def test_stress_intersections(self):
        for name in audit.HASHES:
            cases = pd.read_csv(audit.OUT/(name+"_cases.csv"))
            checks = [cases[m+"_flag"].to_numpy() for m in audit.PANEL[:2]]
            for gap in (7,30,60,90):
                with np.load(audit.C/name/"predictions"/f"recent{gap}.npz") as data:
                    checks.extend([data["blend_stats_flag"], data["blend_augmented_flag"]])
            np.testing.assert_array_equal(cases.all_gaps_fp, np.all(checks, axis=0) & cases.target_label.eq(0))
            np.testing.assert_array_equal(cases.all_gaps_fn, ~np.any(checks, axis=0) & cases.target_label.eq(1))


if __name__ == "__main__":
    unittest.main()
