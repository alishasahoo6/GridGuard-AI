import unittest

import numpy as np
import pandas as pd

from src.detection.research_phase_6_4c import FORECAST_FEATURES, TARGET
from src.detection.research_phase_7_1 import ceew_predictions, make_manifest, metrics, near_components


class Phase71Tests(unittest.TestCase):
    def test_near_matches_distinguish_absence_and_support_transitive_links(self):
        values = np.ones((4, 16))
        values[1, :3] = 0
        values[2, :3] = 0
        values[2, 8:11] = np.nan
        values[3, :4] = np.nan
        mapping, audit = near_components(list("abcd"), values, float("inf"))
        self.assertEqual(mapping, {"a": "a", "b": "a", "c": "a", "d": "d"})
        self.assertEqual(audit["matched_pairs"], 2)

    def test_manifest_quarantines_both_holdouts_and_links(self):
        ids = [str(i) for i in range(120)]
        roster = pd.DataFrame({"consumer_id": ids, "history_group": ids,
                               "partition": "train", "target_label": np.arange(120) % 2,
                               "exclusion": ""})
        roster.loc[0, "partition"] = "holdout"
        roster.loc[2, "history_group"] = "0"
        legacy = roster[["consumer_id", "partition"]].assign(partition="train")
        legacy.loc[1, "partition"] = "holdout"
        components = dict(zip(ids, ids))
        components.update({"3": "1", "6": "5"})
        result = make_manifest(roster, legacy, components)
        self.assertEqual(result.phase_7_partition.iloc[:4].tolist(), [
            "designated_holdout", "designated_holdout", "exact_holdout_link", "near_holdout_link"])
        self.assertEqual(result.phase_7_partition.iloc[5], result.phase_7_partition.iloc[6])
        self.assertEqual(set(result.phase_7_partition.iloc[4:]),
                         {"confirmation", "fold_0", "fold_1", "fold_2"})
        pd.testing.assert_frame_equal(result, make_manifest(roster, legacy, components))

    def test_rank_ties_follow_input_id_order(self):
        frame = pd.DataFrame({"target_label": [1] + [0] * 49 + [1]})
        result = metrics(frame, np.full(len(frame), .5), .5)
        self.assertEqual(result["recall_at_50"], .5)
        self.assertEqual(result["false_positives"], 49)

    def test_fallback_can_score_without_target_day_information(self):
        train = pd.DataFrame({column: [1., 2., 3.] for column in FORECAST_FEATURES})
        train[TARGET] = [1., 2., 3.]
        train["eligible_forecast"] = True
        valid = train.copy()
        valid["meter"], valid["date"] = "a", pd.date_range("2020-01-01", periods=3)
        valid.loc[:1, ["previous_day", "previous_week"]] = np.nan
        valid.loc[0, "previous_week"] = 7.
        valid.loc[:1, "eligible_forecast"] = False
        result = ceew_predictions(train, valid)
        self.assertEqual(result.ridge_fallback.iloc[:2].tolist(), [7., 2.])
        changed = ceew_predictions(train, valid.assign(**{TARGET: 999.}))
        pd.testing.assert_frame_equal(result.drop(columns=TARGET), changed.drop(columns=TARGET))
