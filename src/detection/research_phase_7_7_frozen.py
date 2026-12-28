"""Load only verified Phase 7.3 artifacts. No updates or new calibration."""
from importlib.metadata import version
import io
import platform
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import psutil

from src.detection import research_phase_7_7_audit as audit
from src.detection.research_data import FEATURES
from src.detection.research_phase_7_2a import ROOT, digest, read
from src.features.consumer_profiles import extract_consumer_profiles_from_matrix

LOCK = ROOT / "config/phase_7_7_frozen.json"
LOCK_DIGEST = "54ac177cbb2aab9bbb31d086c54b9830c28666de33241ac23a6e3645b2fffc77"
TRACKS = {365: "year", 1035: "common"}
MODELS = ("rocket", "clean", "robust")


def verify():
    if digest(LOCK) != LOCK_DIGEST:
        raise ValueError("Phase 7.7 freeze changed")
    lock = read(LOCK)
    if lock["python"] != platform.python_version() or lock["features"] != list(FEATURES):
        raise ValueError("Interpreter or summary schema changed")
    for name, expected in lock["packages"].items():
        if version(name) != expected:
            raise ValueError(f"Version drift: {name}")
    for name, expected in lock["files"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Input drift: {name}")
    return lock


def checked_bytes(path, lock):
    import hashlib
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != lock["files"][path.relative_to(ROOT).as_posix()]:
        raise ValueError("Checkpoint drift")
    return io.BytesIO(data)


def profiles(raw, dates):
    if len(dates) != 365 or raw.shape[1] not in TRACKS:
        raise ValueError("Expected 365 terminal calendar dates")
    x = extract_consumer_profiles_from_matrix(
        list(range(len(raw))), raw[:, -365:], dates=dates.to_pydatetime())
    if list(x.columns) != ["consumer_id", *FEATURES] or not np.isfinite(x[list(FEATURES)]).all().all():
        raise ValueError("Invalid summary matrix")
    return x[list(FEATURES)]


def load_models(lock, width, scope):
    import torch
    from numba import set_num_threads
    from src.detection import research_phase_7_3b as cnn

    set_num_threads(4)
    name = TRACKS[width]
    policy = lock["policies"][f"{width}_{scope}"]
    path = audit.A / f"fits/{name}_{width}/{scope}/tree.joblib"
    tree = joblib.load(checked_bytes(path, lock))
    if (list(tree["channels"]) != ["absolute", "mask", "stats"] or
            tree["stat_columns"] != list(FEATURES) or
            tree["decision"]["threshold"] != policy["rocket"] or
            tree["model"].n_features_in_ != 2043 or
            any(tree["transforms"][mode].mode != mode or tree["transforms"][mode].width != width
                for mode in ("absolute", "mask"))):
        raise ValueError("Frozen tree schema or policy drift")
    nets = {}
    for arm in ("clean", "robust"):
        spec = policy[arm]
        path = audit.B / name / spec["arm"] / scope / "model.pt"
        result = torch.load(checked_bytes(path, lock), weights_only=True, map_location="cpu")
        if (result["stats"] != (width == 1035 and arm == "clean") or
                result["epoch"] != spec["epochs"] or float(result["offset"]) != 0.0):
            raise ValueError("Frozen CNN identity changed")
        nets[arm] = (cnn.restore(result, width).eval(), result["scale"], result["offset"])
    return tree, nets, policy


def blend(reference, clean, robust, policy):
    scores = {"rocket": reference, "clean": (reference + clean) / 2,
              "robust": (reference + robust) / 2}
    result = {}
    for name, prob in scores.items():
        if not np.isfinite(prob).all() or np.any((prob < 0) | (prob > 1)):
            raise ValueError("Invalid probability")
        threshold = policy[name] if name == "rocket" else policy[name]["threshold"]
        result[name] = prob, prob >= threshold
    return result


def predict(models, raw, stats):
    from src.detection import research_phase_7_3b as cnn

    tree, nets, policy = models
    ix = np.arange(len(raw))
    design = np.column_stack([tree["transforms"][k].transform(raw, ix)
                              for k in ("absolute", "mask")] + [stats])
    reference = tree["model"].booster_.predict(design, num_threads=4)
    data = cnn.arrays(raw, stats, "absolute")
    prob = {k: cnn.predict(net, data, ix, scale, offset).astype(float)
            for k, (net, scale, offset) in nets.items()}
    return blend(reference, prob["clean"], prob["robust"], policy)


def score(track, raw, stats, models):
    if (raw.shape != track.raw.shape or len(stats) != len(raw) or raw.shape[1] != track.width
            or not np.isin(track.scopes, audit.SCOPES).all()):
        raise ValueError("Unexpected scoring population")
    outputs = {arm: (np.full(len(raw), np.nan), np.zeros(len(raw), dtype=bool)) for arm in MODELS}
    for scope in audit.SCOPES:
        rows = np.flatnonzero(track.scopes == scope)
        for start in range(0, len(rows), 512):
            block = rows[start:start+512]
            result = predict(models[scope], raw[block], stats[block])
            for name, (values, decisions) in result.items():
                outputs[name][0][block] = values
                outputs[name][1][block] = decisions
    if any(not np.isfinite(scores).all() for scores, _ in outputs.values()):
        raise ValueError("Incomplete predictions")
    return outputs


def benchmark(lock):
    """Development replay only. Never accept a caller-supplied roster or history matrix."""
    started = perf_counter()
    m = pd.read_csv(audit.A / "membership.csv", dtype={"consumer_id": str},
                    usecols=["consumer_id", "quarantine", "eligible_1035", "phase_7_partition"])
    calendar = np.load(audit.A / "calendar.npy", allow_pickle=False, mmap_mode="r")
    if (m.shape[0] != 21445 or calendar.shape != (21445, 1035) or
            not m.phase_7_partition.isin(audit.FOLDS).all()):
        raise ValueError("Expected development only")
    results = {}
    for width, name in TRACKS.items():
        keep = ~m.quarantine
        if width == 1035:
            keep = keep & m.eligible_1035
        dev = m[keep]
        folder = audit.B / name / "predictions"
        order = pd.read_csv(folder / "order.csv", usecols=["consumer_id"], dtype=str)
        if not np.array_equal(order.consumer_id, dev.consumer_id):
            raise ValueError("Development order changed")
        elapsed = []
        error = 0.
        checks = 0
        for fold, scope in enumerate(audit.SCOPES):
            idx = np.flatnonzero(dev.phase_7_partition.eq(audit.FOLDS[fold]))[:128]
            raw = calendar[dev.index.to_numpy()[idx], -width:]
            models = load_models(lock, width, scope)
            for case in ("clean", "recent90"):
                with np.load(folder / (case + ".npz"), allow_pickle=False) as z:
                    x = raw.copy()
                    if case == "recent90":
                        x[np.arange(len(idx))[:, None], z["start"][idx, None] + np.arange(90)] = np.nan
                    start = perf_counter()
                    stats = profiles(x, audit.CALENDAR[-365:]).to_numpy()
                    t = perf_counter()
                    predictions = predict(models, x, stats)
                    end = perf_counter()
                    if checks:
                        elapsed.append([(t-start)*1000, (end-t)*1000])
                    for arm, (p, flags) in predictions.items():
                        key = "rocket" if arm == "rocket" else "blend_" + models[2][arm]["arm"]
                        diff = np.max(np.abs(p - z[key][idx]))
                        if diff > 1e-7 or not np.array_equal(flags, z[key + "_flag"][idx]):
                            raise ValueError(f"Development replay mismatch: {name}/{scope}/{case}/{key}, {diff}")
                        error = max(error, float(diff))
                        checks += len(idx)
        results[name] = dict(checked_decisions=checks, max_abs_error=error, batch=128,
                             median_profiles_ms=float(np.median(elapsed, axis=0)[0]),
                             median_inference_ms=float(np.median(elapsed, axis=0)[1]),
                             warm_inference_ms=[round(v[1], 3) for v in elapsed])
    mem = psutil.Process().memory_info()
    return dict(development=results, elapsed_seconds=perf_counter()-started,
                rss_mib=mem.rss/2**20, process_peak_mib=getattr(mem, "peak_wset", mem.rss)/2**20)
