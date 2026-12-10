"""Offline CEEW forecasting and meter-day anomaly triage."""

import argparse
import math
from pathlib import Path
import re
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.detection.research_data import file_hash
from src.detection.research_phase_6_2 import read_json, write_json


ROOT = Path(__file__).resolve().parents[2]
DISTRICTS = ("bareilly", "mathura")
TRACKS = ("chronological", "household_grouped")
KEY = ["meter", "date"]
TARGET = "complete_energy_kwh"
SIGNALS = [TARGET, "voltage_v_mean", "current_a_mean", "frequency_hz_mean"]
DEVIATIONS = [f"{signal}_deviation" for signal in SIGNALS]
REFERENCE_FLOORS = [.1, 1., .05, .05]
FORECAST_FEATURES = ["previous_day", "previous_week", "prior_energy_median",
                     "prior_energy_iqr", "weekday_sin", "weekday_cos"]
FORECASTS = ("previous_day", "previous_week", "ridge", "hist_gradient_boosting")
ANOMALY = ("robust", "isolation_forest", "forecast_residual")
REGRESSOR = dict(max_iter=80, max_depth=3, min_samples_leaf=15, l2_regularization=1.,
                 early_stopping=False, random_state=42)
FOREST = dict(n_estimators=80, max_samples=256, random_state=42, n_jobs=1)
REVIEW_RATE = .10
N_HISTORY = 5


def audit_split(features, manifest):
    data = features.merge(manifest, on=KEY, how="outer", validate="one_to_one", indicator=True)
    if not data["_merge"].eq("both").all() or not data.energy_coverage.between(0, 1).all():
        raise ValueError("Split and feature keys or coverage disagree")
    for track in TRACKS:
        allowed = {"train", "validation", "test"} | ({"excluded"} if track == "household_grouped" else set())
        if set(data[track]) != allowed:
            raise ValueError(f"Unexpected {track} partitions")
        train, val, test = [data.loc[data[track].eq(split), "date"] for split in ("train", "validation", "test")]
        if not (train.max() < val.min() and val.max() < test.min()):
            raise ValueError(f"{track} dates cross partitions")
    grouped = data[data.household_grouped.ne("excluded")]
    if grouped.groupby("meter").household_grouped.nunique().gt(1).any():
        raise ValueError("A meter crosses household-grouped partitions")
    if not grouped.household_grouped.eq(grouped.chronological).all():
        raise ValueError("Grouped dates disagree with chronological blocks")
    return data.drop(columns="_merge").sort_values(KEY).reset_index(drop=True)


def prepare(data):
    """Forecast features omit the target day. Electrical scores cover the target day."""
    parts = []
    for _, rows in data.groupby("meter", sort=False):
        rows = rows.set_index("date").sort_index()
        if not rows.index.to_series().diff().dropna().eq(pd.Timedelta(days=1)).all():
            raise ValueError("Meter-day grid has holes")
        complete = rows.valid_energy_slots.eq(480) & rows.conflict_slots.eq(0)
        valid_signals = complete & rows[["voltage_v_count", "current_a_count",
                                         "frequency_hz_count"]].eq(480).all(axis=1)
        energy = rows[TARGET].where(complete)
        rows["previous_day"] = energy.shift(1)
        rows["previous_week"] = energy.shift(7)
        for signal, floor in zip(SIGNALS, REFERENCE_FLOORS):
            valid = energy if signal == TARGET else rows[signal].where(valid_signals)
            history = valid.shift(1).rolling(14, min_periods=N_HISTORY)
            median = history.median()
            iqr = history.quantile(.75) - history.quantile(.25)
            rows[f"{signal}_deviation"] = (valid - median) / (iqr / 1.349).clip(lower=floor)
            if signal == TARGET:
                rows["prior_energy_median"], rows["prior_energy_iqr"] = median, iqr
        phase = 2 * np.pi * rows.index.dayofweek / 7
        rows["weekday_sin"], rows["weekday_cos"] = np.sin(phase), np.cos(phase)
        rows["prior_14d_missing_telemetry_slots"] = rows.missing_telemetry_slots.shift(1).rolling(14).sum()
        rows["eligible_target"] = complete & energy.notna()
        rows["eligible_forecast"] = rows.eligible_target & rows[FORECAST_FEATURES].notna().all(axis=1)
        rows["eligible_electrical"] = valid_signals & rows[DEVIATIONS].notna().all(axis=1)
        parts.append(rows.reset_index())
    return pd.concat(parts, ignore_index=True)


