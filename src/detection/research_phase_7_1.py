"""Isolated SGCC feature ablations and CEEW development forecasts."""

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import Ridge
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.detection.evaluation import find_optimal_f1_threshold
from src.detection.research_data import FEATURES, file_hash, history_fingerprint
from src.detection.research_evaluation import metric_values
from src.detection.research_phase_6_2 import (
    BUDGETS, GRID, MODEL_SETTINGS, ROOT, SEED, read_json, write_json,
)
from src.detection.research_phase_6_3 import MODEL, OBSERVATION, load_development, window_mapping
from src.detection.research_phase_6_4c import (
    DISTRICTS, FORECAST_FEATURES, KEY, TARGET, TRACKS, audit_split, prepare,
)
from src.features.consumer_profiles import extract_consumer_profiles_from_matrix


MISSING = ("missing_reading_count", "missing_reading_ratio", "max_missing_streak",
           "valid_days_count", "usable_history_ratio")
WITHOUT_MISSING = tuple(feature for feature in FEATURES if feature not in MISSING)
CONSUMPTION = tuple(feature for feature in WITHOUT_MISSING if feature not in (
    "total_days", "zero_reading_count", "negative_reading_count", "outlier_count_high",
))
VIEWS = {"full": FEATURES, "consumption": CONSUMPTION, "missingness": MISSING,
         "normalized": CONSUMPTION, "without_missing": WITHOUT_MISSING}
BASELINE = "full_weighted"
REPLICATES = 300
NEAR_DAYS = 3
BUCKET_CAP = 128
LIMIT = 25 * 60


def check_time(deadline):
    if perf_counter() >= deadline:
        raise TimeoutError("Phase 7.1 elapsed limit reached")


def load_histories(raw, roster, deadline):
    calendar, mapped = window_mapping(pd.read_csv(raw, nrows=0).columns, OBSERVATION["cutoff"], 365)
    positions, dates = zip(*mapped)
    keys = roster.history_group.drop_duplicates().sort_values().tolist()
    representatives = roster.drop_duplicates("history_group").set_index("consumer_id").history_group
    index = {key: i for i, key in enumerate(keys)}
    values = np.full((len(keys), len(calendar)), np.nan)
    found = np.zeros(len(keys), dtype=bool)
    with pd.read_csv(raw, usecols=["CONS_NO", *dates], dtype={"CONS_NO": str}, chunksize=1000) as reader:
        for chunk in reader:
            check_time(deadline)
            ids = chunk.CONS_NO.str.strip().map(representatives)
            keep = ids.notna()
            rows = ids[keep].map(index).to_numpy(dtype=int)
            data = chunk.loc[keep, list(dates)].apply(pd.to_numeric, errors="coerce").to_numpy()
            values[np.ix_(rows, positions)] = np.where(np.isfinite(data), data, np.nan)
            found[rows] = True
    if not found.all() or any(history_fingerprint(row) != key for key, row in zip(keys, values)):
        raise ValueError("Raw histories differ from the frozen Phase 6.1 manifest")
    return calendar, keys, values


