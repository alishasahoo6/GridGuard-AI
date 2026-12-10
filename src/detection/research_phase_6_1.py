"""Run the controlled baseline experiment without writing to app artifact paths."""

import argparse
from dataclasses import asdict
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

from src.detection.evaluation import create_consumer_level_split, find_optimal_f1_threshold
from src.detection.isolation_forest import IsolationForestDetector
from src.detection.research_data import FEATURES, Observation, file_hash, group_partitions, load_profiles
from src.detection.research_evaluation import compare_models
from src.detection.statistical_detector import StatisticalAnomalyDetector


ROOT = Path(__file__).resolve().parents[2]
SEED = 42
BUDGETS = (50, 100, 250)
BOOTSTRAPS = 500
THRESHOLDS = [step / 100 for step in range(10, 91)]
BASELINE = dict(weight_drop=.35, weight_zero_streak=.25, weight_volatility=.20,
                weight_missing=.10, weight_negative=.10, min_history_days=30)
FOREST = dict(n_estimators=100, max_samples="auto", contamination=.085, random_state=SEED)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def save_historical_manifest(processed, output):
    source = processed / "features_dataset_a.csv"
    old = pd.read_csv(source, dtype={"consumer_id": str})
    labels = old.set_index("consumer_id")["target_label"]
    train, val, test, *_ = create_consumer_level_split(old, labels, random_state=SEED)
    rankings = pd.read_csv(processed / "consumer_anomaly_rankings.csv", dtype={"consumer_id": str})
    if set(test.index) != set(rankings.consumer_id):
        raise ValueError("Reconstructed historical test cohort differs from saved rankings")
    historical = pd.concat(
        [part[["consumer_id", "target_label"]].assign(partition=name)
         for part, name in [(train, "train"), (val, "validation"), (test, "holdout")]],
        ignore_index=True,
    )
    historical.to_csv(output / "historical_seed42_split.csv", index=False)
    return {
        "features_sha256": file_hash(source),
        "rankings_sha256": file_hash(processed / "consumer_anomaly_rankings.csv"),
        "holdout_id_match": True,
        "legacy_inputs": [column for column in old.columns if column not in ("consumer_id", "target_label")],
        "sizes": historical.partition.value_counts().to_dict(),
    }


def fit_detectors(train_features):
    statistical = StatisticalAnomalyDetector(**BASELINE).fit(train_features)
    forest = IsolationForestDetector(**FOREST).fit(train_features)
    return {"statistical": statistical, "isolation_forest": forest}


def score_rows(rows, detectors, source):
    features = rows.set_index("consumer_id")[list(FEATURES)]
    scored = rows[["consumer_id", "target_label", "history_group", "partition"]].copy()
    for name, detector in detectors.items():
        scores = detector.predict_scores(features, source_dataset=source)
        scored[name] = scored.consumer_id.map(scores.set_index("consumer_id").anomaly_score)
    if scored[list(detectors)].isna().any().any():
        raise ValueError("Prediction missing for an eligible consumer")
    return scored