def fit(train):
    usable = train[train.eligible_forecast]
    electrical = train[train.eligible_electrical]
    if min(len(usable), len(electrical)) < 30:
        raise ValueError("Too few training rows for a controlled comparison")
    models = {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
        "hist_gradient_boosting": HistGradientBoostingRegressor(**REGRESSOR),
        "isolation_forest": IsolationForest(**{**FOREST, "max_samples": min(256, len(electrical))}),
    }
    timings = {}
    for name, model in models.items():
        start = perf_counter()
        if name == "isolation_forest":
            model.fit(electrical[DEVIATIONS])
        else:
            model.fit(usable[FORECAST_FEATURES], usable[TARGET])
        timings[name] = perf_counter() - start
    return models, timings


def predict(frame, models, residual_model="hist_gradient_boosting"):
    forecasts = frame.loc[frame.eligible_forecast, KEY + [TARGET, "previous_day", "previous_week"]].copy()
    for name in ("ridge", "hist_gradient_boosting"):
        values = models[name].predict(frame.loc[forecasts.index, FORECAST_FEATURES]) if len(forecasts) else []
        forecasts[name] = np.maximum(0., values)
    scores = frame.loc[frame.eligible_electrical, KEY + [TARGET, *DEVIATIONS]].copy()
    scores["robust"] = scores[DEVIATIONS].abs().max(axis=1)
    scores["isolation_forest"] = (
        -models["isolation_forest"].score_samples(scores[DEVIATIONS]) if len(scores) else []
    )
    residual = forecasts[TARGET] - forecasts[residual_model]
    scores["signed_forecast_error_kwh"] = residual
    scores["forecast_residual"] = residual.abs() / frame.prior_energy_median.clip(lower=.1)
    context = ["observed_slots", "missing_telemetry_slots", "candidate_interruption_slots",
               "zero_energy_slots", "zero_energy_energized_slots", "voltage_v_mean", "voltage_v_min",
               "current_a_mean", "frequency_hz_mean", "prior_energy_median",
               "prior_14d_missing_telemetry_slots"]
    return forecasts, scores.join(frame[context])


def forecast_metrics(period, predictions, train):
    # Calculate seasonal scales solely from pairs wholly inside the training partition.
    lag = train[KEY + [TARGET]].rename(columns={TARGET: "seasonal_previous"}).copy()
    lag["date"] += pd.Timedelta(days=7)
    matched = train[KEY + [TARGET]].merge(lag, on=KEY, validate="one_to_one")
    scales = (matched[TARGET] - matched.seasonal_previous).abs().groupby(matched.meter).mean()
    scales = scales.where(scales.gt(0))
    eligible = period[period.eligible_target]
    available = {
        "previous_day": int(eligible.previous_day.notna().sum()),
        "previous_week": int(eligible.previous_week.notna().sum()),
        "ridge": len(predictions), "hist_gradient_boosting": len(predictions),
    }
    result = {}
    per_meter = []
    for name in FORECASTS:
        error = predictions[name] - predictions[TARGET]
        absolute = error.abs()
        scaled = absolute / predictions.meter.map(scales)
        valid = scaled.notna()
        by_meter = pd.DataFrame({"meter": predictions.meter, "abs": absolute,
                                 "squared": error ** 2, "scaled": scaled})
        by_meter = by_meter.groupby("meter").agg(
            mae=("abs", "mean"), mse=("squared", "mean"), mase=("scaled", "mean"),
            predictions=("abs", "count")
        )
        by_meter["rmse"] = np.sqrt(by_meter.pop("mse"))
        by_meter = by_meter.reindex(eligible.meter.unique()).rename_axis("meter")
        by_meter["model"] = name
        by_meter["predictions"] = by_meter.predictions.fillna(0).astype(int)
        by_meter["eligible_targets"] = eligible.groupby("meter").size()
        by_meter["coverage"] = by_meter.predictions / by_meter.eligible_targets
        per_meter.append(by_meter.reset_index())
        result[name] = {
            "mae": float(absolute.mean()) if len(error) else None,
            "rmse": float(np.sqrt((error ** 2).mean())) if len(error) else None,
            "seasonal_mase": float(scaled.mean()) if valid.any() else None,
            "mase_targets": int(valid.sum()),
            "household_macro_mae": float(by_meter.mae.mean()) if len(error) else None,
        }
    return {
        "eligible_targets": len(eligible), "common_targets": len(predictions),
        "common_meter_count": int(predictions.meter.nunique()),
        "common_coverage": len(predictions) / len(eligible) if len(eligible) else None,
        "available_predictions_by_method": available, "metrics": result,
    }, pd.concat(per_meter, ignore_index=True)


