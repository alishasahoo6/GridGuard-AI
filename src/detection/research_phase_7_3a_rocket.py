"""Research-only, channelwise MiniROCKET (Dempster et al., 2021, Appendix B)."""
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from numba import get_num_threads, njit, prange, set_num_threads

from src.detection import research_phase_7_3a_data as data
from src.detection.research_phase_7_2a import digest, save

KERNELS = np.array(list(combinations(range(9), 3)), dtype=np.int64)
PER_KERNEL = 12
SEED = 7301
BATCH = 512


@njit(cache=True)
def _base(x, dilation):
    # All kernels start at -1 on all nine taps. Three taps each add 3*x.
    width = len(x)
    padded = np.zeros(width + 8 * dilation, dtype=np.float32)
    padded[4*dilation:4*dilation + width] = x
    base = np.zeros(width, dtype=np.float32)
    for j in range(9):
        for t in range(width):
            base[t] -= padded[t + j*dilation]
    return base, padded * np.float32(3)


@njit(cache=True)
def _responses(x, d, kernel):
    base, triple = _base(x, d)
    a, b, c = KERNELS[kernel] * d
    for t in range(len(x)):
        base[t] = base[t] + triple[t+a] + triple[t+b] + triple[t+c]
    return base


@njit(cache=True, parallel=True)
def _ppv(x, dilations, counts, biases):
    n, length = x.shape
    features = np.empty((n, len(biases)), dtype=np.float32)
    for i in prange(n):
        col = 0
        for j in range(len(dilations)):
            d = dilations[j]
            base, triple = _base(x[i], d)
            for k in range(len(KERNELS)):
                a = KERNELS[k, 0] * d
                b = KERNELS[k, 1] * d
                c = KERNELS[k, 2] * d
                trim = 4*d if (k+j) % 2 else 0
                for _ in range(counts[j]):
                    bias = biases[col]
                    hits = 0
                    for t in range(trim, length-trim):
                        response = base[t] + triple[t+a] + triple[t+b] + triple[t+c]
                        hits += response > bias
                    features[i, col] = hits / (length - 2*trim)
                    col += 1
    return features


def standardize(signal, center, scale):
    z = (signal - np.float32(center)) / np.float32(scale)
    z[np.isnan(signal)] = 0
    if not np.isfinite(z).all():
        raise ValueError("Non-finite convolution input")
    return np.ascontiguousarray(z, dtype=np.float32)


@dataclass
class Rocket:
    mode: str
    width: int
    center: float
    scale: float
    dilations: np.ndarray
    counts: np.ndarray
    biases: np.ndarray

    def transform(self, raw, row_ids):
        if raw.shape[1] != self.width:
            raise ValueError("Wrong calendar length")
        result = np.empty((len(raw), len(self.biases)), dtype=np.float32)
        for start in range(0, len(raw), BATCH):
            region = slice(start, start+BATCH)
            values = data.representation(raw[region], self.mode, row_ids[region])
            x = standardize(values, self.center, self.scale)
            result[region] = _ppv(x, self.dilations, self.counts, self.biases)
        return result


def fit_rocket(raw_train, mode, row_ids):
    """Only the training matrix enters fitting. Draw one series per kernel/dilation."""
    if len(raw_train) == 0 or raw_train.shape[1] < 9:
        raise ValueError("Empty or too short training data")
    values = data.representation(raw_train, mode, row_ids)
    center, scale = 0., 1.
    if mode != "mask":
        valid = values[np.isfinite(values)]
        if not len(valid):
            raise ValueError("No training readings")
        center, scale = float(valid.mean(dtype=np.float64)), float(valid.std(dtype=np.float64))
        # Keep an observed zero distinct from the zero placeholder in a degenerate pool.
        center = center or 1.
        scale = scale or 1.
    x = standardize(values, center, scale)
    steps = np.geomspace(1, (x.shape[1]-1) / 8, PER_KERNEL).astype(np.int64)
    dilations, counts = np.unique(steps, return_counts=True)
    size = len(KERNELS)*PER_KERNEL
    q = np.arange(1, size+1) * ((1+np.sqrt(5))/2) % 1
    rng = np.random.default_rng(SEED)
    biases = np.empty(size, dtype=np.float32)
    start = 0
    for d, count in zip(dilations, counts):
        for k in range(len(KERNELS)):
            response = _responses(x[rng.integers(len(x))], d, k)
            region = slice(start, start + count)
            biases[region] = np.quantile(response, q[region])
            start += count
    return Rocket(mode, x.shape[1], center, scale, dilations, counts, biases)


def memory():
    info = psutil.Process().memory_info()
    return dict(rss_mib=info.rss/2**20, peak_mib=getattr(info, "peak_wset", info.rss)/2**20,
                free_mib=psutil.virtual_memory().available/2**20)


def benchmark(out):
    set_num_threads(2)
    frame, _, _, matrix = data.load(out)
    chosen = frame.phase_7_partition.eq("fold_1") & ~frame.quarantine
    ids = np.flatnonzero(chosen)
    raw = matrix[ids, -365:]
    report = dict(source=digest(Path(__file__)), audit=digest(out / "audit.json"),
                  train_fold=1, rows=len(ids), threads=get_num_threads(), before=memory())
    start = perf_counter()
    # Compile separately from the timed pass.
    sample = fit_rocket(raw[:32], "absolute", ids[:32])
    sample.transform(raw[:32], ids[:32])
    report.update(warmup_seconds=perf_counter()-start, after_warmup=memory())
    arrays = []
    for mode in ("absolute", "mask"):
        start = perf_counter()
        fitted = fit_rocket(raw, mode, ids)
        middle = perf_counter()
        features = fitted.transform(raw, ids)
        elapsed = perf_counter()-middle
        if not np.isfinite(features).all() or features.min() < 0 or features.max() > 1:
            raise ValueError("Invalid transform")
        arrays.append(features)
        report[mode] = dict(fit_seconds=middle-start, transform_seconds=elapsed,
                            output_mib=features.nbytes/2**20, columns=features.shape[1],
                            dilations=fitted.dilations.tolist(), **memory())
    report["full_output_mib"] = sum(a.nbytes for a in arrays)/len(ids)*int((~frame.quarantine).sum())/2**20
    print(report, flush=True)
    save(out / "benchmark.json", report)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    benchmark(data.run_path(parser.parse_args().run_id))
