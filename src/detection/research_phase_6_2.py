"""Offline supervised comparison using the frozen Phase 6.1 inputs."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.detection.evaluation import find_optimal_f1_threshold
from src.detection.research_data import FEATURES, METADATA, SCHEMA_VERSION, file_hash
from src.detection.research_evaluation import metric_values


ROOT = Path(__file__).resolve().parents[2]
BASELINE = "isolation_forest"
SEED = 42
BUDGETS = (50, 100, 500)
REPLICATES = 500
LIMIT_SECONDS = 20 * 60
GRID = [step / 100 for step in range(10, 91)]
MODEL_SETTINGS = {
    "logistic_regression": dict(class_weight="balanced", max_iter=400, random_state=SEED),
    "random_forest": dict(n_estimators=100, max_depth=10, min_samples_leaf=12,
                          class_weight="balanced_subsample", n_jobs=1, random_state=SEED),
    "hist_gradient_boosting": dict(max_iter=100, max_depth=4, learning_rate=.1,
                                   l2_regularization=1., early_stopping=False,
                                   class_weight="balanced", random_state=SEED),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")


def align_cohort(features, manifest, scores, partitions):
    """Verify row identity, eligibility, grouping and labels across saved inputs."""
    manifest = manifest.set_index("consumer_id", verify_integrity=True).sort_index()
    features = features.set_index("consumer_id", verify_integrity=True).sort_index()
    scores = scores.set_index("consumer_id", verify_integrity=True).sort_index()
    keys = ["target_label", "history_group", "exclusion"]
    pd.testing.assert_frame_equal(features[keys], manifest[keys], check_dtype=False)
    eligible = manifest.exclusion.eq("")
    if set(manifest.loc[eligible, "partition"]) != set(partitions):
        raise ValueError("Unexpected eligible partitions")
    if not manifest.loc[~eligible, "partition"].eq("excluded").all():
        raise ValueError("Manifest eligibility disagrees with cache")
    truth = manifest.loc[eligible, ["partition", "target_label", "history_group"]]
    if truth.groupby("history_group").partition.nunique().gt(1).any():
        raise ValueError("Reading-history group crosses partitions")
    if not truth.target_label.isin([0, 1]).all():
        raise ValueError("Nonbinary eligible proxy label")
    pd.testing.assert_frame_equal(truth, scores[truth.columns], check_dtype=False)
    if not scores[BASELINE].between(0, 1).all():
        raise ValueError("Invalid baseline scores")
    return truth.join(features[list(FEATURES)]).join(scores[[BASELINE]]).reset_index()


def load_cohort(source, name, observation):
    cache = source / f"{name}_features.csv"
    sidecar = read_json(cache.with_suffix(".json"))
    provenance = sidecar["provenance"]
    if (provenance["schema"] != SCHEMA_VERSION or provenance["features"] != list(FEATURES)
            or provenance["observation"] != observation or sidecar["csv_sha256"] != file_hash(cache)):
        raise ValueError(f"Invalid Phase 6.1 cache provenance: {cache}")

    def read_csv(path):
        return pd.read_csv(path, dtype={"consumer_id": str}, keep_default_na=False,
                           na_values={"target_label": [""]})

    features = read_csv(cache)
    if tuple(features.columns) != (*METADATA, *FEATURES):
        raise ValueError(f"Unexpected cache columns: {cache}")
    primary = name == "primary"
    manifest = read_csv(source / ("primary_split.csv" if primary else "external_manifest.csv"))
    scores = read_csv(source / f"{name}_scores.csv")
    partitions = ("train", "validation", "holdout") if primary else ("external",)
    return align_cohort(features, manifest, scores, partitions)


def fit_models(train, deadline=float("inf")):
    """All fitted preprocessing, weights and estimator state come from train."""
    models = {
        "logistic_regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                             LogisticRegression(**MODEL_SETTINGS["logistic_regression"])),
        "random_forest": make_pipeline(SimpleImputer(strategy="median"),
                                       RandomForestClassifier(**MODEL_SETTINGS["random_forest"])),
        "hist_gradient_boosting": HistGradientBoostingClassifier(**MODEL_SETTINGS["hist_gradient_boosting"]),
    }
    features = train[list(FEATURES)]
    timings = {}
    for name, model in models.items():
        start = perf_counter()
        if start >= deadline:
            raise TimeoutError("20-minute experiment limit reached before model fit")
        model.fit(features, train.target_label)
        timings[name] = perf_counter() - start
        print(f"Fit {name} in {timings[name]:.2f}s", flush=True)
    return models, timings


def score(frame, models):
    output = frame[["consumer_id", "target_label", "history_group", "partition", BASELINE]].copy()
    timings = {}
    for name, model in models.items():
        start = perf_counter()
        output[name] = model.predict_proba(frame[list(FEATURES)])[:, 1]
        timings[name] = perf_counter() - start
    return output, timings


def select_candidate(validation, models):
    criteria = {}
    for name in models:
        threshold, f1 = find_optimal_f1_threshold(validation.target_label, validation[name], GRID)
        criteria[name] = dict(average_precision=average_precision_score(validation.target_label, validation[name]),
                              threshold=threshold, f1=f1)
    candidate = max(criteria, key=lambda name: criteria[name]["average_precision"])
    return candidate, criteria


def evaluate(frame, thresholds, seed, deadline, replicates=REPLICATES):
    frame = frame.sort_values("consumer_id")
    labels = frame.target_label.to_numpy(dtype=int)
    groups, inverse = np.unique(frame.history_group, return_inverse=True)
    scores = {name: frame[name].to_numpy() for name in thresholds}
    orders = {name: np.argsort(-values, kind="stable") for name, values in scores.items()}

    def metrics(weights):
        return {name: metric_values(labels, values, thresholds[name], BUDGETS, orders[name], weights)
                for name, values in scores.items()}

    observed = metrics(np.ones(len(frame), dtype=int))
    columns = list(observed[BASELINE])
    rng = np.random.default_rng(seed)
    sampled = {name: [] for name in scores}
    skipped = 0
    for _ in range(replicates):
        if perf_counter() >= deadline:
            raise TimeoutError("20-minute experiment limit reached during bootstrap")
        counts = np.bincount(rng.integers(len(groups), size=len(groups)), minlength=len(groups))
        weights = counts[inverse]
        if np.unique(labels[weights > 0]).size < 2:
            skipped += 1
            continue
        for name, values in metrics(weights).items():
            sampled[name].append(list(values.values()))
    if skipped == replicates:
        raise ValueError("Bootstrap produced no draws with both labels")

    def interval(draws):
        return dict(zip(columns, np.percentile(draws, [2.5, 97.5], axis=0).T.tolist()))

    baseline = np.array(sampled[BASELINE])
    return dict(consumers=len(frame), positives=int(labels.sum()), groups=len(groups),
                replicates=replicates, skipped=skipped, metrics=observed,
                ci95={name: interval(draws) for name, draws in sampled.items()},
                paired_delta_vs_isolation_forest_ci95={
                    name: interval(np.array(draws) - baseline)
                    for name, draws in sampled.items() if name != BASELINE
                })


def run(source, output):
    start = perf_counter()
    deadline = start + LIMIT_SECONDS
    started_utc = datetime.now(timezone.utc).isoformat()
    config = read_json(source / "config.json")
    expected = dict(days=365, min_valid_days=30, min_coverage=.5)
    if config["primary"] != dict(expected, cutoff="2016-10-31") or config["external"] != dict(expected, cutoff="2015-12-31"):
        raise ValueError("Phase 6.1 observation configuration changed")
    baseline_threshold = read_json(source / "frozen_thresholds.json")[BASELINE]["threshold"]
    primary = load_cohort(source, "primary", config["primary"])
    external = load_cohort(source, "external", config["external"])
    if set(primary.consumer_id) & set(external.consumer_id) or set(primary.history_group) & set(external.history_group):
        raise ValueError("Eligible primary and external cohorts overlap")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "config.json", {
        "started_utc": started_utc, "observations": {k: config[k] for k in ("primary", "external")},
        "feature_schema": SCHEMA_VERSION, "features": list(FEATURES), "seed": SEED,
        "models": MODEL_SETTINGS, "threshold_grid": GRID, "selection_metric": "validation_average_precision",
        "budgets": BUDGETS, "bootstrap_replicates": REPLICATES, "runtime_limit_seconds": LIMIT_SECONDS,
        "source_directory": str(source.relative_to(ROOT)),
        "source_sha256": {path.name: file_hash(path) for path in source.iterdir()
                          if path.suffix in (".csv", ".json")},
        "runner_sha256": file_hash(__file__),
        "versions": dict(python=platform.python_version(), sklearn=sklearn.__version__,
                         pandas=pd.__version__, numpy=np.__version__, joblib=joblib.__version__),
    })
    with threadpool_limits(limits=1):
        train = primary[primary.partition.eq("train")]
        models, fit_times = fit_models(train, deadline)
        validation, val_times = score(primary[primary.partition.eq("validation")], models)
        candidate, criteria = select_candidate(validation, models)
        thresholds = {BASELINE: baseline_threshold, **{name: row["threshold"] for name, row in criteria.items()}}
        write_json(output / "frozen_selection.json", {
            "candidate": candidate, "validation": criteria, "thresholds": thresholds,
            "isolation_forest_validation_ap": average_precision_score(validation.target_label, validation[BASELINE]),
        })
        validation.to_csv(output / "validation_scores.csv", index=False)
        for name, model in models.items():
            joblib.dump(model, output / f"{name}.joblib")
        print(f"Frozen validation selection: {candidate}", flush=True)
        results = {}
        inference = {"validation": val_times}
        for number, (cohort, frame) in enumerate((
                ("holdout", primary[primary.partition.eq("holdout")]), ("external", external))):
            if perf_counter() >= deadline:
                raise TimeoutError("20-minute experiment limit reached before evaluation")
            scored, inference[cohort] = score(frame, models)
            scored.to_csv(output / f"{cohort}_scores.csv", index=False)
            results[cohort] = evaluate(scored, thresholds, SEED + number, deadline)
            print(f"Evaluated {cohort}: {len(scored)} consumers", flush=True)
    results.update(training_seconds=fit_times, inference_seconds=inference,
                   total_seconds=perf_counter() - start, finished_utc=datetime.now(timezone.utc).isoformat())
    write_json(output / "results.json", results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase-6-2-supervised")
    args = parser.parse_args()
    if not re.fullmatch(r"phase-6-2-[A-Za-z0-9_-]+", args.run_id):
        parser.error("run ID must start with phase-6-2- and contain only letters, digits, hyphens or underscores")
    research = ROOT / "artifacts" / "ml-research"
    run(research / "phase-6-1-results", research / args.run_id)


if __name__ == "__main__":
    main()