def near_components(keys, values, deadline):
    """Link histories differing at up to three slots, subject to the bucket cap."""
    parents = list(range(len(keys)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    # Four disjoint blocks guarantee a matching block for up to three differing slots.
    bits = values.view(np.uint64).copy()
    bits[np.isnan(values)] = np.uint64(0x7FF8000000000000)
    bits[values == 0] = 0
    oversized = Counter()
    edges = set()
    for block in np.array_split(np.arange(values.shape[1]), NEAR_DAYS + 1):
        buckets = defaultdict(list)
        for index, row in enumerate(bits[:, block]):
            buckets[row.tobytes()].append(index)
        for members in buckets.values():
            check_time(deadline)
            if len(members) > BUCKET_CAP:
                oversized["buckets"] += 1
                oversized["memberships"] += len(members)
                continue
            for offset, left in enumerate(members[:-1]):
                right = np.asarray(members[offset + 1:])
                close = right[np.count_nonzero(bits[right] != bits[left], axis=1) <= NEAR_DAYS]
                for neighbor in close:
                    edges.add((left, int(neighbor)))
                    first, second = sorted((root(left), root(int(neighbor))))
                    parents[second] = first
    mapping = {key: keys[root(index)] for index, key in enumerate(keys)}
    return mapping, {"matched_pairs": len(edges), "oversized_buckets": oversized["buckets"],
                     "skipped_bucket_memberships": oversized["memberships"]}


def make_manifest(roster, legacy, components):
    frame = roster.merge(legacy.rename(columns={"partition": "legacy_partition"}),
                         on="consumer_id", validate="one_to_one", how="left")
    if frame.legacy_partition.isna().any():
        raise ValueError("Missing legacy partition")
    frame["component"] = frame.history_group.map(components)
    holdout = frame.partition.eq("holdout") | frame.legacy_partition.eq("holdout")
    exact = frame.history_group.isin(frame.loc[holdout, "history_group"])
    linked = frame.component.isin(frame.loc[holdout, "component"])
    frame["phase_7_partition"] = np.select(
        [holdout, exact, linked, frame.exclusion.ne("")],
        ["designated_holdout", "exact_holdout_link", "near_holdout_link", "ineligible"],
        default="",
    )
    eligible = frame[frame.phase_7_partition.eq("")].sort_values("consumer_id")
    outer = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=SEED)
    inner_rows, confirm_rows = next(outer.split(eligible, eligible.target_label, eligible.component))
    inner = eligible.iloc[inner_rows]
    frame.loc[eligible.iloc[confirm_rows].index, "phase_7_partition"] = "confirmation"
    folds = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED + 1)
    for fold, (_, valid) in enumerate(folds.split(inner, inner.target_label, inner.component)):
        frame.loc[inner.iloc[valid].index, "phase_7_partition"] = f"fold_{fold}"
    development = frame.loc[~linked & frame.exclusion.eq("")]
    if development.groupby("component").phase_7_partition.nunique().gt(1).any():
        raise ValueError("Near-history component crossed development partitions")
    if development.groupby("phase_7_partition").target_label.nunique().ne(2).any():
        raise ValueError("A development partition lacks one proxy class")
    return frame


def normalized_profiles(frame, calendar, keys, values):
    groups = sorted(frame.history_group.unique())
    index = {key: i for i, key in enumerate(keys)}
    parts = []
    for start in range(0, len(groups), 1000):
        batch = groups[start:start + 1000]
        readings = values[[index[key] for key in batch]]
        # Positive, row-local scale; all-zero histories remain zero.
        scale = np.nanmean(np.abs(readings), axis=1)
        scaled = readings / np.where(scale > 0, scale, 1)[:, None]
        parts.append(extract_consumer_profiles_from_matrix(batch, scaled, dates=calendar.to_pydatetime()))
    profiles = pd.concat(parts).set_index("consumer_id")
    return profiles.loc[frame.history_group, list(CONSUMPTION)].set_axis(frame.index)


def fit_score(x, frame, train, evaluation, weighted):
    settings = {**MODEL_SETTINGS[MODEL], "class_weight": "balanced" if weighted else None}
    model = HistGradientBoostingClassifier(**settings)
    model.fit(x.loc[train], frame.loc[train, "target_label"])
    return model.predict_proba(x.loc[evaluation])[:, 1]


def metrics(frame, score, threshold, weights=None):
    y = frame.target_label.to_numpy(dtype=int)
    if weights is None:
        weights = np.ones(len(frame), dtype=int)
    values = metric_values(y, score, threshold, BUDGETS, np.argsort(-score, kind="stable"), weights)
    return {key: float(value) for key, value in values.items()}


def paired_intervals(frame, thresholds, reference, deadline):
    _, inverse = np.unique(frame.component, return_inverse=True)
    size = int(inverse.max()) + 1
    rng = np.random.default_rng(SEED)
    draws = defaultdict(list)
    y = frame.target_label.to_numpy(dtype=int)
    for _ in range(REPLICATES):
        check_time(deadline)
        weights = np.bincount(rng.integers(size, size=size), minlength=size)[inverse]
        if np.unique(y[weights > 0]).size < 2:
            continue
        sampled = {name: metrics(frame, frame[name].to_numpy(), cutoff, weights)
                   for name, cutoff in thresholds.items()}
        for name, point in sampled.items():
            draws[name].append([v - sampled[reference][key] for key, v in point.items()])
    fields = list(metrics(frame, frame[reference].to_numpy(), thresholds[reference]))
    return {name: {"draws": len(rows), "delta_ci95": dict(zip(
        fields, np.percentile(rows, [2.5, 97.5], axis=0).T.tolist()))}
            for name, rows in draws.items()}


