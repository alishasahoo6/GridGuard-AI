import unittest

from unittest.mock import patch

import numpy as np
import pandas as pd

from src.detection.research_phase_7_2a import candidates, fit, matched_recall, validate_manifest


class Phase72Tests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "consumer_id": list("abcdefg"),
            "history_group": list("abcdefg"),
            "component": list("abcdefg"),
            "phase_7_partition": ["fold_0", "fold_0", "fold_1", "fold_1",
                                  "fold_2", "fold_2", "confirmation"],
            "target_label": [0, 1, 0, 1, 0, 1, 1],
            "partition": ["train"] * 7,
            "legacy_partition": ["train"] * 7,
            "exclusion": [""] * 7,
        })

    def test_confirmation_excluded(self):
        self.assertEqual(len(validate_manifest(self.frame)), 6)

    def test_exact_history_cross_fold_rejected(self):
        self.frame.loc[2, "history_group"] = "a"
        with self.assertRaises(ValueError):
            validate_manifest(self.frame)

    def test_component_link_to_confirmation_rejected(self):
        self.frame.loc[6, "component"] = "a"
        with self.assertRaises(ValueError):
            validate_manifest(self.frame)

    def test_legacy_holdout_rejected(self):
        self.frame.loc[0, "legacy_partition"] = "holdout"
        with self.assertRaises(ValueError):
            validate_manifest(self.frame)

    def test_matched_recall_and_stable_ties(self):
        result = matched_recall(np.array([0, 1, 1, 0]), np.array([.9, .9, .8, .7]), [.5])
        self.assertEqual(result["0.5"]["inspections"], 2)
        self.assertEqual(result["0.5"]["fp"], 1)

    def test_prespecified_grid_covers_all_views_and_weighting(self):
        grid = candidates({"model": {"class_weight": "balanced"}})
        self.assertEqual(len(grid), 48)
        for family in ("xgb", "lgb", "cat"):
            for view in ("full", "consumption", "without_missing"):
                specs = [s for s in grid.values() if s["family"] == family and s["view"] == view]
                self.assertEqual(len(specs), 5)
                self.assertEqual({s["weight"] for s in specs}, {1., "balanced"})
        self.assertIsNone(grid["hgb_full_reference"]["params"]["class_weight"])

    @patch("src.detection.research_phase_7_2a.make_model")
    def test_fold_weights_and_observed_zero_are_preserved(self, factory):
        x = pd.DataFrame({"load": [0., np.nan, 2., 3.]})
        y = np.array([0, 0, 0, 1])
        fit({"weight": "balanced"}, x, y, 2)
        args, kwargs = factory.return_value.fit.call_args
        pd.testing.assert_frame_equal(args[0], x)
        np.testing.assert_array_equal(args[1], y)
        np.testing.assert_allclose(kwargs["sample_weight"], [2/3, 2/3, 2/3, 2])
        fit({"weight": 1.}, x, y, 2)
        self.assertIsNone(factory.return_value.fit.call_args.kwargs["sample_weight"])


if __name__ == "__main__":
    unittest.main()
