"""SGCC development-only Optuna searches. Each outer test fold has its own studies."""
import argparse
import hashlib
import io
import json
import mmap
import platform
import re
import shutil
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from src.detection.research_phase_7_2a import (
    BASELINE, CACHE, FOLDS, SOURCE, STUDIES, digest, make_model, read, save,
)

PREVIOUS = STUDIES / "phase-7-2a-benchmark"
ROSTER = SOURCE / "sgcc_inner_predictions.csv"
BENCHMARK = PREVIOUS / "oof_predictions.csv"
CONFIG = PREVIOUS / "config.json"
INPUTS = {
    ROSTER: "22ec640a449c024684b77043da28d60677b6482cb44ead6ef5aaa3b3d6fb9314",
    BENCHMARK: "372286ab19f961ce883d9766e655d4600641009c84c659c5be790888e88b3a2d",
    CONFIG: "99595fdf5ffd063d42134e447eba0f9bb88c77d8a4e64ef918ca313cb2ea8015",
}
KEYS = ["consumer_id", "target_label", "history_group", "component", "phase_7_partition"]
TRIALS = {"lgb": 100, "xgb": 75, "cat": 30}
SCOPES = (*FOLDS, "development")
THREADS = 2
SEED = 7202


def verify_sources():
    for path, expected in INPUTS.items():
        if digest(path) != expected:
            raise ValueError(f"Changed development input {path.name}")


def select_profiles(cache, ids):
    """Read only allowlisted records from the ID-sorted, one-record-per-line feature store."""
    wanted = {key.encode("ascii") for key in ids}
    data = io.BytesIO()
    with cache.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as index:
        start = index.find(b"\n") + 1
        data.write(index[:start])
        while start < len(index):
            # Check the key before materializing any label, fingerprint or feature fields.
            key_end = index.find(b",", start)
            end = index.find(b"\n", start)
            if end == -1:
                end = len(index)
            if not start < key_end < end:
                raise ValueError("Invalid feature index")
            if index[start:key_end] in wanted:
                data.write(index[start:end + 1])
            start = end + 1
    fingerprint = hashlib.sha256(data.getbuffer()).hexdigest()
    data.seek(0)
    profiles = pd.read_csv(data, dtype={"consumer_id": str}, keep_default_na=False)
    return profiles, fingerprint


def audit_groups(frame):
    if frame.consumer_id.duplicated().any() or frame[KEYS].isna().any().any():
        raise ValueError("Invalid roster keys")
    if set(frame.phase_7_partition) != set(FOLDS):
        raise ValueError("Only the three frozen development folds are permitted")
    for key in ("history_group", "component"):
        if frame.groupby(key).phase_7_partition.nunique().gt(1).any():
            raise ValueError(f"{key} crosses development folds")
    for _, group in frame.groupby("phase_7_partition"):
        if set(group.target_label) != {0, 1}:
            raise ValueError("Both proxy classes required per fold")


def development():
    verify_sources()
    frame, previous = [pd.read_csv(path, usecols=KEYS, dtype={"consumer_id": str})[KEYS]
                       .sort_values("consumer_id").reset_index(drop=True) for path in (ROSTER, BENCHMARK)]
    pd.testing.assert_frame_equal(frame, previous)
    audit_groups(frame)
    counts = frame.groupby("phase_7_partition").target_label.agg(["size", "sum"])
    if counts.values.tolist() != [[7147, 604], [7136, 609], [7162, 652]]:
        raise ValueError("Development cohort changed")
    profiles, fingerprint = select_profiles(CACHE, frame.consumer_id)
    meta = KEYS[:3]
    pd.testing.assert_frame_equal(frame[meta], profiles[meta])
    columns = read(CONFIG)["views"]["full"]
    if profiles.exclusion.ne("").any() or len(columns) != 27 or set(columns) & set(KEYS):
        raise ValueError("Unexpected feature schema or excluded profiles")
    x = profiles[columns].apply(pd.to_numeric, errors="raise")
    if not (x.valid_days_count + x.missing_reading_count == 365).all():
        raise ValueError("Observation mask mismatch")
    if not x.zero_reading_count.between(0, x.valid_days_count).all():
        raise ValueError("Invalid observed-zero count")
    return frame, x, fingerprint


