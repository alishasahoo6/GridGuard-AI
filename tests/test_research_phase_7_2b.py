import importlib.util
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from src.detection import research_phase_7_2b as search
from src.detection import research_phase_7_2b_audit as audit
from src.detection import research_phase_7_2b_evaluation as evaluation


class NestedStudyTests(unittest.TestCase):
    def setUp(self):
        ids = list("abcdefghi")
        self.frame = pd.DataFrame({
            "consumer_id": ids, "target_label": [0, 1, 0] * 3,
            "phase_7_partition": np.repeat(search.FOLDS, 3),
            "history_group": ids, "component": list("aabddfghi"),
        })

    def test_only_development_records_parsed(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "store.csv"
            path.write_bytes(b"consumer_id,load,missing\r\na,0,0\r\nb,invalid,excluded,extra\r\nc,,1")
            rows, fingerprint = search.select_profiles(path, ["a", "c"])
            self.assertEqual(rows.consumer_id.tolist(), ["a", "c"])
            self.assertEqual(rows.load.tolist(), ["0", ""])
            self.assertEqual(rows.missing.tolist(), [0, 1])
            path.write_bytes(path.read_bytes().replace(b"invalid", b"other"))
            self.assertEqual(fingerprint, search.select_profiles(path, ["a", "c"])[1])

    def test_forbidden_or_contaminated_rosters(self):
        for column, value in (("component", "a"), ("history_group", "a"),
                              ("consumer_id", "a"), ("phase_7_partition", "confirmation")):
            with self.subTest(column=column):
                changed = self.frame.copy()
                changed.loc[5, column] = value
                with self.assertRaises(ValueError):
                    search.audit_groups(changed)

    def test_nested_train_and_validation_both_exclude_outer_components(self):
        search.audit_groups(self.frame)
        for outer in search.FOLDS:
            seen = []
            inside = set(self.frame.index[self.frame.phase_7_partition != outer])
            for _, train, valid in search.partitions(self.frame, outer):
                self.assertEqual(set(train) | set(valid), inside)
                self.assertFalse(set(self.frame.component.iloc[train]) & set(self.frame.component.iloc[valid]))
                seen.extend(valid)
            self.assertEqual(sorted(seen), sorted(inside))

    def test_rank_is_independent_of_other_outer_predictions(self):
        ref = {f: np.array([0., .2, .2, 1.]) for f in evaluation.FAMILIES}
        outer = {f: np.array([.2, .1]) for f in evaluation.FAMILIES}
        outer["cat"][1] = .9
        result = evaluation.combine(ref, outer)
        np.testing.assert_allclose(result["probability"], [.2, .3])
        np.testing.assert_allclose(result["rank"], [.5, .375])
        for predictions in outer.values():
            predictions[1] = 1.
        self.assertEqual(evaluation.combine(ref, outer)["rank"][0], .5)

    def test_threshold_and_pooled_flags_respect_fold_cutoffs(self):
        y = np.array([0, 1, 0, 1])
        score = np.array([.1, .2, .7, .8])
        self.assertEqual(evaluation.cutoff(y, score), .2)
        chosen = score >= np.array([.15, .15, .75, .75])
        point = evaluation.assess(y, {"single": score}, {"single": chosen}, {"all": y >= 0})["single"]
        self.assertEqual(point["f1"], f1_score(y, chosen))
        self.assertEqual(point["slices"]["all"]["false_positive_rate"], 0.)

    def test_error_overlap_separates_false_positives_from_recovered_positives(self):
        y = np.array([1, 1, 1, 0, 0])
        a = np.array([True, False, False, True, False])
        b = np.array([False, True, False, True, False])
        result = evaluation.overlap(y, a, b)
        for key in ("both_fp", "both_fn", "left_only_tp", "right_only_tp"):
            self.assertEqual(result[key], 1)

    def test_selection_uses_inner_ap_and_stable_tie_order(self):
        inner = {f: np.array([.8, .2, .1]) for f in evaluation.FAMILIES}
        y = np.array([0, 1, 0])
        self.assertEqual(evaluation.select_family(y, inner), "hgb")
        inner["cat"] = np.array([.48, .49, .47])
        self.assertEqual(evaluation.select_family(y, inner), "cat")

    def test_weight_sensitivity_check_preserves_within_fold_order(self):
        base = np.array([0., .05, .3, .95, 1.])
        weighted = 4 * base / (1 + 3 * base)
        np.testing.assert_allclose(evaluation.remove_weight(weighted, 4), base)
        np.testing.assert_array_equal(evaluation.remove_weight(base, 1), base)

    def test_fold_specific_load_limits_and_observed_zero(self):
        x = pd.DataFrame(dict(mean_consumption=[1, 1, 0], usable_history_ratio=[.75, .74, .8],
                              max_missing_streak=[29, 30, 0], max_zero_streak=[0, 31, 200],
                              valid_days_count=[200, 210, 200], zero_reading_count=[0, 32, 200]))
        masks = evaluation.subgroups(x, np.array([.9, 1.1, 2]))
        np.testing.assert_array_equal(masks["high_load"], [True, False, False])
        np.testing.assert_array_equal(masks["long_gap"], [False, True, False])
        np.testing.assert_array_equal(masks["low_coverage"], [False, True, False])
        np.testing.assert_array_equal(masks["observed_zero_only"], [False, False, True])

    def test_component_intervals_are_paired_and_use_saved_flags(self):
        y = self.frame.target_label.to_numpy()
        scores = {key: y.astype(float) for key in ("fixed_72a", "hgb", "rank")}
        flags = {key: y == 1 for key in scores}
        flags["rank"] = np.zeros(len(y), dtype=bool)
        result = evaluation.intervals(y, scores, flags, self.frame.component, replicates=10)
        self.assertEqual(result["rank"]["delta_hgb"]["average_precision"], [0., 0.])
        self.assertEqual(result["rank"]["delta_72a"]["recall"], [-1., -1.])

    def test_distinct_histories_with_identical_summaries_are_counted_once(self):
        x = pd.DataFrame({"x": [0, 0, 0, 1, 2, 3, 4, 5, 6]})
        frame = self.frame.copy()
        frame.loc[2, "history_group"] = "a"
        stats = audit.profile_collisions(frame, x)
        self.assertEqual(stats["shared_profiles"], 1)
        self.assertEqual(stats["shared_rows"], 3)
        self.assertEqual(stats["profiles"]["minimum_errors"], 1)
        self.assertEqual(stats["histories"]["minimum_errors"], 0)

    def test_equal_27_features_can_hide_weekly_recurrence(self):
        from src.features.consumer_profiles import extract_consumer_profiles_from_matrix
        days = pd.date_range(end="2016-10-31", periods=365)
        readings = np.ones((2, len(days)))
        readings[:, days == "2016-09-18"] = np.nan
        for row, dates in zip(readings, ([4, 11, 18, 25], [7, 10, 19, 22])):
            row[(days.month == 1) & days.day.isin(dates)] = 4
        profiles = extract_consumer_profiles_from_matrix(["a", "b"], readings, list(days))
        self.assertEqual(len(profiles.columns) - 1, 27)
        np.testing.assert_array_equal(profiles.iloc[0, 1:], profiles.iloc[1, 1:])
        peaks = readings == 4
        np.testing.assert_array_equal((peaks[:, 7:] & peaks[:, :-7]).sum(axis=1), [3, 0])

    def test_bad_trial_scores_rejected_before_comparison(self):
        splits = search.partitions(self.frame, "fold_0")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "trial.npz"
            search.checkpoint(path, config="{}", seconds=[1, 2], score_0=[.1, np.nan, .5],
                              score_1=[.1, .2, .3])
            with self.assertRaisesRegex(ValueError, "Invalid scores"):
                audit.read_trial(path, {}, splits, self.frame.target_label.to_numpy())

    def test_time_and_memory_reserves_stop_between_fits(self):
        with TemporaryDirectory() as folder:
            budget = search.Budget(Path(folder), 300)
            budget.memory = Mock(return_value=Mock(available=899 * 2**20))
            with self.assertRaises(search.Pause):
                budget.check()
            budget.memory = Mock(return_value=Mock(available=3 * 2**30))
            budget.record("saved")
            self.assertEqual(search.Budget(Path(folder), 300).prior, budget.info["elapsed"])
            with self.assertRaises(search.Pause):
                budget.check(reserve=301)

    @unittest.skipUnless(importlib.util.find_spec("optuna"), "requires the isolated Optuna environment")
    def test_warm_starts_include_unweighted_reference_settings(self):
        from optuna.trial import FixedTrial
        for family, expected in (("cat", {"iterations": 800, "max_leaves": 31, "min_data_in_leaf": 30}),
                                 ("xgb", {"max_depth": 3, "n_estimators": 350}),
                                 ("lgb", {"num_leaves": 15, "n_estimators": 800})):
            trial = FixedTrial(search.warm_starts(family, "development")[0])
            params = search.suggest(trial, family)
            self.assertEqual(params["scale_pos_weight"], 1.)
            for key in expected:
                self.assertEqual(params[key], expected[key])

    @unittest.skipUnless(importlib.util.find_spec("optuna"), "requires the isolated Optuna environment")
    @patch.object(search, "TRIALS", {"lgb": 2})
    @patch.object(search, "predict", side_effect=lambda model, x: np.array([.1, .8, .2]))
    @patch.object(search, "train")
    def test_interrupted_study_resumes_from_saved_fold(self, train, predict):
        import optuna
        budget = Mock(info={"elapsed": 0.})
        budget.check.side_effect = [None, None, search.Pause()]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "lgb_fold_0"
            path.mkdir()
            storage = optuna.storages.RDBStorage(f"sqlite:///{path.as_posix()}/study.sqlite3")
            try:
                splits = search.partitions(self.frame, "fold_0")
                y = self.frame.target_label.to_numpy()
                args = (storage, path, "lgb", "fold_0", splits, self.frame[["consumer_id"]], y, budget)
                with self.assertRaises(search.Pause):
                    search.optimize(*args)
                self.assertEqual(train.call_count, 1)
                budget.check.side_effect = None
                params, winner = search.optimize(*args)
                self.assertEqual(winner, 0)
                self.assertEqual(train.call_count, 4)
                self.assertEqual(predict.call_count, 4)
                self.assertEqual(len(search.read(path / "history.json")), 2)
                search.optimize(*args)
                self.assertEqual(train.call_count, 4)
                info = dict(family="lgb", scope="fold_0", trial=winner, params=params, inner_ap=1.)
                search.save(path / "complete.json", info)
                with closing(sqlite3.connect(path / "study.sqlite3")) as db:
                    summary = audit.audit_study(db, path, "lgb", "fold_0", splits, y)
                    self.assertEqual(summary["inner_fits"], 4)
                    history = search.read(path / "history.json")
                    history[0]["ap"] = .6
                    search.save(path / "history.json", history)
                    with self.assertRaisesRegex(ValueError, "disagrees with SQLite"):
                        audit.audit_study(db, path, "lgb", "fold_0", splits, y)
            finally:
                storage.remove_session()
                storage.engine.dispose()


if __name__ == "__main__":
    unittest.main()