def slice_metrics(frame, score, cutoff, scale_cutoff):
    masks = {
        "missing_streak_lt_30": frame.max_missing_streak.lt(30),
        "missing_streak_ge_30": frame.max_missing_streak.ge(30),
        "scale_below_train_p90": frame.mean_consumption.lt(scale_cutoff),
        "scale_at_or_above_train_p90": frame.mean_consumption.ge(scale_cutoff),
        "zero_streak_lt_30": frame.max_zero_streak.lt(30),
        "zero_streak_ge_30": frame.max_zero_streak.ge(30),
        "all_observed_zero": frame.zero_reading_count.eq(frame.valid_days_count),
    }
    result = {}
    for name, mask in masks.items():
        subset = frame.loc[mask]
        result[name] = {"n": len(subset), "positives": int(subset.target_label.sum())}
        if subset.target_label.nunique() == 2:
            result[name].update(metrics(subset, score[mask], cutoff))
    return result


def sgcc(output, raw, base, frozen, deadline):
    historical, reference, _, selection, provenance = load_development(base, frozen)
    if file_hash(raw) != provenance["raw_sha256"]:
        raise ValueError("SGCC source checksum changed")
    roster = pd.read_csv(base / "primary_split.csv", dtype={"consumer_id": str}, keep_default_na=False)
    roster["target_label"] = pd.to_numeric(roster.target_label, errors="coerce")
    legacy = pd.read_csv(base / "historical_seed42_split.csv", dtype={"consumer_id": str},
                         usecols=["consumer_id", "partition"])
    calendar, keys, values = load_histories(raw, roster, deadline)
    components, exposure = near_components(keys, values, deadline)
    manifest = make_manifest(roster, legacy, components)
    split = output / "sgcc_frozen_manifest.csv"
    manifest.to_csv(split, index=False)
    split_hash = file_hash(split)
    group_sizes = manifest.groupby("component").history_group.nunique()
    exposure.update({
        "legacy_research_overlap": pd.crosstab(manifest.legacy_partition, manifest.partition).to_dict(),
        "partitions": manifest.groupby("phase_7_partition").size().to_dict(),
        "development_labels": manifest[manifest.phase_7_partition.str.match("fold_|confirmation")]
        .groupby("phase_7_partition").target_label.agg(["count", "sum"]).to_dict("index"),
        "near_components": int(group_sizes.gt(1).sum()),
        "exact_conflicting_groups": int(manifest.groupby("history_group").target_label.nunique().gt(1).sum()),
        "component_conflicting_groups": int(manifest.groupby("component").target_label.nunique().gt(1).sum()),
        "split_sha256": split_hash,
    })
    write_json(output / "sgcc_exposure.json", exposure)

    original_val = historical.partition.eq("validation")
    replay = fit_score(historical[list(FEATURES)], historical, ~original_val, original_val, True)
    original = historical[original_val].copy()
    original["score"] = replay
    historical_threshold, _ = find_optimal_f1_threshold(original.target_label, original.score, GRID)
    replay_delta = float(np.max(np.abs(replay - reference.reindex(original.index))))
    if replay_delta > 1e-10 or historical_threshold != selection["thresholds"][MODEL]:
        raise ValueError("Historical validation replay differs from Phase 6.2")
    original[["target_label", "history_group", "score"]].to_csv(output / "sgcc_historical_replay.csv")

    columns = ["consumer_id", "phase_7_partition", "component"]
    data = historical.join(manifest.set_index("consumer_id")[columns[1:]], how="inner")
    inner = data[data.phase_7_partition.str.startswith("fold_")].copy()
    normalized = normalized_profiles(inner, calendar, keys, values)
    scores = inner.reset_index()[["consumer_id", "target_label", "history_group",
                                 "component", "phase_7_partition"]].set_index(inner.index)
    thresholds = {}
    summaries = {}
    scale_cutoff = float(inner.mean_consumption.quantile(.90))
    singleton = inner.component.map(group_sizes).eq(1)
    for view, columns in VIEWS.items():
        x = normalized if view == "normalized" else inner[list(columns)]
        for weighted in (True, False):
            name = f"{view}_{'weighted' if weighted else 'unweighted'}"
            prediction = pd.Series(index=inner.index, dtype=float)
            for fold in range(3):
                check_time(deadline)
                valid = inner.phase_7_partition.eq(f"fold_{fold}")
                prediction.loc[valid] = fit_score(x, inner, ~valid, valid, weighted)
            scores[name] = prediction
            cutoff, _ = find_optimal_f1_threshold(inner.target_label, prediction, GRID)
            thresholds[name] = cutoff
            summaries[name] = {
                "threshold": cutoff,
                "pooled": metrics(inner, prediction.to_numpy(), cutoff),
                "folds_at_pooled_threshold": {
                    fold: metrics(inner.loc[idx], prediction.loc[idx].to_numpy(), cutoff)
                    for fold, idx in inner.groupby("phase_7_partition").groups.items()},
                "slices": slice_metrics(inner, prediction.to_numpy(), cutoff, scale_cutoff),
                "exclude_near_components": metrics(inner[singleton], prediction[singleton].to_numpy(), cutoff),
            }
            print(f"{name}: OOF AP {summaries[name]['pooled']['average_precision']:.6f}", flush=True)
    winner = max(summaries, key=lambda model: summaries[model]["pooled"]["average_precision"])
    decisions = {"winner": winner, "baseline": BASELINE, "thresholds": thresholds,
                 "scale_cutoff": scale_cutoff, "split_sha256": split_hash}
    write_json(output / "sgcc_frozen_decisions.json", decisions)
    scores.to_csv(output / "sgcc_inner_predictions.csv", index=False)
    intervals = paired_intervals(scores, thresholds, BASELINE, deadline)
    if file_hash(split) != split_hash:
        raise ValueError("Frozen split changed before confirmation")

    confirm = data[data.phase_7_partition.eq("confirmation")].copy()
    confirmation = confirm.reset_index()[["consumer_id", "target_label", "history_group", "component"]]
    for name in dict.fromkeys((BASELINE, winner)):
        check_time(deadline)
        view, weight = name.rsplit("_", 1)
        if view == "normalized":
            x = pd.concat([normalized, normalized_profiles(confirm, calendar, keys, values)])
        else:
            x = data[list(VIEWS[view])]
        confirmation[name] = fit_score(x, data, inner.index, confirm.index, weight == "weighted")
    confirmation.to_csv(output / "sgcc_confirmation_predictions.csv", index=False)
    confirmed = {name: {"metrics": metrics(confirm, confirmation[name].to_numpy(), thresholds[name]),
                        "slices": slice_metrics(confirm, confirmation[name].to_numpy(), thresholds[name],
                                                scale_cutoff)}
                 for name in dict.fromkeys((BASELINE, winner))}
    return {"historical_replay": {"max_score_delta": replay_delta, "threshold": historical_threshold,
                                  "metrics": metrics(original, replay, historical_threshold)},
            "exposure": exposure, "decisions": decisions, "inner": summaries,
            "inner_paired_uncertainty": intervals, "confirmation": confirmed,
            "confirmation_paired_uncertainty": paired_intervals(
                confirmation, {name: thresholds[name] for name in confirmed}, BASELINE, deadline)}