def run(output, primary, external):
    started = perf_counter()
    output.mkdir(parents=True, exist_ok=False)
    config = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "primary": asdict(primary), "external": asdict(external), "seed": SEED,
        "group_folds": [14, 3, 3], "threshold_grid": THRESHOLDS,
        "bootstrap_replicates": BOOTSTRAPS, "inspection_budgets": BUDGETS,
        "statistical": BASELINE, "isolation_forest": FOREST,
        "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                     "pandas": pd.__version__, "numpy": np.__version__, "joblib": joblib.__version__},
        "code_sha256": {
            path.name: file_hash(path) for path in (
                Path(__file__), Path(__file__).with_name("research_data.py"),
                Path(__file__).with_name("research_evaluation.py"),
                Path(__file__).with_name("evaluation.py"),
                Path(__file__).with_name("isolation_forest.py"),
                Path(__file__).with_name("statistical_detector.py"),
            )
        },
    }
    write_json(output / "config.json", config)
    processed = ROOT / "data" / "processed"
    historical = save_historical_manifest(processed, output)
    raw = ROOT / "data" / "raw"
    a, a_audit, _ = load_profiles(raw / "data.csv", "FLAG", primary, output / "primary_features.csv")
    b, b_audit, _ = load_profiles(
        raw / "Electricity_Theft_Data.csv", "CHK_STATE", external, output / "external_features.csv"
    )
    extraction_seconds = perf_counter() - started
    split = group_partitions(a[a.exclusion.eq("")], SEED)
    manifest_columns = ["consumer_id", "history_group", "target_label", "partition", "exclusion"]
    a_manifest = a.merge(split[["consumer_id", "partition"]], on="consumer_id", how="left")
    a_manifest["partition"] = a_manifest.partition.fillna("excluded")
    a_manifest[manifest_columns].to_csv(output / "primary_split.csv", index=False)
    b["partition"] = np.where(b.exclusion.eq(""), "external", "excluded")
    b[manifest_columns].to_csv(output / "external_manifest.csv", index=False)
    train = split[split.partition.eq("train")]
    validation = split[split.partition.eq("validation")]
    holdout = split[split.partition.eq("holdout")]
    detectors = fit_detectors(train.set_index("consumer_id")[list(FEATURES)])
    val = score_rows(validation, detectors, "data.csv")
    choices = {name: find_optimal_f1_threshold(val.target_label, val[name], THRESHOLDS)
               for name in detectors}
    thresholds = {name: value[0] for name, value in choices.items()}
    write_json(output / "frozen_thresholds.json", {
        name: {"threshold": value[0], "validation_f1": value[1]} for name, value in choices.items()
    })
    for name, detector in detectors.items():
        joblib.dump(detector, output / f"{name}.joblib")
    fit_seconds = perf_counter() - started - extraction_seconds
    a_test = score_rows(holdout, detectors, "data.csv")
    b_test = score_rows(b[b.partition.eq("external")], detectors, "Electricity_Theft_Data.csv")
    a_scores = pd.concat([score_rows(train, detectors, "data.csv"), val, a_test])
    a_scores.to_csv(output / "primary_scores.csv", index=False)
    b_test.to_csv(output / "external_scores.csv", index=False)
    holdout_metrics = compare_models(a_test, thresholds, BUDGETS, BOOTSTRAPS, SEED)
    external_metrics = compare_models(b_test, thresholds, BUDGETS, BOOTSTRAPS, SEED + 1)
    summary = {
        "historical": historical, "primary_coverage": a_audit, "external_coverage": b_audit,
        "partitions": split.groupby("partition").target_label.agg(["size", "sum", "mean"]).to_dict("index"),
        "cross_dataset_id_overlap": len(set(a.consumer_id) & set(b.consumer_id)),
        "shared_window_history_groups_across_datasets": len(set(a.history_group) & set(b.history_group)),
        "holdout": holdout_metrics, "external": external_metrics,
        "seconds": {"extraction_and_history": extraction_seconds, "split_fit_threshold": fit_seconds,
                    "scoring_and_bootstrap": perf_counter() - started - extraction_seconds - fit_seconds,
                    "total": perf_counter() - started},
        "finished_utc": datetime.now(timezone.utc).isoformat(),
    }
    write_json(output / "results.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--primary-cutoff", default="2016-10-31")
    parser.add_argument("--external-cutoff", default="2015-12-31")
    parser.add_argument("--days", default=365, type=int)
    parser.add_argument("--min-valid-days", default=30, type=int)
    parser.add_argument("--min-coverage", default=.50, type=float)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.run_id):
        parser.error("run ID must use letters, digits, underscores or hyphens")
    window = (args.days, args.min_valid_days, args.min_coverage)
    output = ROOT / "artifacts" / "ml-research" / args.run_id
    result = run(output, Observation(args.primary_cutoff, *window), Observation(args.external_cutoff, *window))
    print(f"Results saved to {output} in {result['seconds']['total']:.1f}s")


if __name__ == "__main__":
    main()