def rank_scores(scores, budget):
    common = scores.dropna(subset=list(ANOMALY)).copy()
    for name in ANOMALY:
        ordered = common.sort_values([name, *KEY], ascending=[False, True, True]).index
        common.loc[ordered, f"{name}_rank"] = np.arange(1, len(common) + 1)
    alerts = {name: set(common.index[common[f"{name}_rank"].le(budget)]) for name in ANOMALY}
    overlap = {}
    for index, first in enumerate(ANOMALY):
        for second in ANOMALY[index + 1:]:
            a, b = alerts[first], alerts[second]
            overlap[f"{first}_vs_{second}"] = {
                "intersection": len(a & b), "jaccard": len(a & b) / len(a | b) if a or b else None,
            }
    cases = []
    for name in ANOMALY:
        ordered = common.sort_values(f"{name}_rank")
        for label, row in (("high", ordered.head(1)), ("low", ordered.tail(1))):
            cases.append(row.assign(method=name, case_type=label))
    return common, overlap, pd.concat(cases, ignore_index=True)


def attach_low_voltage(cases, source, overlay_path):
    """Read interval detail only for selected cases, excluding discarded records."""
    wanted = pd.MultiIndex.from_frame(cases[KEY].drop_duplicates())
    overlay = pd.read_csv(overlay_path)
    excluded = set(overlay.loc[~overlay.used_for_rollup, "source_record"])
    found = []
    offset = 0
    for part in pd.read_csv(source, usecols=["meter", "x_Timestamp", "z_Avg Voltage (Volt)"],
                            chunksize=150_000):
        part["meter"] = part.meter.str.strip()
        part["timestamp"] = pd.to_datetime(part.x_Timestamp, format="ISO8601", errors="coerce")
        part["date"] = part.timestamp.dt.normalize()
        ordinal = np.arange(offset + 1, offset + len(part) + 1)
        offset += len(part)
        keep = pd.MultiIndex.from_frame(part[KEY]).isin(wanted) & ~pd.Index(ordinal).isin(excluded)
        if keep.any():
            found.append(part.loc[keep, KEY + ["timestamp", "z_Avg Voltage (Volt)"]])
    if not found:
        raise ValueError("No interval evidence found for selected case keys")
    intervals = pd.concat(found).sort_values(KEY + ["timestamp"])
    records = []
    for (meter, day), rows in intervals.groupby(KEY):
        low = pd.to_numeric(rows["z_Avg Voltage (Volt)"], errors="coerce").between(0, 207, inclusive="neither")
        breaks = (~low | rows.timestamp.diff().ne(pd.Timedelta(minutes=3))).cumsum()
        maximum = low.groupby(breaks).sum().max()
        records.append((meter, day, int(low.sum()), 3 * int(maximum)))
    evidence = pd.DataFrame(records, columns=KEY + ["low_voltage_slots", "longest_low_voltage_minutes"])
    return cases.merge(evidence, on=KEY, how="left", validate="many_to_one")