def partitions(frame, scope):
    if scope not in SCOPES:
        raise ValueError("Invalid scope")
    fold = frame.phase_7_partition.to_numpy()
    pool = fold != scope
    return [(key, np.flatnonzero(pool & (fold != key)), np.flatnonzero(fold == key))
            for key in FOLDS if key != scope]


def predict(model, x):
    if model.__class__.__module__.startswith("catboost"):
        return model.predict_proba(x, thread_count=THREADS)[:, 1]
    return model.predict_proba(x)[:, 1]


def train(family, params, x, y):
    # One thread for HGB matches its frozen reference and avoids a nested joblib pool.
    spec = {"family": family, "params": params}
    with threadpool_limits(limits=1 if family == "hgb" else THREADS):
        return make_model(spec, THREADS).fit(x, y)



def suggest(trial, family):
    rounds = trial.suggest_int("rounds", 120, 900, log=True)
    rate = trial.suggest_float("learning_rate", .012, .14, log=True)
    weight = trial.suggest_categorical("positive_weight", [1., 1.25, 1.75, 2.5, 4.])
    row = trial.suggest_float("subsample", .62, 1.)
    col = trial.suggest_float("columns", .6, 1.)
    penalty = trial.suggest_float("l2", .3, 80., log=True)
    if family == "cat":
        params = dict(iterations=rounds, learning_rate=rate, depth=trial.suggest_int("depth", 3, 7),
                      l2_leaf_reg=penalty, random_strength=trial.suggest_float("random_strength", .05, 4., log=True),
                      grow_policy=trial.suggest_categorical("policy", ["SymmetricTree", "Lossguide"]),
                      bootstrap_type="Bernoulli", subsample=row, rsm=col, scale_pos_weight=weight)
        if params["grow_policy"] == "Lossguide":
            params.update(max_leaves=trial.suggest_int("leaves", 6, 32),
                          min_data_in_leaf=trial.suggest_int("support", 10, 120, log=True))
        return params
    params = dict(n_estimators=rounds, learning_rate=rate, reg_lambda=penalty,
                  reg_alpha=trial.suggest_float("l1", 0., 5.), subsample=row,
                  colsample_bytree=col, scale_pos_weight=weight)
    if family == "lgb":
        params.update(num_leaves=trial.suggest_int("leaves", 5, 40, log=True), subsample_freq=1,
                      min_child_samples=trial.suggest_int("support", 15, 180, log=True),
                      max_depth=trial.suggest_categorical("depth", [-1, 3, 4, 5, 6, 8]))
    elif family == "xgb":
        params.update(max_depth=trial.suggest_int("depth", 2, 7),
                      min_child_weight=trial.suggest_float("support", 1., 40., log=True),
                      gamma=trial.suggest_float("gamma", 0., 3.))
    else:
        raise ValueError(f"Unknown family {family}")
    return params


# All nested studies start from fixed alternatives, without importing previous trial
# scores, thresholds, fold models or selection decisions. Development starts at the AP winner.
SHALLOW = dict(rounds=350, learning_rate=.05, positive_weight=1., subsample=1., columns=1., l2=5.)
LEAF = dict(rounds=800, learning_rate=.025, positive_weight=1., subsample=.75, columns=.75, l2=10.)
STARTS = {
    "lgb": [dict(SHALLOW, depth=4, leaves=15, support=40, l1=0.),
            dict(LEAF, depth=-1, leaves=15, support=60, l1=1.)],
    "xgb": [dict(SHALLOW, depth=3, support=5., gamma=0., l1=0.),
            dict(LEAF, depth=4, support=8., gamma=0., l1=1.)],
    "cat": [dict(SHALLOW, rounds=400, depth=4, random_strength=1., policy="SymmetricTree"),
            dict(LEAF, columns=.8, depth=6, policy="Lossguide", leaves=31, support=30, random_strength=2.)],
}


def warm_starts(family, scope):
    seeds = STARTS[family]
    if scope == "development" and family in ("cat", "lgb"):
        return list(reversed(seeds))
    return seeds


class Pause(Exception):
    """Controlled resource stop between fits."""