def ceew_predictions(train, validation):
    columns = FORECAST_FEATURES
    fit_rows = train[train.eligible_forecast]
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=10.))
    ridge.fit(fit_rows[columns], fit_rows[TARGET])
    result = validation[KEY + [TARGET]].copy()
    result["persistence"] = validation.previous_day
    result["ridge"] = np.nan
    ready = validation.eligible_forecast
    result.loc[ready, "ridge"] = np.maximum(0, ridge.predict(validation.loc[ready, columns]))
    result["persistence_fallback"] = validation.previous_day.combine_first(
        validation.previous_week).combine_first(validation.prior_energy_median)
    result["ridge_fallback"] = result.ridge.combine_first(result.persistence_fallback)
    return result


def forecast_metrics(frame, method, denominator):
    scored = frame.dropna(subset=[method])
    error = scored[method] - scored[TARGET]
    return {"scored": len(scored), "denominator": denominator, "coverage": len(scored) / denominator,
            "mae": float(error.abs().mean()), "rmse": float(math.sqrt(error.pow(2).mean())),
            "macro_meter_mae": float(error.abs().groupby(scored.meter).mean().mean()),
            "signed_prediction_error": float(error.mean()), "meters": int(scored.meter.nunique())}


def ceew(base, output):
    results = {}
    methods = ("ridge", "persistence", "persistence_fallback", "ridge_fallback")
    for district in DISTRICTS:
        manifest = pd.read_csv(base / f"{district}_splits.csv", parse_dates=["date"])
        features = pd.read_csv(base / f"{district}_features.csv", parse_dates=["date"])
        audited = audit_split(features, manifest)
        development = audited[audited.chronological.isin(["train", "validation"])]
        prepared = prepare(development)
        development[KEY + list(TRACKS)].to_csv(output / f"ceew_{district}_development_manifest.csv", index=False)
        for track in TRACKS:
            train = prepared[prepared[track].eq("train")]
            period = prepared[prepared[track].eq("validation")]
            validation = period[period.eligible_target]
            prediction = ceew_predictions(train, validation)
            common = prediction.dropna(subset=list(methods))
            name = f"{district}_{track}"
            prediction.to_csv(output / f"ceew_{name}_predictions.csv", index=False)
            results[name] = {
                "complete_targets": len(validation), "validation_meter_days": len(period),
                "available": {method: forecast_metrics(prediction, method, len(validation))
                              for method in methods},
                "common": {method: forecast_metrics(common, method, len(common)) for method in methods},
            }
    return results


