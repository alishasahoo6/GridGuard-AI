"""Nested, frozen-fold MiniROCKET study. No production scoring imports or writes."""
import argparse
import gc
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from numba import set_num_threads
from scipy.linalg import solve
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_rocket as mr
from src.detection.research_phase_7_2a import FOLDS, digest, make_model, read, save
from src.detection.research_phase_7_2b import Budget, CONFIG, checkpoint
from src.detection.research_phase_7_2b_evaluation import cutoff

# Penalty on mean squared error, so refitting on two folds keeps the same convention.
LAMBDAS = (.001, .01, .1, 1., 10., 100.)
FIXED = "fixed_72a"
GAPS = (7, 30, 90)
GAP_SEED = 7308
TREE = read(CONFIG)["specs"]["lgb_full_leaves"]
ROLLS = {"12": "0", "02": "1", "01": "2"}


def specifications(cohort, width):
    # Each channel gets the identical bank, including when paired with the 27 summaries.
    arms = {"combined": ("absolute", "mask"), "mask": ("mask",),
            "combined_stats": ("absolute", "mask", "stats")}
    if width != "pad":
        arms.update(values=("absolute",), shuffle731=("shuffle731", "mask"),
                    shuffle731_stats=("shuffle731", "mask", "stats"),
                    tree=("absolute", "mask", "stats"))
    if width == 365:
        arms.update(stats=("stats",), fixed_72a=("stats",), mask_stats=("mask", "stats"))
    if cohort == "year":
        arms.update(shape=("shape",), shape_mask=("shape", "mask"),
                    shape_mask_stats=("shape", "mask", "stats"),
                    tree_mask=("mask", "stats"), tree_shuffle731=("shuffle731", "mask", "stats"))
        for seed in data.SHUFFLES[1:]:
            mode = f"shuffle{seed}"
            arms[mode] = (mode, "mask")
            arms[mode + "_stats"] = (mode, "mask", "stats")
    return arms


def is_tree(arm):
    return arm == FIXED or arm.startswith("tree")


def ridge_path(x, y, penalties):
    """Primal L2 classifier, 0/1 targets, unpenalized intercept, pooled training moments."""
    z = np.array(x, dtype=np.float64, copy=True, order="C")
    mean, std = z.mean(axis=0), z.std(axis=0)
    std[std < 1e-12] = 1.
    z -= mean
    z /= std
    bias = float(y.mean())
    cross = z.T @ (y - bias)
    gram = z.T @ z
    del z
    diagonal = gram.diagonal().copy()
    path = []
    for penalty in penalties:
        np.fill_diagonal(gram, diagonal + len(y)*penalty)
        coef = solve(gram, cross, assume_a="pos", check_finite=True)
        path.append(dict(mean=mean, scale=std, bias=bias, coef=coef, penalty=penalty))
    return path


def fit(arm, x, y, penalties):
    if is_tree(arm):
        return [make_model(TREE, bank.THREADS).fit(x, y)]
    return ridge_path(x, y, penalties)


def predict(model, x):
    if isinstance(model, dict):
        # Algebraically fold training-only scaling into the coefficient vector.
        weights = model["coef"] / model["scale"]
        return x @ weights + (model["bias"] - model["mean"] @ weights)
    return model.booster_.predict(x, num_threads=bank.THREADS)


def design(features, channels, rows):
    if len(channels) == 1:
        return features[channels[0]][rows]
    return np.column_stack([features[c][rows] for c in channels])


def choose_inner(y, fold, outer, predictions, grid):
    """Use only the two directions of the inner split. Each dict value is (row ids, path)."""
    pool = np.flatnonzero(fold != outer)
    scores = np.full((len(y), len(grid)), np.nan)
    for source in sorted(set(fold[pool])):
        valid = np.flatnonzero((fold != source) & (fold != outer))
        ids, matrix = predictions[source]
        pos = np.searchsorted(ids, valid)
        np.testing.assert_array_equal(ids[pos], valid)
        scores[valid] = matrix[pos]
    scores = scores[pool]
    if not np.isfinite(scores).all():
        raise ValueError("Incomplete inner predictions")
    aps = [float(average_precision_score(y[pool], s)) for s in scores.T]
    best = int(np.argmax(aps))
    return dict(grid=list(grid), ap=aps, selected=grid[best],
                threshold=cutoff(y[pool], scores[:, best]), inner_ap=aps[best])


