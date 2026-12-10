"""Train/validation-only consumption-feature ablation."""

import argparse
import re
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from src.data.dataset_inspector import parse_and_sort_date_columns
from src.detection.evaluation import find_optimal_f1_threshold
from src.detection.research_data import FEATURES, SCHEMA_VERSION, file_hash, history_fingerprint
from src.detection.research_evaluation import metric_values
from src.detection.research_phase_6_2 import ROOT, read_json, write_json
from src.features import research_consumption as dynamics


MODEL = "hist_gradient_boosting"
OBSERVATION = {"cutoff": "2016-10-31", "days": 365, "min_valid_days": 30, "min_coverage": .5}
DEVELOPMENT = ("train", "validation")
LIMIT = 15 * 60


def window_mapping(columns, cutoff, days):
    calendar = pd.date_range(end=cutoff, periods=days)
    parsed, _, _ = parse_and_sort_date_columns(columns)
    dates = dict(parsed)
    if len(dates) != len(parsed):
        raise ValueError("Ambiguous source dates")
    mapped = [(index, dates[date]) for index, date in enumerate(calendar) if date in dates]
    if not mapped:
        raise ValueError("No dates inside the observation window")
    return calendar, mapped


def extract_development(raw, members, observation, deadline=float("inf")):
    header = pd.read_csv(raw, nrows=0).columns.tolist()
    calendar, mapped = window_mapping(header, observation["cutoff"], observation["days"])
    weekdays = calendar.dayofweek.to_numpy()
    positions, dates = zip(*mapped)
    records = []
    expected = members.set_index("consumer_id", verify_integrity=True).history_group
    reader = pd.read_csv(raw, usecols=["CONS_NO", *dates], dtype={"CONS_NO": str}, chunksize=1000)
    with reader:
        for chunk in reader:
            if perf_counter() >= deadline:
                raise TimeoutError("15-minute budget reached during feature extraction")
            ids = chunk.CONS_NO.str.strip()
            mask = ids.isin(expected.index)
            values = chunk.loc[mask, list(dates)].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
            matrix = np.full((len(values), len(calendar)), np.nan)
            matrix[:, positions] = values
            for consumer_id, row in zip(ids[mask], matrix):
                if history_fingerprint(row) != expected[consumer_id]:
                    raise ValueError("Raw development history disagrees with the frozen manifest")
                records.append((consumer_id, *dynamics.describe(row, weekdays)))
    result = pd.DataFrame(records, columns=["consumer_id", *dynamics.NAMES]).set_index(
        "consumer_id", verify_integrity=True
    )
    if set(result.index) != set(expected.index):
        raise ValueError("Missing development histories")
    return result.sort_index()


def load_development(base, frozen):
    config = read_json(frozen / "config.json")
    for name in ("primary_split.csv", "primary_features.csv", "primary_features.json"):
        if file_hash(base / name) != config["source_sha256"][name]:
            raise ValueError(f"Phase 6.1 input changed since Phase 6.2: {name}")
    selection = read_json(frozen / "frozen_selection.json")
    sidecar = read_json(base / "primary_features.json")
    provenance = sidecar["provenance"]
    if (selection["candidate"] != MODEL or provenance["observation"] != OBSERVATION
            or provenance["schema"] != SCHEMA_VERSION or provenance["features"] != list(FEATURES)):
        raise ValueError("Frozen candidate, observation, or schema changed")
    split = pd.read_csv(base / "primary_split.csv", dtype={"consumer_id": str}, keep_default_na=False)
    split = split[split.partition.isin(DEVELOPMENT)].set_index("consumer_id", verify_integrity=True).sort_index()
    if split.exclusion.ne("").any() or split.groupby("history_group").partition.nunique().gt(1).any():
        raise ValueError("Ineligible consumers or shared groups in development")
    profiles = pd.read_csv(base / "primary_features.csv", dtype={"consumer_id": str}, keep_default_na=False)
    cached = profiles[profiles.consumer_id.isin(split.index)].set_index("consumer_id", verify_integrity=True).sort_index()
    keys = ["target_label", "history_group", "exclusion"]
    pd.testing.assert_frame_equal(split[keys], cached[keys], check_dtype=False)
    reference = pd.read_csv(frozen / "validation_scores.csv", dtype={"consumer_id": str})
    reference = reference.set_index("consumer_id", verify_integrity=True).sort_index()
    pd.testing.assert_frame_equal(
        split.loc[split.partition.eq("validation"), ["target_label", "history_group", "partition"]],
        reference[["target_label", "history_group", "partition"]], check_dtype=False,
    )
    return split.join(cached[list(FEATURES)]), reference[MODEL], config, selection, provenance


def feature_sets():
    variants = {"base_replay": FEATURES, "all_groups": FEATURES + dynamics.NAMES}
    for group, names in dynamics.GROUPS.items():
        variants[f"only_{group}"] = FEATURES + names
        variants[f"without_{group}"] = FEATURES + tuple(name for name in dynamics.NAMES if name not in names)
    return variants


