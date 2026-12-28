"""Paired calendar block deletions applied only to held-out development histories."""
import argparse
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from numba import set_num_threads
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a as study
from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_rocket as mr
from src.detection.research_phase_7_2a import read, save, digest
from src.detection.research_phase_7_2b import Budget, checkpoint
from src.features.consumer_profiles import extract_consumer_profiles_from_matrix

ARMS = (study.FIXED, "values", "mask", "combined", "shape_mask", "combined_stats", "tree_mask", "tree")


def perturb(raw, positions, length):
    if not 0 < length <= raw.shape[1] or len(positions) != len(raw):
        raise ValueError("Invalid gap")
    starts = np.floor(positions * (raw.shape[1] - length + 1)).astype(int)
    if (starts < 0).any() or (starts + length > raw.shape[1]).any():
        raise ValueError("Gap outside window")
    out = raw.copy()
    out[np.arange(len(out))[:, None], starts[:, None] + np.arange(length)] = np.nan
    return out, starts


def compute_profiles(raw, ids, columns):
    x = extract_consumer_profiles_from_matrix(
        ids.tolist(), raw, dates=data.CALENDAR[-365:].to_pydatetime())
    return x[columns].to_numpy(dtype=np.float64)


def score_gap(folder, scope, ids, valid, raw, stats, columns):
    result, features = {}, {"stats": stats}
    owners = {}
    for arm in ARMS:
        path = folder / scope / arm
        study.verify_fit(path, True)
        bundle = joblib.load(path.with_suffix(".joblib"))
        if bundle["stat_columns"] and bundle["stat_columns"] != columns:
            raise ValueError("Unexpected summary schema")
        for ch, rocket in bundle["transforms"].items():
            if ch not in features:
                features[ch] = rocket.transform(raw, ids)
                owners[ch] = rocket
            else:
                first = owners[ch]
                if (first.center, first.scale) != (rocket.center, rocket.scale):
                    raise ValueError("Changed centering")
                np.testing.assert_array_equal(first.biases, rocket.biases)
        scores = study.predict(bundle["model"], study.design(features, bundle["channels"], slice(None)))
        if len(scores) != len(valid) or not np.isfinite(scores).all():
            raise ValueError("Invalid perturbed predictions")
        result[arm] = scores
    return result


def run(out):
    set_num_threads(bank.THREADS)
    budget = Budget(out, bank.LIMIT)
    if read(out / "config.json") != study.config(out) or budget.info["status"] not in (
            "fits complete", "gap assessment", "gap scores complete"):
        raise ValueError("Complete matching fits first")
    membership, x, _, matrix = data.load(out)
    subset = bank.cohort(membership, "year")
    ids = subset.index.to_numpy()
    columns = list(x.columns)
    raw = matrix[ids, -365:]
    # Check the identical production-independent offline extractor before perturbing.
    np.testing.assert_allclose(compute_profiles(raw, ids, columns), x.iloc[ids].to_numpy(), rtol=0, atol=1e-10)
    fractions = np.random.default_rng(study.GAP_SEED).random(len(membership))[ids]
    folder = out / "gaps"
    folder.mkdir(exist_ok=True)
    state = folder / "config.json"
    config = dict(study=digest(out / "config.json"), source=digest(Path(__file__)), arms=list(ARMS),
                  extractor=digest(Path(data.ROOT) / "src/features/consumer_profiles.py"))
    if state.exists() and read(state) != config:
        raise ValueError("Perturbation protocol changed")
    save(state, config)
    for length in study.GAPS:
        changed, starts = perturb(raw, fractions, length)
        removed = np.isfinite(raw).sum(axis=1) - np.isfinite(changed).sum(axis=1)
        for scope in study.ROLLS:
            budget.check()
            path = folder / f"gap{length}_{scope}.npz"
            if path.with_suffix(".json").exists():
                if digest(path) != read(path.with_suffix(".json"))["sha256"]:
                    raise ValueError("Gap scores changed")
                continue
            tick = perf_counter()
            _, valid = bank.split(subset, scope)
            stats = compute_profiles(changed[valid], ids[valid], columns)
            scores = score_gap(out / "fits/year_365", scope, ids[valid], valid, changed[valid], stats, columns)
            checkpoint(path, valid=valid, starts=starts[valid], removed=removed[valid], **scores)
            info = dict(seconds=perf_counter()-tick, sha256=digest(path), **mr.memory())
            save(path.with_suffix(".json"), info)
            print(path.name, info, flush=True)
            budget.record("gap assessment")
    budget.record("gap scores complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    with threadpool_limits(limits=bank.THREADS):
        run(data.run_path(parser.parse_args().run_id))
