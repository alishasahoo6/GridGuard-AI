"""Phase 7.2A: frozen SGCC development-fold tree benchmarking."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import psutil
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from src.detection.research_evaluation import metric_values
from src.detection.evaluation import find_optimal_f1_threshold

ROOT = Path(__file__).resolve().parents[2]
STUDIES = ROOT / "artifacts/ml-research"
SOURCE = STUDIES / "phase-7-1-foundation"
CACHE = STUDIES / "phase-6-1-results/primary_features.csv"
FOLDS = ("fold_0", "fold_1", "fold_2")
VIEWS = ("full", "consumption", "without_missing")
BUDGETS = (50, 100, 500)
BASELINE = "hgb_full_reference"
SEED = 42
GRID = [i / 100 for i in range(10, 91)]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def validate_manifest(frame):
    if frame.consumer_id.duplicated().any():
        raise ValueError("Duplicate consumer IDs")
    inner = frame.phase_7_partition.isin(FOLDS)
    for key in ("history_group", "component"):
        if set(frame.loc[inner, key]) & set(frame.loc[~inner, key]):
            raise ValueError(f"{key} crosses quarantine or confirmation")
        if frame.loc[inner].groupby(key).phase_7_partition.nunique().gt(1).any():
            raise ValueError(f"{key} crosses folds")
    if (frame.loc[inner, "exclusion"].ne("").any()
            or frame.loc[inner, "partition"].eq("holdout").any()
            or frame.loc[inner, "legacy_partition"].eq("holdout").any()):
        raise ValueError("Ineligible or held-out consumer")
    if set(frame.loc[inner, "phase_7_partition"]) != set(FOLDS):
        raise ValueError("Missing fold")
    if not frame.loc[inner].groupby("phase_7_partition").target_label.apply(
            lambda y: set(y) == {0, 1}).all():
        raise ValueError("Invalid inner labels")
    return frame.loc[inner].sort_values("consumer_id").reset_index(drop=True)


def load_inner():
    config = read(SOURCE / "config.json")
    manifest = SOURCE / "sgcc_frozen_manifest.csv"
    expected = read(SOURCE / "sgcc_exposure.json")["split_sha256"]
    if digest(manifest) != expected:
        raise ValueError("Frozen split hash changed")
    cache_hash = next(val for key, val in config["input_sha256"].items()
                      if key.endswith("primary_features.csv"))
    if digest(CACHE) != cache_hash:
        raise ValueError("Feature cache hash changed")
    frame = pd.read_csv(manifest, dtype={"consumer_id": str}, keep_default_na=False)
    inner = validate_manifest(frame)
    cols = config["views"]["full"]
    cached = pd.read_csv(CACHE, dtype={"consumer_id": str}, keep_default_na=False)
    cached = cached[cached.consumer_id.isin(inner.consumer_id)].set_index("consumer_id", verify_integrity=True)
    cached = cached.loc[inner.consumer_id].reset_index()
    for key in ("consumer_id", "target_label", "history_group", "exclusion"):
        if not np.array_equal(cached[key].to_numpy(), inner[key].to_numpy()):
            raise ValueError(f"Cache mismatch: {key}")
    # The Phase 6.1 cache already encodes observed zero and missing slots separately.
    # Preserve all cached feature values; no imputation, rescaling or row dropping.
    inner[cols] = cached[cols].apply(pd.to_numeric, errors="raise")
    return inner, config, {str(manifest.relative_to(ROOT)): expected,
                           str(CACHE.relative_to(ROOT)): cache_hash}


def candidates(config):
    specs = {}
    for view in VIEWS:
        specs[f"hgb_{view}_reference"] = dict(family="hgb", view=view, weight=1.,
            params={**config["model"], "class_weight": None})
    # Prespecified joint changes, including depth, regularization, sampling and complexity.
    xgb = [
        ("shallow", 1., dict(n_estimators=350, max_depth=3, learning_rate=.05, min_child_weight=5, reg_lambda=5)),
        ("medium", 1., dict(n_estimators=500, max_depth=5, learning_rate=.05, min_child_weight=3, reg_lambda=3, subsample=.8, colsample_bytree=.8)),
        ("deep", 1., dict(n_estimators=600, max_depth=8, learning_rate=.04, min_child_weight=5, reg_lambda=8, reg_alpha=.5, subsample=.85, colsample_bytree=.85)),
        ("weighted", "balanced", dict(n_estimators=500, max_depth=5, learning_rate=.05, min_child_weight=3, reg_lambda=3, subsample=.8, colsample_bytree=.8)),
        ("leaves", 1., dict(n_estimators=800, max_depth=0, max_leaves=31, grow_policy="lossguide", learning_rate=.025, min_child_weight=8, reg_lambda=10, reg_alpha=1, subsample=.75, colsample_bytree=.75)),
    ]
    lgb = [
        ("shallow", 1., dict(n_estimators=350, max_depth=4, num_leaves=15, learning_rate=.05, min_child_samples=40, reg_lambda=5)),
        ("medium", 1., dict(n_estimators=500, max_depth=7, num_leaves=31, learning_rate=.05, min_child_samples=25, reg_lambda=3, subsample=.8, subsample_freq=1, colsample_bytree=.8)),
        ("deep", 1., dict(n_estimators=600, max_depth=-1, num_leaves=63, learning_rate=.04, min_child_samples=30, reg_lambda=8, reg_alpha=.5, subsample=.85, subsample_freq=1, colsample_bytree=.85)),
        ("weighted", "balanced", dict(n_estimators=500, max_depth=7, num_leaves=31, learning_rate=.05, min_child_samples=25, reg_lambda=3, subsample=.8, subsample_freq=1, colsample_bytree=.8)),
        ("leaves", 1., dict(n_estimators=800, max_depth=-1, num_leaves=15, learning_rate=.025, min_child_samples=60, reg_lambda=10, reg_alpha=1, subsample=.75, subsample_freq=1, colsample_bytree=.75)),
    ]
    cat = [
        ("shallow", 1., dict(iterations=400, depth=4, learning_rate=.05, l2_leaf_reg=5)),
        ("medium", 1., dict(iterations=600, depth=6, learning_rate=.05, l2_leaf_reg=5, random_strength=1, bootstrap_type="Bernoulli", subsample=.8, rsm=.85)),
        ("deep", 1., dict(iterations=700, depth=8, learning_rate=.04, l2_leaf_reg=10, random_strength=2, bootstrap_type="Bernoulli", subsample=.85, rsm=.85)),
        ("weighted", "balanced", dict(iterations=600, depth=6, learning_rate=.05, l2_leaf_reg=5, random_strength=1, bootstrap_type="Bernoulli", subsample=.8, rsm=.85)),
        ("leaves", 1., dict(iterations=800, depth=6, grow_policy="Lossguide", max_leaves=31, min_data_in_leaf=30, learning_rate=.025, l2_leaf_reg=10, random_strength=2, bootstrap_type="Bernoulli", subsample=.75, rsm=.8)),
    ]
    for family, choices in (("xgb", xgb), ("lgb", lgb), ("cat", cat)):
        for name, weight, params in choices:
            for view in VIEWS:
                specs[f"{family}_{view}_{name}"] = dict(family=family, view=view, weight=weight, params=params)
    return specs


def make_model(spec, threads):
    params = spec["params"]
    family = spec["family"]
    if family == "hgb":
        return HistGradientBoostingClassifier(**params)
    if family == "xgb":
        from xgboost import XGBClassifier
        return XGBClassifier(**params, tree_method="hist", random_state=SEED, n_jobs=threads)
    if family == "lgb":
        from lightgbm import LGBMClassifier
        return LGBMClassifier(**params, random_state=SEED, n_jobs=threads, verbosity=-1,
                              deterministic=True, force_col_wise=True)
    from catboost import CatBoostClassifier
    return CatBoostClassifier(**params, random_seed=SEED, thread_count=threads,
                              verbose=False, allow_writing_files=False)


def fit(spec, x, y, threads):
    model = make_model(spec, threads)
    weights = None
    if spec["weight"] == "balanced":
        weights = np.where(y == 1, len(y) / (2 * y.sum()), len(y) / (2 * (len(y) - y.sum())))
    model.fit(x, y, sample_weight=weights)
    return model


def metrics(y, score, cutoff, weights=None):
    return {k: float(v) for k, v in metric_values(
        y, score, cutoff, BUDGETS, np.argsort(-score, kind="stable"),
        np.ones(len(y), dtype=int) if weights is None else weights).items()}


def matched_recall(y, scores, recalls):
    """Rank-prefix comparison with deterministic consumer-ID ties."""
    hits = np.cumsum(y[np.argsort(-scores, kind="stable")])
    result = {}
    for recall in recalls:
        target = max(1, int(np.ceil(recall * y.sum() - 1e-10)))
        k = int(np.searchsorted(hits, target) + 1)
        result[str(recall)] = dict(inspections=k, tp=target, fp=k-target,
                                   precision=target/k, recall=target/int(y.sum()))
    return result


def slices(frame, score, threshold):
    result = {}
    masks = {
        "long_gap": frame.max_missing_streak >= 30,
        "short_gap": frame.max_missing_streak < 30,
        "long_zero": frame.max_zero_streak >= 30,
        "short_zero": frame.max_zero_streak < 30,
        "all_observed_zero": frame.zero_reading_count == frame.valid_days_count,
        "high_load": frame.mean_consumption >= frame.mean_consumption.quantile(.9),
        "other_load": frame.mean_consumption < frame.mean_consumption.quantile(.9),
        "low_coverage": frame.usable_history_ratio < .75,
        "high_coverage": frame.usable_history_ratio >= .75,
    }
    y = frame.target_label.to_numpy()
    for name, mask in masks.items():
        selected = mask.to_numpy()
        yy, ss = y[selected], score[selected]
        if len(np.unique(yy)) == 2:
            result[name] = {"n": len(yy), "positives": int(yy.sum()), **metrics(yy, ss, threshold)}
    return result


def uncertainty(frame, scores, summaries, names, draws=300):
    y = frame.target_label.to_numpy()
    _, inverse = np.unique(frame.component, return_inverse=True)
    count = int(inverse.max()) + 1
    rng = np.random.default_rng(SEED)
    fields = ["average_precision", "roc_auc", "f1", "precision_at_100", "precision_at_500"]
    samples = {name: [] for name in names}
    for _ in range(draws):
        weights = np.bincount(rng.integers(count, size=count), minlength=count)[inverse]
        for name in names:
            point = metrics(y, scores[name], summaries[name]["threshold"], weights)
            samples[name].append([point[field] for field in fields])
    ref = np.asarray(samples[BASELINE])
    return {name: {"ci95": dict(zip(fields, np.percentile(samples[name], [2.5, 97.5], axis=0).T.tolist())),
                   "delta_ci95": dict(zip(fields, np.percentile(np.asarray(samples[name])-ref, [2.5, 97.5], axis=0).T.tolist()))}
            for name in names}


def run(output, threads, limit):
    start = perf_counter()
    frame, config, hashes = load_inner()
    specs = candidates(config)
    output.mkdir(parents=True, exist_ok=True)
    from importlib.metadata import version
    run_config = dict(inputs=hashes, specs=specs, views=config["views"], threads=threads,
                      runner_sha256=digest(Path(__file__)), seed=SEED,
                      versions={p: version(p) for p in ("numpy","pandas","scikit-learn","scipy","joblib","xgboost","lightgbm","catboost","threadpoolctl","psutil")})
    settings = output / "config.json"
    if settings.exists() and read(settings) != run_config:
        raise ValueError("Resume configuration changed")
    save(settings, run_config)
    save(output / "resources.json", dict(logical=psutil.cpu_count(), physical=psutil.cpu_count(False),
         ram_bytes=psutil.virtual_memory().total, available_bytes=psutil.virtual_memory().available,
         threads=threads, budget_seconds=limit))
    scores, summaries, failures = {}, {}, {}
    y = frame.target_label.to_numpy()
    singleton = frame.component.map(frame.groupby("component").history_group.nunique()).eq(1).to_numpy()
    for inc, (name, spec) in enumerate(specs.items()):
        if perf_counter() - start >= limit - 120:
            break
        x = frame[config["views"][spec["view"]]]
        pred = np.full(len(y), np.nan)
        timing = []
        try:
            for fold in FOLDS:
                valid = frame.phase_7_partition.eq(fold).to_numpy()
                checkpoint = output / f"{name}_{fold}.npz"
                model_path = output / f"{name}_{fold}.joblib"
                if checkpoint.exists() and model_path.exists():
                    with np.load(checkpoint) as state:
                        pred[valid] = state["score"]
                        timing.append(float(state["seconds"]))
                    continue
                if perf_counter() - start >= limit - 120:
                    raise TimeoutError("Time budget reached before fold")
                tick = perf_counter()
                model = fit(spec, x.loc[~valid], y[~valid], threads)
                pred[valid] = model.predict_proba(x.loc[valid])[:, 1]
                elapsed = perf_counter()-tick
                timing.append(elapsed)
                temp = checkpoint.with_suffix(".tmp.npz")
                np.savez_compressed(temp, score=pred[valid], seconds=elapsed)
                model_temp = model_path.with_suffix(".tmp.joblib")
                joblib.dump(model, model_temp, compress=3)
                model_temp.replace(model_path)
                temp.replace(checkpoint)
                print(f"{inc+1}/{len(specs)} {name} {fold}: {elapsed:.2f}s", flush=True)
            if not np.isfinite(pred).all() or not ((pred >= 0)&(pred <= 1)).all():
                raise ValueError("Invalid scores")
            cutoff, _ = find_optimal_f1_threshold(pd.Series(y), pd.Series(pred), GRID)
            summaries[name] = dict(threshold=cutoff, pooled=metrics(y,pred,cutoff), seconds=timing,
                folds={fold: metrics(y[mask],pred[mask],cutoff) for fold in FOLDS
                       for mask in [frame.phase_7_partition.eq(fold).to_numpy()]},
                exclude_near=metrics(y[singleton],pred[singleton],cutoff))
            scores[name] = pred
            print(f"{name}: AP {summaries[name]['pooled']['average_precision']:.6f}", flush=True)
        except Exception as exc:
            failures[name] = repr(exc)
            print(f"{name}: {exc!r}", flush=True)
        save(output / "progress.json", dict(summaries=summaries, failures=failures))
    if BASELINE not in scores:
        raise ValueError("Baseline failed")
    historical = pd.read_csv(SOURCE / "sgcc_inner_predictions.csv", usecols=["consumer_id","full_unweighted"],
                             dtype={"consumer_id": str}).set_index("consumer_id")
    parity = float(np.max(np.abs(scores[BASELINE]-historical.loc[frame.consumer_id,"full_unweighted"].to_numpy())))
    if parity > 1e-10:
        raise ValueError(f"Baseline replay mismatch: {parity}")
    best = {family: max((n for n in scores if specs[n]["family"]==family),
                       key=lambda n: summaries[n]["pooled"]["average_precision"])
            for family in ("hgb","xgb","lgb","cat") if any(specs[n]["family"]==family for n in scores)}
    winner = max(scores, key=lambda n: summaries[n]["pooled"]["average_precision"])
    names = list(dict.fromkeys([BASELINE, *best.values()]))
    recalls = [.2, .35, .5, summaries[BASELINE]["pooled"]["recall"]]
    for name in summaries:
        summaries[name]["matched_recall"] = matched_recall(y, scores[name], recalls)
    predictions = frame[["consumer_id","target_label","history_group","component","phase_7_partition"]].copy()
    for name, pred in scores.items():
        predictions[name] = pred
    predictions.to_csv(output / "oof_predictions.csv", index=False)
    save(output / "selection.json", dict(winner=winner, best_by_family=best, baseline_parity=parity,
        selected_configs={n: specs[n] for n in names}))
    # Fold-local permutations for family winners; held-out rows only, with original fitted models.
    importance = []
    error_rows = []
    for name in names:
        spec = specs[name]
        x = frame[config["views"][spec["view"]]]
        for fold in FOLDS:
            valid = frame.phase_7_partition.eq(fold).to_numpy()
            model = joblib.load(output / f"{name}_{fold}.joblib")
            xv = x.loc[valid].copy()
            base_ap = average_precision_score(y[valid], scores[name][valid])
            rng = np.random.default_rng(SEED)
            for column in xv.columns:
                drops = []
                for _ in range(3):
                    shuffled = xv.copy()
                    shuffled[column] = rng.permutation(shuffled[column].to_numpy())
                    drops.append(base_ap-average_precision_score(y[valid],model.predict_proba(shuffled)[:,1]))
                importance.append(dict(model=name,fold=fold,feature=column,ap_drop=float(np.mean(drops))))
        predicted = scores[name] >= summaries[name]["threshold"]
        for label, mask in {"TP":predicted&(y==1),"FP":predicted&(y==0),
                            "TN":~predicted&(y==0),"FN":~predicted&(y==1)}.items():
            for feature in config["views"]["full"]:
                error_rows.append(dict(model=name,outcome=label,feature=feature,n=int(mask.sum()),
                    median=float(frame.loc[mask,feature].median())))
        final = fit(spec,x,y,threads)
        joblib.dump(dict(model=final, features=list(x.columns), threshold=summaries[name]["threshold"],
                         spec=spec),output / f"{name}_all_inner.joblib", compress=3)
    pd.DataFrame(importance).to_csv(output / "permutation_importance.csv",index=False)
    pd.DataFrame(error_rows).to_csv(output / "error_profiles.csv",index=False)
    intervals = uncertainty(frame,scores,summaries,names)
    for path, sha in hashes.items():
        if digest(ROOT / path) != sha:
            raise ValueError("Frozen input changed during experiment")
    save(output / "results.json",dict(summaries=summaries,failures=failures,winner=winner,best=best,
        baseline_parity=parity,uncertainty=intervals, slices={n:slices(frame,scores[n],summaries[n]["threshold"]) for n in names},
        seconds=perf_counter()-start,planned=len(specs),completed=len(scores)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--threads", type=int, default=2, choices=range(1,5))
    parser.add_argument("--seconds", type=int, default=7200, choices=range(120,7201))
    args = parser.parse_args()
    if not args.run_id.replace("-","").replace("_","").isalnum():
        parser.error("Invalid run ID")
    with threadpool_limits(limits=args.threads):
        run(STUDIES / args.run_id,args.threads,args.seconds)
