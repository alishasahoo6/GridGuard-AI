"""Validation-only evidence for frozen GridGuard research models. Run from repository root."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from threadpoolctl import threadpool_limits

from src.detection.research_data import FEATURES
from src.detection import research_phase_6_4c as ce

ROOT = Path("artifacts/ml-research")
OUT = ROOT / "phase-6-5a-evidence"


def save(name, records):
    # pandas maps unavailable numeric measurements to JSON null.
    (OUT / name).write_text(pd.DataFrame(records).to_json(
        orient="records", indent=2, double_precision=12), encoding="utf-8")


def profile_path(model, reference, case):
    """Average forward and reverse substitution paths on the frozen model score."""
    columns = case.index
    contributions = pd.Series(0., index=columns)
    for order in (columns, columns[::-1]):
        current = reference.copy()
        path = [current.copy()]
        for feature in order:
            current[feature] = case[feature]
            path.append(current.copy())
        scores = model.predict_proba(pd.DataFrame(path, columns=columns))[:, 1]
        contributions.loc[order] += np.diff(scores) / 2
    return contributions


def sgcc():
    old = ROOT / "phase-6-2-supervised"
    base = ROOT / "phase-6-1-baselines"
    name = "hist_gradient_boosting"
    scores = pd.read_csv(old / "validation_scores.csv")
    manifest = pd.read_csv(base / "primary_split.csv").query("partition == 'validation'")
    keys = ["consumer_id", "target_label", "history_group", "partition"]
    data = scores.merge(manifest[keys], on=keys, validate="one_to_one").merge(
        pd.read_csv(base / "primary_features.csv"), on=keys[:3], validate="one_to_one")
    if len(data) != len(scores) or len(data) != len(manifest):
        raise ValueError("Incomplete SGCC validation alignment")
    x = data[list(FEATURES)]
    model = joblib.load(old / f"{name}.joblib")
    np.testing.assert_allclose(model.predict_proba(x)[:, 1], data[name])
    threshold = json.loads((old / "frozen_selection.json").read_text())["thresholds"][name]
    importance = permutation_importance(model, x, data.target_label, scoring="average_precision",
                                        n_repeats=5, random_state=42, n_jobs=1)
    result = pd.DataFrame(importance.importances.T, columns=x.columns).T
    result["mean_ap_loss"] = importance.importances_mean
    result.sort_values("mean_ap_loss", ascending=False).to_csv(OUT / "sgcc_permutation.csv")
    reference = (data[name] - data[name].median()).abs().idxmin()
    records = []
    for (label, positive), group in data.groupby([data.target_label, data[name].ge(threshold)]):
        i = (group[name] - group[name].median()).abs().idxmin()
        delta = profile_path(model, x.loc[reference], x.loc[i])
        np.testing.assert_allclose(delta.sum() + data.loc[reference, name], data.loc[i, name])
        records.append(dict(status="unconfirmed", consumer=data.loc[i,"consumer_id"],
            proxy_outcome=("T" if bool(label)==positive else "F")+("P" if positive else "N"),
            proxy_label=int(label), score=data.loc[i,name], interpretation="classifier ranking score",
            threshold=threshold, validation_group_size=len(group), reference_id=data.loc[reference,"consumer_id"],
            reference_score=data.loc[reference,name], reference_profile=x.loc[reference].to_dict(),
            profile=x.loc[i].to_dict(), score_contributions=delta.to_dict(),
            historical_comparison="365-day within-profile trends, changes and missing-reading statistics",
            electrical_measurements="Consumption history only. Physical unit unverified.",
            limitations="Undated proxy label. Correlated inputs and synthetic intermediate profiles.",
            alternatives=["Changes in legitimate demand", "Reading or collection gaps"],
            verification=["Inspect original dated readings and data gaps", "Obtain independent inspection evidence"]))
    save("sgcc_cases.json", records)


def ridge_parts(model, x):
    return model[0].transform(x) * model[1].coef_


def ceew():
    old = ROOT / "phase-6-4c-baselines"
    decisions = json.loads((old / "frozen_validation_decisions.json").read_text())
    cases, coefficients, gaps, summaries = [], [], [], []
    for district in ce.DISTRICTS:
        features = pd.read_csv(ROOT / "phase-6-4b-preprocessing" / f"{district}_features.csv", parse_dates=["date"])
        manifest = pd.read_csv(old / f"{district}_frozen_splits.csv", parse_dates=["date"])
        data = ce.audit_split(features, manifest)
        data = ce.prepare(data[data.chronological.ne("test")])
        for track in ce.TRACKS:
            tag = f"{district}_{track}"
            pool = data[data[track].eq("validation")].set_index(ce.KEY)
            missing = pool[pool.missing_telemetry_slots.gt(0)].nlargest(1,"missing_telemetry_slots")
            for key, row in missing.iterrows():
                gaps.append(dict(track=tag,meter=key[0],date=str(key[1].date()),status="unconfirmed",
                    score=None, interpretation="Incomplete day excluded", missing_slots=row.missing_telemetry_slots,
                    observed_slots=row.observed_slots, observed_energy_kwh=row.observed_energy_kwh,
                    limitations="Consumption during missing slots unknown", historical_comparison=None,
                    alternatives=["Communication gap","Supply interruption"], verification=["Check acquisition and supply logs"]))
            def validation_file(kind):
                frame = pd.read_csv(old / f"{tag}_validation_{kind}.csv",parse_dates=["date"]).set_index(ce.KEY)
                if not frame.index.is_unique or len(frame.index.difference(pool.index)):
                    raise ValueError("Unexpected validation keys")
                return frame
            predictions = validation_file("predictions")
            scores = validation_file("scores")
            model = joblib.load(old / f"{tag}_ridge.joblib")
            x = pool.loc[predictions.index, ce.FORECAST_FEATURES]
            parts = pd.DataFrame(ridge_parts(model,x),index=x.index,columns=x.columns)
            intercept = model[1].intercept_
            np.testing.assert_allclose((parts.sum(axis=1)+intercept).clip(lower=0), predictions.ridge, atol=1e-9)
            for feature, coef in zip(x.columns, model[1].coef_):
                coefficients.append(dict(track=tag,feature=feature,kwh_per_training_sd=coef,
                    mean_absolute_contribution_kwh=parts[feature].abs().mean(),intercept_kwh=intercept))
            ranked, _, _ = ce.rank_scores(scores.reset_index(), decisions[tag]["review_budget"])
            ranked = ranked.set_index(ce.KEY)
            alerts = ranked[ranked.isolation_forest_rank.le(decisions[tag]["review_budget"])]
            dominant = alerts[ce.DEVIATIONS].abs().idxmax(axis=1).value_counts()
            summaries.append(dict(track=tag, common=len(ranked),alerts=len(alerts), dominant=dominant.to_dict()))
            for method in ("isolation_forest","forecast_residual"):
                key = ranked[method+"_rank"].idxmin()
                row = ranked.loc[key]
                ref = decisions[tag]["residual_reference_model"]
                forecast = predictions.loc[key,ref]
                np.testing.assert_allclose(row[ce.TARGET]-forecast,row.signed_forecast_error_kwh,atol=1e-9)
                cases.append(dict(status="unconfirmed",track=tag,meter=key[0],date=str(key[1].date()),
                    method=method,score=row[method],interpretation="Higher indicates more unusual among scored days",
                    measurements=row[ce.SIGNALS+["voltage_v_min","zero_energy_slots","zero_energy_energized_slots",
                        "candidate_interruption_slots"]].to_dict(), daily_min_between_zero_and_207v=bool(row.voltage_v_min<207 and row.voltage_v_min>0),
                    historical_features=x.loc[key].to_dict(), signed_electrical_deviations=row[ce.DEVIATIONS].to_dict(),
                    ridge_contributions_kwh=parts.loc[key].to_dict(), ridge_intercept_kwh=intercept,
                    ridge_kwh=predictions.loc[key,"ridge"], residual_reference=ref,forecast_kwh=forecast,
                    actual_minus_forecast_kwh=row.signed_forecast_error_kwh,
                    missing_slots=row.missing_telemetry_slots,prior_missing_slots=row.prior_14d_missing_telemetry_slots,
                    limitations="Daily summaries hide duration and event sequence. No confirmed event labels.",
                    alternatives=["Legitimate load change","Supply variation","Meter or communications issue"],
                    verification=["Inspect three-minute voltage and energy together","Request supply logs and meter checks"]))
    for district in ce.DISTRICTS:
        selected = [row for row in cases if row["track"].startswith(district + "_")]
        keys = pd.DataFrame(selected)[ce.KEY].assign(date=lambda frame: pd.to_datetime(frame.date))
        detail = ce.attach_low_voltage(keys.drop_duplicates(), ROOT / "phase-6-4b-input" / f"{district}_interval.csv",
                                       ROOT / "phase-6-4b-preprocessing" / f"{district}_interval_quality.csv.gz")
        detail = detail.set_index(ce.KEY)
        for row in selected:
            observation = detail.loc[(row["meter"], pd.Timestamp(row["date"]))]
            row["low_positive_voltage_slots"] = int(observation.low_voltage_slots)
            row["longest_low_positive_voltage_minutes"] = int(observation.longest_low_voltage_minutes)
    save("ceew_cases.json", cases)
    save("ceew_telemetry_gaps.json", gaps)
    save("ceew_alert_context.json", summaries)
    pd.DataFrame(coefficients).to_csv(OUT / "ceew_ridge_coefficients.csv",index=False)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with threadpool_limits(limits=1):
        sgcc()
        ceew()