def validation_metrics(labels, scores, threshold):
    values = scores.to_numpy()
    return metric_values(labels.to_numpy(dtype=int), values, threshold, (500,),
                         np.argsort(-values, kind="stable"), np.ones(len(labels), dtype=int))


def feature_audit(train):
    correlation = train[list(FEATURES + dynamics.NAMES)].corr(method="spearman").abs()
    audit = {}
    for name in dynamics.NAMES:
        legacy = correlation.loc[list(FEATURES), name].dropna()
        novel = correlation.loc[list(set(dynamics.NAMES) - {name}), name].dropna().sort_index()
        audit[name] = {
            "undefined_fraction": float(train[name].isna().mean()),
            "closest_existing_feature": legacy.idxmax() if len(legacy) else None,
            "existing_abs_spearman": float(legacy.max()) if len(legacy) else None,
            "closest_new_feature": novel.idxmax() if len(novel) else None,
            "new_abs_spearman": float(novel.max()) if len(novel) else None,
        }
    return audit


def run(base, frozen, raw, output):
    started = perf_counter()
    deadline = started + LIMIT
    members, reference, config, selection, provenance = load_development(base, frozen)
    raw_hash = file_hash(raw)
    if raw_hash != provenance["raw_sha256"]:
        raise ValueError("Primary raw source differs from Phase 6.1")
    output.mkdir(parents=True, exist_ok=False)
    variants = feature_sets()
    model_settings = config["models"][MODEL]
    grid = config["threshold_grid"]
    threshold = selection["thresholds"][MODEL]
    metadata = {
        "feature_schema": dynamics.SCHEMA, "base_schema": SCHEMA_VERSION, "groups": dynamics.GROUPS,
        "observation": OBSERVATION, "allowed_partitions": DEVELOPMENT, "model_settings": model_settings,
        "variants": variants, "threshold_grid": grid, "reference_threshold": threshold,
        "source_sha256": {
            str(path.relative_to(ROOT)): file_hash(path)
            for path in (base / "primary_split.csv", base / "primary_features.csv", base / "primary_features.json",
                         frozen / "config.json", frozen / "frozen_selection.json",
                         frozen / "validation_scores.csv", frozen / f"{MODEL}.joblib")
        },
        "raw_sha256": raw_hash, "runner_sha256": file_hash(__file__),
        "feature_code_sha256": file_hash(dynamics.__file__), "package_versions": {
            "sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__,
        },
    }
    write_json(output / "config.json", metadata)
    features = extract_development(raw, members.reset_index(), OBSERVATION, deadline)
    features.to_csv(output / "development_features.csv")
    write_json(output / "development_features.json", {
        "provenance": metadata, "csv_sha256": file_hash(output / "development_features.csv")
    })
    frame = members.join(features)
    train = frame[frame.partition.eq("train")]
    validation = frame[frame.partition.eq("validation")]
    write_json(output / "feature_audit.json", feature_audit(train))
    labels = validation.target_label
    saved = validation[["target_label", "history_group"]].assign(phase_6_2_reference=reference)
    results = {"phase_6_2_reference": {
        "threshold": threshold, "metrics": validation_metrics(labels, reference, threshold)
    }}
    with threadpool_limits(limits=1):
        for name, columns in variants.items():
            before = perf_counter()
            if before >= deadline:
                raise TimeoutError("15-minute budget reached before fitting the next ablation")
            model = HistGradientBoostingClassifier(**model_settings).fit(train[list(columns)], train.target_label)
            fitted = perf_counter()
            scores = pd.Series(model.predict_proba(validation[list(columns)])[:, 1], index=validation.index)
            predicted = perf_counter()
            if name == "base_replay" and not np.allclose(scores, reference, rtol=0, atol=1e-12):
                raise ValueError("Base-only replay differs from the saved reference")
            selected_threshold, _ = find_optimal_f1_threshold(labels, scores, grid)
            results[name] = {
                "threshold": selected_threshold, "metrics": validation_metrics(labels, scores, selected_threshold),
                "f1_at_reference_threshold": validation_metrics(labels, scores, threshold)["f1"],
                "fit_seconds": fitted - before, "validation_seconds": predicted - fitted,
            }
            saved[name] = scores
            joblib.dump(model, output / f"{name}.joblib")
            print(f"{name}: AP {results[name]['metrics']['average_precision']:.4f}", flush=True)
    saved.to_csv(output / "validation_scores.csv")
    write_json(output / "results.json", {
        "train_consumers": len(train), "validation_consumers": len(validation),
        "validation_proxy_positives": int(labels.sum()), "variants": results,
        "total_seconds": perf_counter() - started,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase-6-3-consumption")
    args = parser.parse_args()
    if not re.fullmatch(r"phase-6-3-[A-Za-z0-9_-]+", args.run_id):
        parser.error("run ID must use the phase-6-3- prefix")
    research = ROOT / "artifacts" / "ml-research"
    run(research / "phase-6-1-results", research / "phase-6-2-supervised",
        ROOT / "data" / "raw" / "data.csv", research / args.run_id)


if __name__ == "__main__":
    main()