class Budget:
    def __init__(self, out, seconds):
        import psutil
        self.out = out
        self.path = out / "resources.json"
        self.started = perf_counter()
        self.limit = seconds
        self.memory = psutil.virtual_memory
        self.info = read(self.path) if self.path.exists() else {
            "elapsed": 0., "threads": THREADS, "ram": self.memory().total,
            "logical": psutil.cpu_count(), "physical": psutil.cpu_count(False),
            "initial_free": self.memory().available, "min_free": self.memory().available,
        }
        self.prior = self.info["elapsed"]

    def record(self, status):
        available = self.memory().available
        elapsed = self.prior + perf_counter() - self.started
        self.info.update(status=status, elapsed=elapsed, limit=self.limit,
                         min_free=min(available, self.info["min_free"]))
        save(self.path, self.info)

    def check(self, reserve=120):
        if (self.prior + perf_counter() - self.started + reserve >= self.limit
                or self.memory().available < 900 * 2**20 or shutil.disk_usage(self.out).free < 512 * 2**20):
            raise Pause("Time, free RAM or disk reserve reached")


def checkpoint(path, **arrays):
    temp = path.with_suffix(".tmp.npz")
    np.savez(temp, **arrays)
    temp.replace(path)


def save_model(path, model, columns, params):
    temp = path.with_suffix(".tmp")
    joblib.dump({"model": model, "features": list(columns), "params": params}, temp, compress=3)
    temp.replace(path)


def trial_scores(path, family, params, splits, x, y, budget):
    """Persist validation scores in split order. A partial trial resumes at its next fit."""
    key = json.dumps(params, sort_keys=True)
    scores, seconds = [], []
    if path.exists():
        with np.load(path) as saved:
            if saved["config"].item() != key:
                raise ValueError("Checkpoint search parameters changed")
            seconds = saved["seconds"].tolist()
            scores = [saved[f"score_{i}"] for i in range(len(seconds))]
    for i, (fold, train_idx, valid_idx) in enumerate(splits):
        if i < len(scores):
            continue
        budget.check()
        tick = perf_counter()
        model = train(family, params, x.iloc[train_idx], y[train_idx])
        values = predict(model, x.iloc[valid_idx])
        if not np.isfinite(values).all() or np.any((values < 0) | (values > 1)):
            raise ValueError(f"Invalid predictions on {fold}")
        scores.append(values)
        seconds.append(perf_counter() - tick)
        checkpoint(path, config=key, seconds=seconds, **{f"score_{j}": s for j, s in enumerate(scores)})
    return np.concatenate(scores), seconds


def optimize(storage, folder, family, scope, splits, x, y, budget):
    import optuna
    from optuna.trial import TrialState

    name = f"{family}_{scope}"
    study = optuna.create_study(storage=storage, study_name=name, direction="maximize", load_if_exists=True)
    starts = warm_starts(family, scope)
    seed = SEED + list(TRIALS).index(family) * 10000 + SCOPES.index(scope) * 1000
    ordered = np.concatenate([valid for _, _, valid in splits])
    done = len(study.get_trials(states=(TrialState.COMPLETE,)))
    running = study.get_trials(states=(TrialState.RUNNING,))
    while done < TRIALS[family]:
        budget.check()
        if running:
            trial = running.pop()
            if "model" not in trial.user_attrs:
                study.tell(trial.number, state=TrialState.FAIL)
                continue
            params = trial.user_attrs["model"]
        else:
            # Seed by completed trial index so process restarts do not reset the TPE trajectory.
            study.sampler = optuna.samplers.TPESampler(seed=seed + done, n_startup_trials=8)
            if done < len(starts) and not study.get_trials(states=(TrialState.WAITING,)):
                study.enqueue_trial(starts[done])
            trial = study.ask()
            params = suggest(trial, family)
            trial.set_user_attr("model", params)
        path = folder / f"trial_{trial.number}.npz"
        score, times = trial_scores(path, family, params, splits, x, y, budget)
        ap = float(average_precision_score(y[ordered], score))
        study.tell(trial.number, ap)
        done += 1
        budget.record(f"{name} {done}")
        if done <= 2 or done % 10 == 0 or done == TRIALS[family]:
            print(f"{name} {done}/{TRIALS[family]} AP={ap:.6f} best={study.best_value:.6f} "
                  f"fit={sum(times):.1f}s elapsed={budget.info['elapsed']:.0f}s", flush=True)

    history = []
    for trial in study.trials:
        entry = dict(number=trial.number, state=trial.state.name, ap=trial.value, suggestions=trial.params,
                     model=trial.user_attrs.get("model"))
        if trial.state == TrialState.COMPLETE:
            with np.load(folder / f"trial_{trial.number}.npz") as saved:
                entry["seconds"] = saved["seconds"].tolist()
                entry["fold_ap"] = {fold: float(average_precision_score(y[idx], saved[f"score_{i}"]))
                                    for i, (fold, _, idx) in enumerate(splits)}
        history.append(entry)
    save(folder / "history.json", history)
    return study.best_trial.user_attrs["model"], study.best_trial.number


