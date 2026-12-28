import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import DisjointSet
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from src.detection import research_phase_7_3a as study
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_calendar as calendar
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_evaluation as evaluation
from src.detection import research_phase_7_3a_gaps as gaps
from src.detection import research_phase_7_3a_metrics as metrics
from src.detection import research_phase_7_3a_rocket as mr


class CalendarTests(unittest.TestCase):
    def test_calendar_controls_preserve_coverage_and_rotation_preserves_circular_runs(self):
        observed = np.random.default_rng(42).random((12,365)) > .2
        ids = np.arange(12)
        for mode in calendar.SEEDS:
            changed = np.isfinite(calendar.change_calendar(observed, ids, mode))
            np.testing.assert_array_equal(observed.sum(axis=1), changed.sum(axis=1))
            self.assertFalse(np.array_equal(observed,changed))
            if mode == "rotate":
                for x, y in zip(observed,changed):
                    self.assertTrue(any(np.array_equal(x,np.roll(y,i)) for i in range(1,365)))

    def test_mask_support_counts_only_training_rows(self):
        frame = pd.DataFrame(dict(phase_7_partition=np.repeat(bank.FOLDS,2),audit_group=[0,0,1,2,3,4]))
        observed = np.array([[1,0],[1,1],[1,1],[0,0],[1,0],[1,0]],dtype=bool)
        _, groups, support = calendar.calendar_groups(frame,observed)
        np.testing.assert_array_equal(support,[2,1,1,0,1,1])
        self.assertEqual(len(set(groups)),2)

    def test_id_before_fields_and_source_guard(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "raw.csv"
            path.write_bytes(b"CONS_NO,FLAG,d1,d2\r\na,1,0,\r\nb,broken,secret,extra,stuff\nc,0,-5,1")
            with data.allowlisted_stream(path, ["a","c"]) as stream:
                self.assertEqual(stream.read(), b"CONS_NO,FLAG,d1,d2\r\na,1,0,\r\nc,0,-5,1")
        for name in ("phase-7-2a-benchmark", "../phase-7-3a-x", "phase-7-3a-../out"):
            with self.assertRaises(ValueError):
                data.run_path(name)

    def test_signal_masks_negative_zero_and_missing(self):
        x = np.array([[0., -2., np.nan, 3.], [np.nan, 0., 0., 0.]])
        np.testing.assert_array_equal(data.representation(x, "mask"), [[1,1,0,1],[0,1,1,1]])
        z = data.representation(x, "absolute")
        self.assertTrue(z[0,0] == 0 and np.isnan(z[0,2]) and z[0,1] < 0)
        scaled = mr.standardize(z, .2, .5)
        self.assertEqual(scaled[0,2], 0)
        self.assertNotEqual(scaled[0,0], 0)
        np.testing.assert_allclose(data.representation(x, "shape"), data.representation(x*8, "shape"))
        np.testing.assert_array_equal(data.representation(x, "shape")[1,1:], 0)

    def test_observed_shuffle_does_not_depend_on_row_order(self):
        raw = np.arange(120, dtype=float).reshape(3,40)
        raw[:,::7] = np.nan
        ids = np.array([120, 100, 9])
        shuffled = data.representation(raw, "shuffle731", ids)
        original = data.representation(raw, "absolute")
        np.testing.assert_array_equal(np.isnan(shuffled), np.isnan(original))
        np.testing.assert_allclose(np.sort(shuffled), np.sort(original))
        np.testing.assert_array_equal(shuffled[::-1], data.representation(raw[::-1], "shuffle731", ids[::-1]))
        self.assertFalse(np.allclose(shuffled, original, equal_nan=True))

    def test_window_blocks_and_masked_padding(self):
        x = np.ones((3,1035))
        x[0,:305] = np.nan
        x[1,305:670] = np.nan
        cases = list(data.eligibility(x))
        np.testing.assert_array_equal(cases[1][-1], [True, False, True])
        np.testing.assert_array_equal(cases[2][-1], [False, False, True])
        padded = bank.window(x, np.arange(3), "pad")
        self.assertTrue(np.isnan(padded[:,:670]).all())
        np.testing.assert_array_equal(padded[:,-365:], x[:,-365:])

    def test_links_no_cap_missing_state_and_transitive_closure(self):
        x = np.zeros((140, 16))
        x[:, 1] = np.arange(140)
        x[2, 2] = np.nan
        x[3, :] = x[2]
        folds = np.arange(140) % 3
        groups = DisjointSet(range(140))
        audit, indices = data.links(x, folds, np.arange(140), groups.merge)
        self.assertEqual(audit["unique"], 139)
        self.assertEqual(audit["near_pairs"], 139*138//2)
        self.assertEqual(len(indices), 140)
        self.assertEqual(groups.subset_size(0), 140)
        x = np.zeros((3,16), dtype=np.float32)
        x[1,:3] = np.nan
        x[2,:6] = np.nan
        audit, _ = data.links(x, folds[:3], np.arange(3))
        self.assertEqual(audit["near_pairs"], 2)
        self.assertEqual(audit["repeated_groups"], 0)

    def test_frozen_training_rows_and_quarantine(self):
        frame = pd.DataFrame(dict(consumer_id=list("abcdefgh"), history_group=range(8),
                                  target_label=[0,1,0,1,0,1,1,1], phase_7_partition=[
                                      "fold_0","fold_0","fold_1","fold_1","fold_2","fold_2","fold_0","fold_1"],
                                  component=range(8), audit_group=[0,1,2,3,4,5,6,6], eligible_365=True,
                                  quarantine=[False]*6+[True,True]))
        primary = bank.cohort(frame,"year")
        for scope in bank.SCOPES:
            train, test = bank.split(primary,scope)
            self.assertEqual(len(train), 2*len(scope))
            self.assertEqual(set(train) | set(test), set(range(6)))
            self.assertFalse(set(primary.component.iloc[train]) & set(primary.component.iloc[test]))
        frame.quarantine = False
        with self.assertRaises(ValueError):
            bank.cohort(frame,"year")


class RocketTests(unittest.TestCase):
    def setUp(self):
        self.raw = np.random.default_rng(7).integers(-1, 4, (15, 33)).astype(float)
        self.ids = np.arange(len(self.raw))

    def test_all_kernels_dilations_padding_and_strict_ppv(self):
        # Independent slow reference on integer series so ties are exact.
        x = self.raw[:3].astype(np.float32)
        ds = np.array([1, 2, 4], dtype=np.int64)
        repeats = np.array([2,1,1], dtype=np.int64)
        biases = np.arange(336, dtype=np.float32) % 7 - 3
        result = mr._ppv(x, ds, repeats, biases)
        self.assertEqual(len(set(map(tuple, mr.KERNELS))), 84)
        for i, row in enumerate(x):
            expected = []
            for j, d in enumerate(ds):
                taps = np.lib.stride_tricks.sliding_window_view(np.pad(row, 4*d),8*d+1)[:,::d]
                for k, indices in enumerate(mr.KERNELS):
                    kernel = -np.ones(9)
                    kernel[indices] = 2
                    response = taps @ kernel
                    np.testing.assert_array_equal(mr._responses(row,d,k), response)
                    if (j+k) % 2:
                        response = response[4*d:-4*d]
                    for _ in range(repeats[j]):
                        expected.append(np.mean(response > biases[len(expected)]))
            np.testing.assert_allclose(result[i], expected, atol=1e-7)

    def test_train_center_bias_holdout_isolation_and_batching(self):
        x = self.raw.copy()
        x[0,0] = np.nan
        fit = mr.fit_rocket(x[:10], "absolute", self.ids[:10])
        source = data.representation(x[:10], "absolute")
        self.assertAlmostEqual(fit.center, np.nanmean(source, dtype=np.float64))
        self.assertAlmostEqual(fit.scale, np.nanstd(source, dtype=np.float64))
        self.assertEqual(len(fit.biases), 1008)
        check = fit.transform(x[10:], self.ids[10:])
        x[-1] = 1e6
        second = mr.fit_rocket(x[:10], "absolute", self.ids[:10])
        np.testing.assert_array_equal(fit.biases, second.biases)
        np.testing.assert_array_equal(check[0], second.transform(x[10:11], self.ids[10:11])[0])
        with self.assertRaises(ValueError):
            second.transform(x[:1,:30], self.ids[:1])

    def test_constant_histories_and_no_imputation_of_observed_zero(self):
        x = np.zeros_like(self.raw)
        x[:,::2] = np.nan
        fit = mr.fit_rocket(x, "shape", self.ids)
        z = mr.standardize(x, fit.center, fit.scale)
        self.assertFalse(np.any(z[:,::2]))
        self.assertTrue(np.all(z[:,1::2] != 0))
        self.assertTrue(np.isfinite(fit.transform(x, self.ids)).all())
        with self.assertRaises(ValueError):
            mr.fit_rocket(x*float("nan"), "absolute", self.ids)

    def test_lossless_checkpoint_corruption_and_train_identity(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            bank.build(folder, "mask", self.raw, self.ids, self.ids[:9])
            model, features = bank.unpack(folder, "mask", self.ids[:9])
            np.testing.assert_array_equal(model.transform(self.raw, self.ids), features)
            with self.assertRaises(AssertionError):
                bank.unpack(folder, "mask", self.ids[1:10])
            path = folder / "mask.npz"
            path.write_bytes(path.read_bytes() + b"bad")
            with self.assertRaises(ValueError):
                bank.verify(folder, "mask")


class EvaluationTests(unittest.TestCase):
    def test_nested_window_choice_uses_inner_scores_and_excludes_controls(self):
        frame = pd.DataFrame({"phase_7_partition": np.repeat(bank.FOLDS, 3)})
        arms, selection = {}, []
        for width in data.WINDOWS:
            for arm in study.specifications("common",width):
                name = f"{width}_{arm}"
                arms[name] = (np.full(9, width), np.zeros(9,dtype=bool))
                for i in range(3):
                    ap = 1. if arm.startswith("shuffle") else (
                        .5 if width == data.WINDOWS[i] and arm == "tree" else .1)
                    selection.append(dict(study=f"common_{width}", model=arm, inner_ap=ap, fold=str(i)))
        (scores, _), rows = evaluation.select_nested("common",frame,arms,selection)
        np.testing.assert_array_equal(scores, np.repeat(data.WINDOWS, 3))
        self.assertEqual([r["chosen"] for r in rows], [f"{w}_tree" for w in data.WINDOWS])

    def test_linear_path_matches_independent_ridge(self):
        rng = np.random.default_rng(9)
        x = rng.normal(size=(150,40))
        x[:,5] = 1
        y = rng.integers(0,2,100)
        train, valid = x[:100], x[100:]
        models = study.ridge_path(train, y, study.LAMBDAS)
        for model, penalty in zip(models, study.LAMBDAS):
            transform = StandardScaler().fit(train)
            ref = Ridge(alpha=len(y)*penalty, solver="cholesky").fit(transform.transform(train), y)
            np.testing.assert_allclose(study.predict(model, valid), ref.predict(transform.transform(valid)), atol=1e-10)

    def test_outer_labels_and_scores_cannot_select_lambda_or_cutoff(self):
        fold = np.repeat(["0","1","2"],4)
        y = np.tile([0,1],6)
        predictions = {k: (np.flatnonzero(fold != k), np.column_stack([1-y,y])[fold != k]) for k in "12"}
        decision = study.choose_inner(y,fold,"0",predictions,[1,10])
        self.assertEqual(decision["selected"], 10)
        self.assertEqual(decision["threshold"], 1.)
        y[:4] = 1-y[:4]
        for ids, matrix in predictions.values():
            matrix[ids < 4] = 100
        self.assertEqual(decision, study.choose_inner(y,fold,"0",predictions,[1,10]))

    def test_gap_is_nested_contiguous_and_leaves_original_intact(self):
        source = np.ones((8,365))
        starts = np.linspace(0,.99999,8)
        previous = np.zeros_like(source, dtype=bool)
        for length in study.GAPS:
            perturbed, locations = gaps.perturb(source,starts,length)
            self.assertTrue(np.isnan(perturbed)[previous].all())
            for row, start in zip(perturbed,locations):
                np.testing.assert_array_equal(np.flatnonzero(np.isnan(row)), np.arange(start,start+length))
            previous = np.isnan(perturbed)
        self.assertTrue((source==1).all())

    def test_paired_weights_agree_with_expansion_including_ties(self):
        rng = np.random.default_rng(83)
        y = rng.integers(0,2,580)
        scores = rng.integers(0,20,580).astype(float)
        flags = scores > 7
        ranked = metrics.Ranked(y, scores, flags)
        for _ in range(6):
            weights = rng.integers(0,4,len(y))
            ix = np.repeat(np.arange(len(y)),weights)
            expanded = metrics.measure(y[ix],scores[ix],flags[ix])
            np.testing.assert_allclose(ranked.draw(weights), [expanded[k] for k in metrics.FIELDS], atol=1e-12)

    def test_contrast_of_same_predictions_is_zero(self):
        y = np.arange(1000)%2
        s = np.arange(1000)/1000
        arms = {"365_fixed_72a":(s,s>.6), "365_combined":(s,s>.6)}
        points = {a: metrics.measure(y,*pred) for a,pred in arms.items()}
        rows = list(metrics.uncertainty(y,np.arange(1000)//3,arms,points,draws=8))
        diffs = [r for r in rows if r["reference"]]
        self.assertEqual(len(diffs),len(metrics.FIELDS))
        self.assertTrue(all(r["lo"] == r["hi"] == 0 for r in diffs))

    def test_hybrid_same_reference_parameters_and_channel_controls(self):
        self.assertEqual(study.TREE["params"]["n_estimators"], 800)
        self.assertEqual(study.TREE["params"]["num_leaves"], 15)
        spec = study.specifications("year",365)
        self.assertEqual(spec[study.FIXED], ("stats",))
        self.assertEqual(spec["tree"], spec["combined_stats"])
        self.assertEqual(spec["mask"], ("mask",))
        for s in data.SHUFFLES:
            self.assertEqual(spec[f"shuffle{s}_stats"][1:], spec["combined_stats"][1:])


if __name__ == "__main__":
    unittest.main()
