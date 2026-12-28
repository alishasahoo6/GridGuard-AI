"""Read-only reconciliation of the Phase 7.2B SQLite, history and score checkpoints."""

import json
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from src.detection import research_phase_7_2b as search


def study_rows(database, name):
    """Use the pinned Optuna 4.6 schema without opening the database for writes."""
    return database.execute("""
        SELECT t.number, t.state, v.value, a.value_json
        FROM studies s JOIN trials t USING (study_id)
        JOIN study_directions d ON d.study_id = s.study_id AND d.objective = 0
        LEFT JOIN trial_values v ON v.trial_id = t.trial_id AND v.objective = 0
        LEFT JOIN trial_user_attributes a ON a.trial_id = t.trial_id AND a.key = 'model'
        WHERE s.study_name = ? AND d.direction = 'MAXIMIZE'
        ORDER BY t.number
    """, (name,)).fetchall()


def read_trial(path, params, splits, y):
    with np.load(path, allow_pickle=False) as saved:
        if json.loads(saved["config"].item()) != params or len(saved["seconds"]) != len(splits):
            raise ValueError(f"Wrong or incomplete model checkpoint at {path}")
        predictions = []
        aps = {}
        for i, (fold, _, validation) in enumerate(splits):
            scores = saved[f"score_{i}"]
            if scores.shape != validation.shape or not ((0 <= scores) & (scores <= 1)).all():
                raise ValueError(f"Invalid scores at {path} in {fold}")
            aps[fold] = float(average_precision_score(y[validation], scores))
            predictions.append(scores)
        return np.concatenate(predictions), aps, saved["seconds"].tolist()


def audit_study(database, folder, family, scope, splits, y):
    import optuna

    rows = study_rows(database, folder.name)
    history = search.read(folder / "history.json")
    pool = np.concatenate([valid for _, _, valid in splits])
    starts = search.warm_starts(family, scope)
    # Recreate an uninterrupted trajectory from completed objectives only. This
    # checks the seed schedule and TPE state across SQLite restarts without fits.
    replay = optuna.create_study(direction="maximize")
    seed = search.SEED + list(search.TRIALS).index(family) * 10000 + search.SCOPES.index(scope) * 1000
    for start in starts:
        replay.enqueue_trial(start)
    done = []
    for (number, state, ap, model), entry in zip(rows, history, strict=True):
        if (number, state, ap) != (entry["number"], entry["state"], entry["ap"]):
            raise ValueError(f"History disagrees with SQLite at {folder.name} trial {number}")
        if state == "FAIL":
            continue
        if state != "COMPLETE":
            raise ValueError(f"Study incomplete at {folder.name} trial {number}")
        replay.sampler = optuna.samplers.TPESampler(seed=seed + len(done), n_startup_trials=8)
        trial = replay.ask()
        params = search.suggest(trial, family)
        if trial.params != entry["suggestions"]:
            raise ValueError(f"Sampler diverged at {folder.name} trial {number}")
        if params != json.loads(model) or params != entry["model"]:
            raise ValueError(f"Model mismatch at {folder.name} trial {number}")
        pred, fold_ap, seconds = read_trial(folder / f"trial_{number}.npz", params, splits, y)
        if fold_ap != entry["fold_ap"] or seconds != entry["seconds"] or average_precision_score(y[pool], pred) != ap:
            raise ValueError(f"Checkpoint mismatch at {folder.name} trial {number}")
        replay.tell(trial, ap)
        done.append(entry)

    if len(done) != search.TRIALS[family]:
        raise ValueError(f"Unexpected trial count for {folder.name}")
    best = max(done, key=lambda t: t["ap"])
    info = search.read(folder / "complete.json")
    if (info["family"], info["scope"], info["trial"], info["params"], info["inner_ap"]) != (
            family, scope, best["number"], best["model"], best["ap"]):
        raise ValueError(f"Wrong AP winner for {folder.name}")
    times = np.concatenate([t["seconds"] for t in done])
    unweighted = [t for t in done if t["model"]["scale_pos_weight"] == 1.]
    return dict(study=folder.name, seed=seed, complete=len(done), failed=len(rows) - len(done),
                inner_fits=len(times), fit_seconds=float(times.sum()), median_seconds=float(np.median(times)),
                max_seconds=float(times.max()), unweighted=len(unweighted),
                best_unweighted_ap=max(t["ap"] for t in unweighted),
                best_start_ap=max(t["ap"] for t in done[:len(starts)]),
                best_trial=best["number"], best_ap=best["ap"], weight=best["model"]["scale_pos_weight"])


def audit_studies(out, frame):
    y = frame.target_label.to_numpy()
    uri = (out / "studies.sqlite3").resolve().as_uri() + "?mode=ro"
    studies = []
    with closing(sqlite3.connect(uri, uri=True)) as database:
        if database.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid SQLite study database")
        for family in search.TRIALS:
            for scope in search.SCOPES:
                folder = out / f"{family}_{scope}"
                studies.append(audit_study(database, folder, family, scope, search.partitions(frame, scope), y))
    return studies


def profile_collisions(frame, x):
    """Assess what a deterministic 365-day representation could distinguish."""
    if not frame.index.equals(x.index):
        raise ValueError("Misaligned profiles")
    profile = x.groupby(list(x.columns), sort=False, dropna=False).ngroup()
    if profile.groupby(frame.history_group).nunique().gt(1).any():
        raise ValueError("Inconsistent features for identical histories")
    labels = frame.target_label
    summaries = {}
    for key, group in (("profiles", profile), ("histories", frame.history_group)):
        stats = labels.groupby(group).agg(["size", "sum"])
        mixed = stats[(stats["sum"] > 0) & (stats["sum"] < stats["size"])]
        summaries[key] = dict(distinct=len(stats), mixed_groups=len(mixed),
                              mixed_rows=int(mixed["size"].sum()), mixed_positives=int(mixed["sum"].sum()),
                              minimum_errors=int(np.minimum(mixed["sum"], mixed["size"] - mixed["sum"]).sum()))
    different = frame.history_group.groupby(profile).transform("nunique") > 1
    summaries.update(shared_profiles=int(profile[different].nunique()), shared_rows=int(different.sum()),
                     shared_positives=int(labels[different].sum()))
    return summaries
