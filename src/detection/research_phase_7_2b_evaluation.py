"""Score saved SGCC nested predictions and fixed equal-weight combinations."""
import argparse
from importlib.metadata import version
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve
from threadpoolctl import threadpool_limits

from src.detection.research_phase_7_2a import matched_recall, metrics
from src.detection import research_phase_7_2b as search
from src.detection.research_phase_7_2b_audit import audit_studies, profile_collisions, read_trial

FAMILIES = ("hgb", *search.TRIALS)
METHODS = (*FAMILIES, "probability", "rank", "inner_choice", "fixed_72a")
REFERENCES = {"hgb": search.BASELINE, "lgb": "lgb_full_leaves",
              "xgb": "xgb_full_shallow", "cat": "cat_full_leaves"}
FIELDS = ("average_precision", "roc_auc", "precision_at_100", "precision_at_500",
          "precision", "recall", "f1", "false_positive_rate")


def train_percentile(reference, values):
    """Empirical mid-CDF fitted only on inner cross-fitted scores."""
    ordered = np.sort(reference)
    return (np.searchsorted(ordered, values, side="left") +
            np.searchsorted(ordered, values, side="right")) / (2 * len(ordered))


def combine(reference, scores):
    out = {family: scores[family] for family in FAMILIES}
    out["probability"] = np.mean(list(out.values()), axis=0)
    out["rank"] = np.mean([train_percentile(reference[f], scores[f]) for f in FAMILIES], axis=0)
    return out


def select_family(y_inner, inner):
    """A separate, prespecified evaluation of picking one family inside each outer fold."""
    return max(FAMILIES, key=lambda name: average_precision_score(y_inner, inner[name]))


def cutoff(y, scores):
    """Maximize inner OOF F1 over distinct scores. Choose the lowest threshold on ties."""
    precision, recall, thresholds = precision_recall_curve(y, scores)
    denom = precision + recall
    f1 = np.divide(2 * precision * recall, denom, out=np.zeros_like(denom), where=denom > 0)
    return float(thresholds[np.argmax(f1[:-1])])


def counts(y, decisions, weights=None):
    weights = np.ones(len(y), dtype=int) if weights is None else weights
    tp = int(weights[(y == 1) & decisions].sum())
    fp = int(weights[(y == 0) & decisions].sum())
    fn = int(weights[(y == 1) & ~decisions].sum())
    tn = int(weights[(y == 0) & ~decisions].sum())
    return dict(true_positives=tp, false_positives=fp, false_negatives=fn, true_negatives=tn,
                precision=tp / max(1, tp + fp), recall=tp / max(1, tp + fn),
                f1=2 * tp / max(1, 2 * tp + fp + fn), false_positive_rate=fp / max(1, fp + tn))


def subgroups(x, p90):
    return {"high_load": x.mean_consumption.to_numpy() >= p90,
            "other_load": x.mean_consumption.to_numpy() < p90,
            "long_gap": x.max_missing_streak.to_numpy() >= 30,
            "short_gap": x.max_missing_streak.to_numpy() < 30,
            "low_coverage": x.usable_history_ratio.to_numpy() < .75,
            "high_coverage": x.usable_history_ratio.to_numpy() >= .75,
            "long_zero": x.max_zero_streak.to_numpy() >= 30,
            "short_zero": x.max_zero_streak.to_numpy() < 30,
            "observed_zero_only": (x.zero_reading_count == x.valid_days_count).to_numpy()}


def assess(y, scores, decisions, groups):
    result = {}
    for name, values in scores.items():
        flags = decisions[name]
        point = metrics(y, values, .5)
        point.update(counts(y, flags))
        point["slices"] = {key: counts(y[mask], flags[mask]) for key, mask in groups.items()}
        point["matched_recall"] = matched_recall(y, values, [.2, .35, .5])
        result[name] = point
    return result


def top_mask(scores, k):
    selected = np.zeros(len(scores), dtype=bool)
    selected[np.argsort(-scores, kind="stable")[:k]] = True
    return selected