def run(base, raw, output):
    started = perf_counter()
    output.mkdir(parents=True, exist_ok=False)
    provenance = read_json(base / "provenance.json")
    inputs = [base / "provenance.json", base / "results.json"]
    for district in DISTRICTS:
        inputs += [base / f"{district}_{suffix}" for suffix in (
            "features.csv", "splits.csv", "interval_quality.csv.gz"
        )]
        interval = raw / f"{district}_interval.csv"
        if file_hash(interval) != provenance["files"][f"{district}_interval"]["sha256"]:
            raise ValueError("Approved local interval source checksum changed")
    write_json(output / "config.json", {
        "schema": "ceew-ml-baseline-v1", "source_schema": provenance["schema"],
        "source_sha256": {str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
        "interval_sources": provenance["files"], "runner_sha256": file_hash(__file__),
        "versions": dict(pandas=pd.__version__, numpy=np.__version__, sklearn=sklearn.__version__),
        "regressor": REGRESSOR, "ridge_alpha": 10., "isolation_forest": FOREST,
        "forecast_columns": FORECAST_FEATURES, "anomaly_columns": DEVIATIONS,
        "deviation_floors": dict(zip(SIGNALS, REFERENCE_FLOORS)), "lookback_days": 14,
        "minimum_history_days": N_HISTORY, "review_validation_rate": REVIEW_RATE,
        "budget_rule": "ceil(0.10 * validation common score rows), fixed integer for test",
        "residual_forecast_selection": "lowest common validation MAE, configuration order breaks ties",
    })
    decisions = {}
    evaluations = {}
    contexts = {district: [] for district in DISTRICTS}
    pending = []
    with threadpool_limits(limits=1):
        for district in DISTRICTS:
            features = pd.read_csv(base / f"{district}_features.csv", parse_dates=["date"])
            manifest = pd.read_csv(base / f"{district}_splits.csv", parse_dates=["date"])
            audited = audit_split(features, manifest)
            manifest.to_csv(output / f"{district}_frozen_splits.csv", index=False)
            prepared = prepare(audited)
            prepared[KEY + [*TRACKS, "eligible_target", "eligible_forecast", "eligible_electrical"]].to_csv(
                output / f"{district}_eligibility.csv", index=False
            )
            for track in TRACKS:
                name = f"{district}_{track}"
                train = prepared[prepared[track].eq("train")]
                validation = prepared[prepared[track].eq("validation")]
                models, times = fit(train)
                predictions, _ = predict(validation, models)
                metrics, household = forecast_metrics(validation, predictions, train)
                if not len(predictions):
                    raise ValueError(f"No common validation targets for {name}")
                selected = min(FORECASTS, key=lambda method: metrics["metrics"][method]["mae"])
                _, scores = predict(validation, models, selected)
                common = len(scores.dropna(subset=list(ANOMALY)))
                if not common:
                    raise ValueError(f"No common validation anomaly scores for {name}")
                budget = math.ceil(REVIEW_RATE * common)
                for label, model in models.items():
                    joblib.dump(model, output / f"{name}_{label}.joblib")
                predictions.to_csv(output / f"{name}_validation_predictions.csv", index=False)
                scores.to_csv(output / f"{name}_validation_scores.csv", index=False)
                household.to_csv(output / f"{name}_validation_households.csv", index=False)
                decisions[name] = {
                    "residual_reference_model": selected, "review_budget": budget,
                    "validation_common_anomaly_scores": common, "validation_forecast": metrics,
                    "fit_seconds": times, "train_forecast_rows": int(train.eligible_forecast.sum()),
                    "train_electrical_rows": int(train.eligible_electrical.sum()),
                }
                pending.append((district, track, prepared, train, models))
        write_json(output / "frozen_validation_decisions.json", decisions)
        for district, track, prepared, train, models in pending:
            name = f"{district}_{track}"
            test = prepared[prepared[track].eq("test")]
            decision = decisions[name]
            predictions, scores = predict(test, models, decision["residual_reference_model"])
            forecast, household = forecast_metrics(test, predictions, train)
            ranked, overlap, cases = rank_scores(scores, decision["review_budget"])
            scores = scores.join(ranked[[f"{method}_rank" for method in ANOMALY]])
            predictions.to_csv(output / f"{name}_test_predictions.csv", index=False)
            scores.to_csv(output / f"{name}_test_scores.csv", index=False)
            household.to_csv(output / f"{name}_test_households.csv", index=False)
            quality = test.loc[test.missing_telemetry_slots.gt(0)].sort_values(
                ["missing_telemetry_slots", *KEY], ascending=[False, True, True]
            ).head(1)
            quality[KEY + ["missing_telemetry_slots", "observed_slots", "eligible_electrical"]].to_csv(
                output / f"{name}_telemetry_gap_example.csv", index=False
            )
            contexts[district].append(cases.assign(track=track))
            evaluations[name] = {
                "forecast": forecast, "anomaly": {
                    "meter_days": len(test), "electrical_scores": len(scores),
                    "residual_scores": int(scores.forecast_residual.notna().sum()),
                    "common_scores": len(ranked),
                    "common_coverage": len(ranked) / len(test),
                    "review_budget": decision["review_budget"],
                    "alerts_per_method": min(len(ranked), decision["review_budget"]),
                    "overlap": overlap,
                },
            }
            print(f"{name}: {len(predictions)} common forecasts, {len(ranked)} common anomaly scores", flush=True)
    for district, frames in contexts.items():
        cases = pd.concat(frames, ignore_index=True)
        if len(cases):
            cases = attach_low_voltage(cases, raw / f"{district}_interval.csv",
                                       base / f"{district}_interval_quality.csv.gz")
        cases.to_csv(output / f"{district}_representative_cases.csv", index=False)
    write_json(output / "results.json", {"tracks": evaluations, "total_seconds": perf_counter() - started})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="phase-6-4c-baselines")
    args = parser.parse_args()
    if not re.fullmatch(r"phase-6-4c-[A-Za-z0-9_-]+", args.run_id):
        parser.error("Use a new phase-6-4c- run ID")
    research = ROOT / "artifacts" / "ml-research"
    run(research / "phase-6-4b-preprocessing", research / "phase-6-4b-input", research / args.run_id)


if __name__ == "__main__":
    main()