def fit_scope(folder, family, scope, frame, x, storage, budget):
    if (folder / "complete.json").exists():
        return
    folder.mkdir(exist_ok=True)
    splits = partitions(frame, scope)
    y = frame.target_label.to_numpy(dtype=int)
    if family == "hgb":
        params = read(CONFIG)["specs"][BASELINE]["params"]
        number = 0
    else:
        params, number = optimize(storage, folder, family, scope, splits, x, y, budget)
    pred, seconds = trial_scores(folder / f"trial_{number}.npz", family, params, splits, x, y, budget)
    pool = np.concatenate([valid for _, _, valid in splits])
    test = np.flatnonzero(frame.phase_7_partition.to_numpy() == scope)
    budget.check(reserve=60)
    started = perf_counter()
    train_idx = np.sort(pool)
    model = train(family, params, x.iloc[train_idx], y[train_idx])
    outer = predict(model, x.iloc[test]) if len(test) else np.array([])
    save_model(folder / "model.joblib", model, x.columns, params)
    checkpoint(folder / "scores.npz", pool=pool, inner=pred, test=test, outer=outer)
    save(folder / "complete.json", dict(family=family, scope=scope, trial=number, params=params,
         fit_seconds=perf_counter() - started, inner_ap=float(average_precision_score(y[pool], pred)),
         model_hash=digest(folder / "model.joblib"), scores_hash=digest(folder / "scores.npz")))
    budget.record(f"{family}_{scope} refit")


def run(out, seconds=14400):
    import optuna
    if out.exists() and not (out / "protocol.json").exists():
        raise ValueError("Run ID already used outside Phase 7.2B")
    frame, x, fingerprint = development()
    if fingerprint != "a995020bf1614dcca86707ddfbb60407f62e9e0e9cff14acdd21b8ac6e623d08":
        raise ValueError("Selected development profiles changed")
    protocol = dict(profiles=fingerprint, sources={p.name: h for p, h in INPUTS.items()},
                    runner=digest(Path(__file__)), seed=SEED, threads=THREADS, trials=TRIALS,
                    python=platform.python_version(), columns=list(x.columns),
                    versions={p: version(p) for p in ["optuna", "numpy", "pandas", "scikit-learn", "joblib",
                                                       "xgboost", "lightgbm", "catboost", "sqlalchemy"]})
    if out.exists() and read(out / "protocol.json") != protocol:
        raise ValueError("Resume protocol changed")
    out.mkdir(exist_ok=True)
    save(out / "protocol.json", protocol)
    budget = Budget(out, seconds)
    budget.record("initializing")
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    storage = optuna.storages.RDBStorage(f"sqlite:///{(out / 'studies.sqlite3').as_posix()}")
    try:
        for family in ("hgb", *TRIALS):
            for scope in SCOPES:
                fit_scope(out / f"{family}_{scope}", family, scope, frame, x, storage, budget)
        verify_sources()
        budget.record("complete")
    except (Pause, KeyboardInterrupt, MemoryError) as exc:
        budget.record(f"paused: {type(exc).__name__}")
        print("Paused with completed folds saved", exc, flush=True)
    finally:
        storage.remove_session()


def run_path(name):
    if not re.fullmatch(r"phase-7-2b-[A-Za-z0-9_-]+", name):
        raise ValueError("Use a new phase-7-2b- run ID or resume a matching study")
    return STUDIES / name


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--seconds", type=int, default=14400)
    args = parser.parse_args()
    if not 60 <= args.seconds <= 14400:
        parser.error("Use a cumulative budget from 60 to 14400 seconds")
    with threadpool_limits(limits=THREADS):
        run(run_path(args.run_id), args.seconds)