def fold_policy(folder, frame, scope, arms):
    y = frame.target_label.to_numpy()
    fold = frame.phase_7_partition.str[-1].to_numpy()
    excluded = ROLLS[scope]
    predictions = {arm: {} for arm in arms}
    for source in scope:
        for arm in arms:
            path = folder / source / arm
            verify_fit(path, False)
            with np.load(path.with_suffix(".npz"), allow_pickle=False) as saved:
                predictions[arm][source] = saved["valid"], saved["scores"]
    return {arm: choose_inner(y, fold, excluded, predictions[arm],
                              (None,) if is_tree(arm) else LAMBDAS) for arm in arms}


def verify_fit(path, outer):
    info = read(path.with_suffix(".json"))
    if digest(path.with_suffix(".npz")) != info["predictions"]:
        raise ValueError(f"Predictions changed at {path}")
    if outer and digest(path.with_suffix(".joblib")) != info["bundle"]:
        raise ValueError(f"Model changed at {path}")
    return info


def fit_one(path, arm, channels, data_map, transforms, train, valid, y, policy, names):
    start = perf_counter()
    outer = policy is not None
    if path.with_suffix(".json").exists():
        return verify_fit(path, outer)
    choices = [policy["selected"]] if outer else LAMBDAS
    models = fit(arm, design(data_map, channels, train), y[train], choices)
    valid_x = design(data_map, channels, valid)
    scores = np.column_stack([predict(model, valid_x) for model in models])
    if not np.isfinite(scores).all():
        raise ValueError("Nonfinite fitted predictions")
    result = dict(channels=list(channels), columns=valid_x.shape[1], train=len(train), test=len(valid))
    if outer:
        bundle = dict(model=models[0], channels=channels, transforms={ch: transforms[ch] for ch in channels
                      if ch != "stats"}, decision=policy, stat_columns=names if "stats" in channels else [])
        model_path = path.with_suffix(".joblib")
        bank.save_fit(model_path, bundle)
        result["bundle"] = digest(model_path)
    checkpoint(path.with_suffix(".npz"), valid=valid, train=train, scores=scores)
    result.update(predictions=digest(path.with_suffix(".npz")), seconds=perf_counter()-start, **mr.memory())
    save(path.with_suffix(".json"), result)
    print(path.parent.parent.name, path.parent.name, arm, f"{result['seconds']:.2f}s",
          round(result["peak_mib"]), "MiB", flush=True)
    return result


def train_study(out, name, width, frame, profiles, budget):
    study = f"{name}_{width}"
    folder = out / "fits" / study
    arms = specifications(name, width)
    y = frame.target_label.to_numpy()
    raw_stats = profiles.loc[frame.index].to_numpy(dtype=np.float64)
    for scope in bank.SCOPES:
        train, valid = bank.split(frame, scope)
        target = folder / scope
        target.mkdir(exist_ok=True, parents=True)
        policy = None
        if scope in ROLLS:
            policy = fold_policy(folder, frame, scope, arms)
            save(target / "policy.json", policy)
        features = {"stats": raw_stats}
        transforms = {}
        source = out / "bank" / f"{study}_{scope}"
        for arm, channels in arms.items():
            budget.check()
            if (target / f"{arm}.json").exists():
                verify_fit(target / arm, scope in ROLLS)
                continue
            for ch in channels:
                if ch not in features:
                    transforms[ch], features[ch] = bank.unpack(source, ch, train)
            fit_one(target / arm, arm, channels, features, transforms, train, valid, y,
                    policy[arm] if policy else None, list(profiles.columns))
            budget.record("fitting")
        del features, transforms
        gc.collect()


def config(out):
    if read(out / "representations.json") != bank.protocol(out):
        raise ValueError("Bank protocol changed")
    return dict(runner=digest(Path(__file__)), transforms=digest(out / "representations.json"),
                tree=TREE, penalties=list(LAMBDAS), gap_lengths=list(GAPS), gap_seed=GAP_SEED,
                prior=data.PRIOR_HASH, profiles=data.PROFILE_HASH,
                studies={f"{name}_{width}": {k: list(v) for k, v in specifications(name, width).items()}
                         for name, windows in bank.PLAN.items() for width in windows})


def run(out):
    set_num_threads(bank.THREADS)
    budget = Budget(out, bank.LIMIT)
    frozen = out / "config.json"
    current = config(out)
    if frozen.exists() and read(frozen) != current:
        raise ValueError("Cannot mix training protocols")
    if budget.info["status"] not in ("transforms complete", "fitting", "fits complete"):
        raise ValueError("Complete the transform stage first")
    save(frozen, current)
    frame, profiles, _, _ = data.load(out)
    for name, windows in bank.PLAN.items():
        subset = bank.cohort(frame, name)
        for width in windows:
            train_study(out, name, width, subset, profiles, budget)
    budget.record("fits complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    with threadpool_limits(limits=bank.THREADS):
        run(data.run_path(parser.parse_args().run_id))
