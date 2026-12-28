"""Training-partition specific, losslessly packed MiniROCKET checkpoints."""
import argparse
import gc
import platform
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from numba import set_num_threads
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_rocket as mr
from src.detection.research_phase_7_2a import FOLDS, digest, read, save
from src.detection.research_phase_7_2b import Budget, audit_groups, checkpoint

THREADS = 4
LIMIT = 10800
SCOPES = ("0", "1", "2", "12", "02", "01")
PRIMARY = ("absolute", "mask", "shape", *(f"shuffle{s}" for s in data.SHUFFLES))
LONG = ("absolute", "mask", "shuffle731")
PLAN = {"year": {365: PRIMARY}, "common": {365: LONG, 730: LONG, 1035: LONG, "pad": ("absolute", "mask")}}


def cohort(frame, name):
    eligible = frame.eligible_365 if name == "year" else frame.eligible_1035
    subset = frame[eligible & ~frame.quarantine].copy()
    audit_groups(subset)
    if subset.groupby("audit_group").phase_7_partition.nunique().gt(1).any():
        raise ValueError("Unquarantined history link")
    return subset


def split(frame, scope):
    if scope not in SCOPES:
        raise ValueError("Bad training split")
    selected = frame.phase_7_partition.isin([FOLDS[int(c)] for c in scope]).to_numpy()
    return np.flatnonzero(selected), np.flatnonzero(~selected)


def window(matrix, ids, width):
    if width == "pad":
        raw = np.full((len(ids), 1035), np.nan)
        raw[:, -365:] = matrix[ids, -365:]
        return raw
    return matrix[ids, -width:]


def supports(rocket):
    widths = []
    for j, (d, count) in enumerate(zip(rocket.dilations, rocket.counts)):
        trim = (np.arange(84) + j) % 2
        widths.extend(np.repeat(rocket.width - 8*d*trim, count))
    return np.array(widths, np.float32)


def pack(rocket, matrix):
    widths = supports(rocket)
    counts = np.rint(matrix * widths).astype(np.uint16)
    if not np.array_equal(matrix, counts / widths):
        raise ValueError("Activation counts did not round-trip")
    return counts


def save_fit(path, fit):
    temp = path.with_suffix(".tmp")
    joblib.dump(fit, temp, compress=2)
    temp.replace(path)


def paths(folder, mode):
    return tuple(folder / (mode + ext) for ext in (".joblib", ".npz", ".json"))


def verify(folder, mode):
    model, arrays, state = paths(folder, mode)
    info = read(state)
    if digest(model) != info["model"] or digest(arrays) != info["arrays"]:
        raise ValueError(f"Damaged checkpoint {model}")
    return info


def unpack(folder, mode, train):
    model, arrays, _ = paths(folder, mode)
    verify(folder, mode)
    rocket = joblib.load(model)
    with np.load(arrays, allow_pickle=False) as saved:
        np.testing.assert_array_equal(saved["train"], train)
        features = saved["counts"] / supports(rocket)
    return rocket, features


def build(folder, mode, raw, ids, train):
    model, arrays, state = paths(folder, mode)
    if state.exists():
        return verify(folder, mode)
    start = perf_counter()
    rocket = mr.fit_rocket(raw[train], mode, ids[train])
    middle = perf_counter()
    features = rocket.transform(raw, ids)
    end = perf_counter()
    counts = pack(rocket, features)
    save_fit(model, rocket)
    checkpoint(arrays, train=train, counts=counts)
    info = dict(mode=mode, width=rocket.width, rows=len(ids), train_rows=len(train),
                model=digest(model), arrays=digest(arrays), fit_s=middle-start, transform_s=end-middle,
                seconds=perf_counter()-start, **mr.memory())
    save(state, info)
    print(folder.name, mode, round(info["seconds"], 2), "s", round(info["peak_mib"]), "MiB", flush=True)
    return info


def protocol(out):
    before = read(out / "benchmark.json")
    if before["source"] != digest(Path(mr.__file__)) or before["audit"] != digest(out / "audit.json"):
        raise ValueError("Re-run benchmark on matching inputs")
    return dict(source=digest(Path(__file__)), benchmark=digest(out / "benchmark.json"),
                python=platform.python_version(), versions={p: version(p) for p in (
                    "numpy", "scipy", "numba", "llvmlite", "pandas", "scikit-learn", "lightgbm",
                    "joblib", "threadpoolctl", "psutil")}, threads=THREADS, seed=mr.SEED,
                features=mr.PER_KERNEL*84, scopes=list(SCOPES),
                plan={key: {str(w): list(m) for w,m in windows.items()} for key,windows in PLAN.items()})


def run(out):
    set_num_threads(THREADS)
    config = protocol(out)
    frozen = out / "representations.json"
    if frozen.exists() and read(frozen) != config:
        raise ValueError("Changed transform protocol")
    save(frozen, config)
    budget = Budget(out, LIMIT)
    budget.info["threads"] = THREADS
    frame, _, _, matrix = data.load(out)
    for name, windows in PLAN.items():
        subset = cohort(frame, name)
        ids = subset.index.to_numpy()
        print(name, subset.groupby("phase_7_partition")[["target_label","missed"]].agg(["size","sum"]), flush=True)
        for width, modes in windows.items():
            raw = window(matrix, ids, width)
            for scope in SCOPES:
                train, _ = split(subset, scope)
                folder = out / "bank" / f"{name}_{width}_{scope}"
                folder.mkdir(parents=True, exist_ok=True)
                for mode in modes:
                    budget.check()
                    build(folder, mode, raw, ids, train)
                    budget.record("transforming")
            del raw
            gc.collect()
    budget.record("transforms complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    with threadpool_limits(limits=THREADS):
        run(data.run_path(parser.parse_args().run_id))