def remove_weight(scores, weight):
    """Diagnostic inverse of the population weighted-log-loss odds multiplier."""
    return scores / (scores + weight * (1. - scores))


def scale_diagnostic(y, scores, fold_ids, policies):
    """Explore score comparability across outer folds. Never select or refit a model here."""
    adjusted = {}
    for family in FAMILIES:
        weights = np.array([policies[key]["models"][family]["params"].get("scale_pos_weight", 1.)
                            for key in search.FOLDS])
        by_row = np.select([fold_ids == key for key in search.FOLDS], weights, default=np.nan)
        adjusted[family] = remove_weight(scores[family], by_row)
    adjusted["probability"] = np.mean(list(adjusted.values()), axis=0)

    def describe(pred):
        point = metrics(y, pred, .5)
        top = top_mask(pred, 100)
        return dict(average_precision=point["average_precision"], roc_auc=point["roc_auc"],
                    precision_at_100=point["precision_at_100"], precision_at_500=point["precision_at_500"],
                    top100_by_fold=[int(top[fold_ids == key].sum()) for key in search.FOLDS],
                    median_by_fold=[float(np.median(pred[fold_ids == key])) for key in search.FOLDS])

    return {name: {"raw": describe(scores[name]), "inverse_weight": describe(pred)}
            for name, pred in adjusted.items()}


def overlap(y, a, b):
    return {"shared": int((a & b).sum()), "both_tp": int((a & b & (y == 1)).sum()),
            "both_fp": int((a & b & (y == 0)).sum()), "both_fn": int((~a & ~b & (y == 1)).sum()),
            "left_only_tp": int((a & ~b & (y == 1)).sum()), "right_only_tp": int((~a & b & (y == 1)).sum()),
            "left_only_fp": int((a & ~b & (y == 0)).sum()), "right_only_fp": int((~a & b & (y == 0)).sum())}


def complementary(y, scores, flags):
    frame = pd.DataFrame(scores)
    result = {method: frame.corr(method=method).to_dict() for method in ("pearson", "spearman")}
    for left, right in combinations(scores, 2):
        pair = {"threshold": overlap(y, flags[left], flags[right])}
        for k in (100, 500):
            pair[str(k)] = overlap(y, top_mask(scores[left], k), top_mask(scores[right], k))
        result[f"{left}_vs_{right}"] = pair
    for key in ("threshold", 100, 500):
        votes = np.sum([flags[f] if key == "threshold" else top_mask(scores[f], key)
                        for f in FAMILIES], axis=0)
        result[f"votes_{key}"] = {
            str(i): dict(positives=int(((votes == i) & (y == 1)).sum()),
                         negatives=int(((votes == i) & (y == 0)).sum()))
            for i in range(len(FAMILIES) + 1)
        }
    return result


def intervals(y, scores, flags, component, replicates=300):
    """Paired component bootstrap conditional on the fitted nested models and cutoffs."""
    codes, unique = pd.factorize(component)
    size = len(unique)
    rng = np.random.default_rng(search.SEED)
    samples = {name: [] for name in scores}
    for _ in range(replicates):
        weights = np.bincount(rng.integers(size, size=size), minlength=size)[codes]
        if np.unique(y[weights > 0]).size != 2:
            continue
        for name, values in scores.items():
            point = metrics(y, values, .5, weights)
            point.update(counts(y, flags[name], weights))
            samples[name].append([point[field] for field in FIELDS])

    def bounds(draws):
        return dict(zip(FIELDS, np.percentile(draws, [2.5, 97.5], axis=0).T.tolist()))

    return {name: dict(draws=len(draws), ci95=bounds(draws),
                       delta_hgb=bounds(np.subtract(draws, samples["hgb"])),
                       delta_72a=bounds(np.subtract(draws, samples["fixed_72a"])))
            for name, draws in samples.items()}