def run(output):
    started = perf_counter()
    studies = ROOT / "artifacts/ml-research"
    base = studies / "phase-6-1-results"
    frozen = studies / "phase-6-2-supervised"
    ceew_base = studies / "phase-6-4b-preprocessing"
    raw = ROOT / "data/raw" / read_json(base / "primary_features.json")["provenance"]["raw_file"]
    output.mkdir(parents=True, exist_ok=False)
    inputs = [base / name for name in ("primary_features.csv", "primary_features.json",
                                       "primary_split.csv", "historical_seed42_split.csv")]
    inputs += [frozen / name for name in ("config.json", "frozen_selection.json", "validation_scores.csv")]
    inputs += [ceew_base / f"{district}_{suffix}.csv" for district in DISTRICTS
               for suffix in ("features", "splits")]
    hashes = {str(path.relative_to(ROOT)): file_hash(path) for path in [*inputs, raw]}
    write_json(output / "config.json", {
        "seed": SEED, "inner_seed": SEED + 1, "views": VIEWS, "model": MODEL_SETTINGS[MODEL],
        "versions": {"numpy": np.__version__, "pandas": pd.__version__, "sklearn": sklearn.__version__},
        "input_sha256": hashes, "runner_sha256": file_hash(__file__),
        "threshold": "maximum pooled inner OOF F1 on 0.10–0.90 by 0.01; lowest cutoff wins ties",
        "selection": "pooled inner OOF AP; VIEWS order and weighted first break ties",
        "ranking": "descending score, ascending consumer ID", "budgets": BUDGETS,
        "confirmation": "first of four seeded stratified component folds; only baseline and frozen winner",
        "bootstrap": {"replicates": REPLICATES, "unit": "exact and detected near-history component"},
        "near_duplicate": {"max_changed_slots": NEAR_DAYS, "bucket_cap": BUCKET_CAP,
                           "rule": "four positional exact-match blocks; no tolerance on numeric values"},
        "normalized": "divide raw history by its observed mean absolute load, then re-extract consumption view",
        "ceew": "Phase 6.4B train/validation only; forecast fallback order day, week, prior 14-day median",
        "thread_limit": 1, "elapsed_limit_seconds": LIMIT,
    })
    with threadpool_limits(limits=1):
        c = ceew(ceew_base, output)
        write_json(output / "ceew_results.json", c)
        s = sgcc(output, raw, base, frozen, started + LIMIT)
    check_time(started + LIMIT)
    if any(file_hash(ROOT / path) != digest for path, digest in hashes.items()):
        raise ValueError("Input changed during run")
    write_json(output / "results.json", {"sgcc": s, "ceew": c, "elapsed_seconds": perf_counter() - started})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    options = parser.parse_args()
    if not options.run_id or not all(char.isascii() and (char.isalnum() or char in "-_")
                                      for char in options.run_id):
        parser.error("Run ID must contain only ASCII letters, digits, hyphens or underscores")
    run(ROOT / "artifacts/ml-research" / options.run_id)
