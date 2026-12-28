"""Phase 7.7 tests use synthetic histories, memberships, scores and proxies only."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

if importlib.util.find_spec("numba") is None:
    raise unittest.SkipTest("Isolated research environment required")

from src.detection import research_phase_7_7 as runner
from src.detection.research_phase_7_7 import audit, frozen, metrics


def fixture(n=600, width=365, cohort="confirmation"):
    ids = np.array([f"key{i:04d}" for i in range(n)])
    groups = ids[np.arange(n) // 2 * 2]
    return audit.Track(cohort, width, ids, groups, np.array([audit.route(cohort, g) for g in groups]),
                       np.ones((n, width)), audit.CALENDAR[-365:],
                       {"retained": n, "history_eligible": n})


def panel(y, width=365):
    p = np.where(y, .9, .1)
    reverse = 1. - p
    result = {}
    for case in runner.scenarios(width):
        for arm in frozen.MODELS:
            win = (arm == "clean" and case == "clean") or arm == "robust"
            scores = p if win else reverse
            result[f"{case}/{arm}"] = (scores, scores >= .5)
    return result


class BoundaryTests(unittest.TestCase):
    def test_default_is_blind(self):
        info = {"tracks": {}}
        with patch.object(frozen, "verify", return_value={"audit": info}), \
                patch.object(audit, "build", return_value=([], info)), \
                patch.object(runner, "run_final") as final, \
                patch.object(runner, "read_targets") as targets, \
                patch.object(frozen, "load_models") as load, redirect_stdout(io.StringIO()):
            runner.main([])
        final.assert_not_called()
        targets.assert_not_called()
        load.assert_not_called()

    def test_missing_or_stale_approval_stops_before_io(self):
        with patch.object(frozen, "verify") as verify, patch.object(runner, "read_targets") as targets:
            for argv in (["evaluate"], ["evaluate", "--approve-final", "stale", "--include-external"]):
                with self.assertRaises(PermissionError):
                    runner.main(argv)
        verify.assert_not_called()
        targets.assert_not_called()

    def test_repeated_launch_fails_before_access(self):
        with TemporaryDirectory() as tmp, patch.object(runner, "FINAL", Path(tmp)), \
                patch.object(runner, "read_targets") as targets:
            with self.assertRaises(FileExistsError):
                runner.run_final(runner.protocol_id(), False)
            targets.assert_not_called()

    def test_untrusted_lock_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.json"
            path.write_text("{}")
            with patch.object(frozen, "LOCK", path), self.assertRaises(ValueError):
                frozen.verify()

    def test_no_outcome_column_in_audit(self):
        for field in ["target_label", "missed", "score", "FLAG", "CHK_STATE"]:
            with self.assertRaises(ValueError):
                audit.metadata(None, ["consumer_id", field])

    def test_manifest_rejects_duplicate_ids(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "roster.csv"
            f.write_text("consumer_id,target_label\nA,ignored\nA,ignored\n")
            with self.assertRaises(ValueError):
                audit.metadata(f, ["consumer_id"])

    def test_target_lookup_by_id_only_and_invalid_proxy(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "roster.csv"
            text = "consumer_id,history_group,target_label,partition\nB,z,0.0,d\nE,q,?,e\nA,z,1,d\n"
            f.write_text(text)
            np.testing.assert_array_equal(runner.read_targets(f, ["A", "B"]), [1, 0])
            for ids in (["E"], ["A", "A"], ["Z"]):
                with self.assertRaises(ValueError):
                    runner.read_targets(f, ids)
            f.write_text(text + "A,x,0,d\n")
            with self.assertRaises(ValueError):
                runner.read_targets(f, ["A"])

    def test_roster_pin_detects_scope_or_id_drift(self):
        t = fixture(5)
        info = {"tracks": {t.name: {"roster": t.fingerprint(), "retained": len(t.ids)}}}
        runner.validate_tracks([t], info, {"audit": info})
        t.ids[0] = "other"
        with self.assertRaises(ValueError):
            runner.validate_tracks([t], info, {"audit": info})


class CohortTests(unittest.TestCase):
    def test_exact_half_per_block_no_padding(self):
        x = np.full((4, 1035), np.nan)
        x[:, -183:] = 0.
        x[:, 305:488] = 2.
        x[:, :153] = 1.
        x[1, -183] = np.nan
        x[2, 305] = np.nan
        x[3, 0] = np.nan
        masks = {w: k.tolist() for w, _, _, k in audit.eligibility(x)}
        self.assertEqual(masks[365], [True, False, True, True])
        self.assertEqual(masks[1035], [True, False, False, False])
        with self.assertRaises(ValueError):
            runner.scenarios(730)

    def test_transitive_links_include_missing_zero_and_four_mismatches(self):
        x = np.ones((4, 365))
        x[1, :3] = np.nan
        x[2, :6] = np.nan
        x[3, :4] = 0
        graph = audit.DisjointSet(range(4))
        audit.links(x, np.arange(4), np.arange(4), graph.merge)
        self.assertEqual(audit.group_ids(graph, 4).tolist(), [0, 0, 0, 3])

    def test_exclusions_are_component_wide(self):
        a = pd.DataFrame({"phase_7_partition": ["fold_2", "confirmation", "confirmation",
                                               "designated_holdout", "designated_holdout"]})
        train, overlap, external = audit.clearance(
            a, np.array([0, 0, 2, 2, 4]), np.array([4, 5, 5, 6]), np.array([0, 1, 0, 0], bool))
        self.assertEqual(train.tolist(), [True, True, False, False, False])
        self.assertEqual(overlap.tolist(), [False, False, True, True, False])
        self.assertEqual(external.tolist(), [True, True, True, False])

    def test_consistent_scope_and_gap_across_widths(self):
        a, b = fixture(12), fixture(12, 1035)
        np.testing.assert_array_equal(a.scopes, b.scopes)
        np.testing.assert_array_equal(a.scopes[::2], a.scopes[1::2])
        np.testing.assert_array_equal(runner.gap_fractions(a), runner.gap_fractions(b))
        b.ids = b.ids[::-1]
        np.testing.assert_array_equal(runner.gap_fractions(a), runner.gap_fractions(b)[::-1])

    def test_recent_and_early_deletions(self):
        raw = np.ones((2, 1035))
        raw[0, -365] = np.nan
        original = raw.copy()
        f = np.array([0., np.nextafter(1., 0.)])
        for case, expected in [("early90", [0, 580]), ("recent90", [670, 945])]:
            x, starts = runner.perturb(raw, case, f)
            self.assertEqual(starts.tolist(), expected)
            self.assertEqual(np.isnan(x[1]).sum(), 90)
            if case == "early90":
                np.testing.assert_array_equal(x[:, -365:], raw[:, -365:])
            else:
                self.assertEqual(np.isnan(x[0]).sum(), 90)
        np.testing.assert_array_equal(original, raw)
        with self.assertRaises(ValueError):
            runner.perturb(raw[:, -365:], "early90", f)

    def test_recompute_stats_after_deletions_preserving_observed_zero(self):
        x = np.zeros((1, 365))
        x[0, 3] = np.nan
        clean = frozen.profiles(x, audit.YEAR_2015)
        damaged, _ = runner.perturb(x, "recent30", np.array([0.]))
        changed = frozen.profiles(damaged, audit.YEAR_2015)
        self.assertEqual(clean.zero_reading_count.iloc[0], 364)
        self.assertEqual(changed.zero_reading_count.iloc[0], 335)
        self.assertEqual(changed.max_missing_streak.iloc[0], 30)


class PolicyTests(unittest.TestCase):
    def test_equal_weights_and_inclusive_thresholds(self):
        p = {"rocket": .5, "clean": {"threshold": .6}, "robust": {"threshold": .7}}
        x = np.array([.5])
        result = frozen.blend(x, x+.2, x+.3, p)
        self.assertTrue(result["rocket"][1][0])
        self.assertTrue(result["clean"][1][0])
        self.assertFalse(result["robust"][1][0])
        self.assertAlmostEqual(result["robust"][0][0], .65)
        with self.assertRaises(ValueError):
            frozen.blend(np.array([np.nan]), x, x, p)

    def test_synthetic_panel_covers_all_cases_and_does_not_load_targets(self):
        t = fixture(9, 1035)
        models = {s: (None, None, {"p90": 1.}) for s in audit.SCOPES}
        p = np.full(9, .5)
        mocked = {arm: (p, p >= .5) for arm in frozen.MODELS}
        with TemporaryDirectory() as tmp, patch.object(frozen, "score", return_value=mocked), \
                patch.object(runner, "read_targets") as reader:
            predictions, masks, support, checksum = runner.predict_panel(t, models, Path(tmp))
            self.assertEqual(len(predictions), 18)
            self.assertTrue(masks["high_load"].all())
            self.assertEqual(support["recent90"]["mean_removed"], 90)
            path = Path(tmp) / (t.name + ".npz")
            self.assertEqual(checksum, runner.digest(path))
            with np.load(path, allow_pickle=False) as z:
                np.testing.assert_array_equal(z["ids"], t.ids)
                self.assertNotIn("target_label", z.files)
            reader.assert_not_called()

    def test_bootstrap_comparisons_and_acceptance(self):
        t = fixture(width=1035)
        y = np.arange(600) % 2
        predictions = panel(y, 1035)
        masks = {"high_load": np.ones(len(y), bool)}
        support = dict.fromkeys(runner.scenarios(1035))
        r = metrics.evaluate(t, y, predictions, masks, support, draws=8)
        self.assertEqual(r["intervals"]["bounds"]["clean/clean"]["absolute"]["ap"], [1., 1.])
        self.assertEqual(r["metrics"]["clean/clean"]["p100"], 1.)
        self.assertEqual(r["metrics"]["clean/clean"]["p500"], .6)
        self.assertFalse(r["decision"]["checks"]["long_targets"])
        self.assertTrue(r["decision"]["checks"]["clean_ap"])
        self.assertEqual(r["decision"]["status"], "criteria unmet")
        json.dumps(r, allow_nan=False)
        t.cohort = "historical"
        r = metrics.evaluate(t, y, predictions, masks, support, draws=2)
        self.assertEqual(r["decision"]["status"], "descriptive only")

    def test_stable_ties_and_group_denominators(self):
        y = np.r_[np.ones(100, int), np.zeros(500, int)]
        d = np.zeros(600, bool)
        r = metrics.metrics.measure(y, np.zeros(600), d)
        self.assertAlmostEqual(r["ap"], 1/6)
        self.assertAlmostEqual(r["roc"], .5)
        self.assertEqual((r["p100"], r["p500"]), (1., .2))
        empty = metrics.group_counts(y, d, d)
        self.assertIsNone(empty["false_positive_rate"])
        self.assertIsNone(empty["recall"])
        self.assertIsNone(empty["precision"])

    def test_single_class_and_incomplete_or_unsorted_inputs(self):
        t = fixture()
        y = np.zeros(600, int)
        scores = panel(y)
        support = dict.fromkeys(runner.scenarios(365))
        self.assertEqual(metrics.evaluate(t, y, scores, {}, support)["decision"]["status"],
                         "insufficient evidence")
        with self.assertRaises(ValueError):
            metrics.evaluate(t, y, {}, {}, support)
        t.ids = t.ids[::-1]
        with self.assertRaises(ValueError):
            metrics.evaluate(t, y, scores, {}, support)