def load_scope(out, scope, frame, x, reference):
    """Require disjoint selection/test indices and verify the saved predictions and model."""
    splits = search.partitions(frame, scope)
    pool = np.concatenate([valid for _, _, valid in splits])
    test = np.flatnonzero(frame.phase_7_partition.to_numpy() == scope)
    y = frame.target_label.to_numpy()
    inner, outer, selected, parity = {}, {}, {}, {}
    for family in FAMILIES:
        folder = out / f"{family}_{scope}"
        info = search.read(folder / "complete.json")
        for filename, key in (("model.joblib", "model_hash"), ("scores.npz", "scores_hash")):
            if search.digest(folder / filename) != info[key]:
                raise ValueError(f"{folder} artifact mismatch")
        if info["family"] != family or info["scope"] != scope:
            raise ValueError("Mismatched refit scope")
        with np.load(folder / "scores.npz") as saved:
            np.testing.assert_array_equal(saved["pool"], pool)
            np.testing.assert_array_equal(saved["test"], test)
            inner[family] = saved["inner"]
            outer[family] = saved["outer"]
        checkpoint, _, _ = read_trial(folder / f"trial_{info['trial']}.npz", info["params"], splits, y)
        np.testing.assert_array_equal(inner[family], checkpoint)
        np.testing.assert_allclose(average_precision_score(y[pool], inner[family]), info["inner_ap"],
                                   rtol=0, atol=1e-12)
        # Replay the prior family winners. Only the fixed LightGBM comparator needs
        # an inner threshold. The other warm starts are checked on development only.
        if family == "lgb" or not len(test):
            baseline = checkpoint
            if family != "hgb":
                start = search.warm_starts(family, "development")[0]
                warm = next(t for t in search.read(folder / "history.json")
                            if t["state"] == "COMPLETE" and t["suggestions"] == start)
                baseline, _, _ = read_trial(folder / f"trial_{warm['number']}.npz", warm["model"], splits, y)
            if family == "lgb":
                inner["fixed_72a"] = baseline
            if not len(test):
                parity[family] = float(np.max(np.abs(baseline - reference[family][pool])))
                np.testing.assert_allclose(baseline, reference[family][pool], rtol=0, atol=1e-10)
        bundle = joblib.load(folder / "model.joblib")
        if list(x.columns) != bundle["features"] or info["params"] != bundle["params"]:
            raise ValueError("Unexpected model schema")
        check = test if len(test) else pool[:10]
        pred = search.predict(bundle["model"], x.iloc[check])
        if len(test):
            np.testing.assert_allclose(pred, outer[family], rtol=0, atol=1e-12)
        elif not np.isfinite(pred).all():
            raise ValueError("Nonfinite refit predictions")
        selected[family] = info

    choice = select_family(y[pool], inner)
    calibration = combine(inner, inner)
    calibration.update(inner_choice=inner[choice], fixed_72a=inner["fixed_72a"])
    thresholds = {name: cutoff(y[pool], values) for name, values in calibration.items()}
    policy = {"models": selected, "thresholds": thresholds, "inner_choice": choice,
              "p90": float(x.iloc[pool].mean_consumption.quantile(.9))}
    if len(test):
        combined = combine(inner, outer)
        combined.update(inner_choice=outer[choice], fixed_72a=reference["lgb"][test])
        return test, combined, policy
    policy["replay_max_abs_error"] = parity
    # Restore ascending consumer ID for deterministic budget ties on full-development OOF.
    ordered = np.argsort(pool)
    return pool[ordered], {name: s[ordered] for name, s in calibration.items()}, policy


def evaluate(out):
    frame, x, fingerprint = search.development()
    protocol = search.read(out / "protocol.json")
    if (protocol["profiles"] != fingerprint or protocol["runner"] != search.digest(Path(search.__file__))
            or protocol["columns"] != list(x.columns) or protocol["trials"] != search.TRIALS
            or protocol["sources"] != {p.name: h for p, h in search.INPUTS.items()}
            or any(version(package) != pinned for package, pinned in protocol["versions"].items())
            or search.read(out / "resources.json")["status"] != "complete"):
        raise ValueError("Study or development cohort incomplete or changed")
    studies = audit_studies(out, frame)
    previous = pd.read_csv(search.BENCHMARK, usecols=["consumer_id", *REFERENCES.values()],
                           dtype={"consumer_id": str}, float_precision="round_trip").sort_values("consumer_id")
    np.testing.assert_array_equal(frame.consumer_id, previous.consumer_id)
    reference = {name: previous[column].to_numpy() for name, column in REFERENCES.items()}
    y = frame.target_label.to_numpy()
    scores = {key: np.full(len(y), np.nan) for key in METHODS}
    flags = {key: np.zeros(len(y), dtype=bool) for key in METHODS}
    limits = np.zeros(len(y))
    folds, policies = {}, {}
    for scope in search.FOLDS:
        test, local, policy = load_scope(out, scope, frame, x, reference)
        policies[scope] = policy
        limits[test] = policy["p90"]
        choices = {key: pred >= policy["thresholds"][key] for key, pred in local.items()}
        folds[scope] = assess(y[test], local, choices, subgroups(x.iloc[test], policy["p90"]))
        for name in METHODS:
            scores[name][test] = local[name]
            flags[name][test] = choices[name]
    if not np.isfinite(list(scores.values())).all():
        raise ValueError("Missing nested scores")
    np.testing.assert_allclose(scores["hgb"], reference["hgb"], rtol=0, atol=1e-10)
    _, dev, policy = load_scope(out, "development", frame, x, reference)
    policies["development"] = policy
    dev_flags = {key: values >= policy["thresholds"][key] for key, values in dev.items()}
    results = dict(nested=assess(y, scores, flags, subgroups(x, limits)), folds=folds,
                   selection=assess(y, dev, dev_flags, subgroups(x, policy["p90"])),
                   complementary=complementary(y, scores, flags), components=int(frame.component.nunique()),
                   policies=policies, studies=studies, collisions=profile_collisions(frame, x),
                   code_hashes={p.name: search.digest(p) for p in (
                       Path(__file__), Path(search.__file__), Path(__file__).with_name("research_phase_7_2b_audit.py"),
                       Path(__file__).with_name("research_phase_7_2a.py"), Path(__file__).with_name("research_evaluation.py"))})
    results["macro"] = {name: {key: float(np.mean([fold[name][key] for fold in folds.values()]))
                                for key in FIELDS} for name in METHODS}
    results["scale_diagnostic"] = scale_diagnostic(y, scores, frame.phase_7_partition.to_numpy(), policies)
    results["intervals"] = intervals(y, scores, flags, frame.component)
    predictions = frame.copy()
    for name in METHODS:
        predictions[name] = scores[name]
        predictions[f"{name}_flag"] = flags[name]
        # Promote float32 probabilities before CSV formatting. Their shortest
        # float32 text can fall just below a threshold reloaded as float64.
        predictions[f"{name}_selection"] = dev[name].astype(np.float64)
        predictions[f"{name}_selection_flag"] = dev_flags[name]
    predictions.to_csv(out / "predictions.csv", index=False)
    restored = pd.read_csv(out / "predictions.csv", dtype={"consumer_id": str}, float_precision="round_trip")
    pd.testing.assert_frame_equal(restored, predictions, check_exact=True)
    pd.DataFrame(studies).to_csv(out / "study_summary.csv", index=False)
    comparisons, slices = [], []
    for cohort, points in {"nested": results["nested"], **folds, "selection": results["selection"]}.items():
        for name, point in points.items():
            row = {"evaluation": cohort, "method": name}
            comparisons.append({**row, **{k: v for k, v in point.items() if not isinstance(v, dict)}})
            for group, counts_by_group in point["slices"].items():
                slices.append({**row, "subgroup": group, **counts_by_group})
    pd.DataFrame(comparisons).to_csv(out / "comparison.csv", index=False)
    pd.DataFrame(slices).to_csv(out / "subgroups.csv", index=False)
    results["predictions_sha256"] = search.digest(out / "predictions.csv")
    search.save(out / "best_configurations.json", policies)
    search.save(out / "results.json", results)
    for name in METHODS:
        print(name, "nested", {k: round(results["nested"][name][k], 5) for k in FIELDS},
              "selection AP", round(results["selection"][name]["average_precision"], 5))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    with threadpool_limits(limits=1):
        evaluate(search.run_path(parser.parse_args().run_id))
