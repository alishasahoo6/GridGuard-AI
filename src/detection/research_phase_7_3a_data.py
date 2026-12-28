"""Allowlisted SGCC calendar input and cap-free development history audits."""
import hashlib
import io
import mmap
import re
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from numba import njit

from src.detection import research_phase_7_2b as prior
from src.detection.research_data import history_fingerprint
from src.detection.research_phase_7_2a import ROOT, STUDIES, digest, read, save

RAW = ROOT / "data/raw/data.csv"
NESTED = STUDIES / "phase-7-2b-nested/predictions.csv"
PRIOR_HASH = "41fd2b8994577dfa7608e7424626ae49837540abdd48fad7932cce7ae635f49d"
PROFILE_HASH = "a995020bf1614dcca86707ddfbb60407f62e9e0e9cff14acdd21b8ac6e623d08"
CALENDAR = pd.date_range(end="2016-10-31", periods=1035)
SHUFFLES = (731, 732, 733)
WINDOWS = (365, 730, 1035)


def run_path(name):
    if not re.fullmatch(r"phase-7-3a-[a-zA-Z0-9_-]+", name):
        raise ValueError("Use a private phase-7-3a- run ID")
    return STUDIES / name


def roster():
    frame, profiles, check = prior.development()
    if check != PROFILE_HASH or digest(NESTED) != PRIOR_HASH:
        raise ValueError("Changed statistical inputs or prior nested predictions")
    flags = [f"{family}_flag" for family in ("hgb", "lgb", "xgb", "cat")]
    previous = pd.read_csv(NESTED, usecols=prior.KEYS + flags + ["fixed_72a", "fixed_72a_flag"],
                           dtype={"consumer_id": str}, float_precision="round_trip")
    previous = previous.sort_values("consumer_id").reset_index(drop=True)
    pd.testing.assert_frame_equal(frame, previous[prior.KEYS])
    frame["missed"] = frame.target_label.eq(1) & ~previous[flags].any(axis=1)
    if frame.missed.sum() != 1107:
        raise ValueError("Shared miss definition changed")
    return frame, profiles, previous


def allowlisted_stream(path, wanted):
    """Inspect the first field before copying a row. Never parse the raw FLAG."""
    keys = {name.encode("ascii") for name in wanted}
    selected = io.BytesIO()
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as index:
        header = index.readline()
        if not header.startswith(b"CONS_NO,FLAG,"):
            raise ValueError("Unexpected source layout")
        selected.write(header)
        start = len(header)
        while start < len(index):
            end = index.find(b"\n", start)
            if end < 0:
                end = len(index)
            split = index.find(b",", start, end)
            if split == -1:
                raise ValueError("Invalid single-line SGCC record")
            if index[start:split].strip() in keys:
                selected.write(index[start:end+1])
            start = end + 1
    selected.seek(0)
    return selected


def histories(frame, profiles):
    with allowlisted_stream(RAW, frame.consumer_id) as source:
        raw_hash = hashlib.sha256(source.getbuffer()).hexdigest()
        names = source.readline().decode("ascii").strip().split(",")[2:]
        source.seek(0)
        dates = pd.to_datetime(names, format="%Y/%m/%d")
        cols = CALENDAR.get_indexer(dates)
        if (min(cols) < 0 or dates.has_duplicates
                or list(CALENDAR.difference(dates)) != [pd.Timestamp("2016-09-18")]):
            raise ValueError("Calendar changed")
        matrix = np.full((len(frame), len(CALENDAR)), np.nan)
        ids = pd.Index(frame.consumer_id)
        seen = np.zeros(len(ids), dtype=int)
        with pd.read_csv(source, usecols=["CONS_NO", *names], dtype={"CONS_NO": str},
                         chunksize=1000) as reader:
            for chunk in reader:
                rows = ids.get_indexer(chunk.CONS_NO.str.strip())
                if min(rows) < 0:
                    raise ValueError("Non-development input")
                data = chunk[names].to_numpy(dtype=float)
                matrix[np.ix_(rows, cols)] = np.where(np.isfinite(data), data, np.nan)
                np.add.at(seen, rows, 1)
    last = matrix[:, -365:]
    if not np.all(seen == 1) or any(history_fingerprint(row) != key
                                    for row, key in zip(last, frame.history_group)):
        raise ValueError("Missing, repeated or changed development histories")
    np.testing.assert_array_equal(np.isfinite(last).sum(axis=1), profiles.valid_days_count)
    np.testing.assert_array_equal((last == 0).sum(axis=1), profiles.zero_reading_count)
    return matrix, raw_hash


def representation(raw, mode, row_ids=None):
    """No cross-row parameters. NaN remains a separate state until training centering."""
    if mode == "mask":
        return np.isfinite(raw).astype(np.float32)
    values = np.array(raw, dtype=np.float32, order="C", copy=True)
    if mode.startswith("shuffle"):
        seed = int(mode.removeprefix("shuffle"))
        for row, key in zip(values, row_ids, strict=True):
            valid = np.isfinite(row)
            row[valid] = np.random.default_rng([seed, int(key)]).permutation(row[valid])
    elif mode == "shape":
        # A stateless, per-input ratio. Defined even for entirely empty/zero histories.
        denom = np.nansum(np.abs(values), axis=1, dtype=np.float64)
        denom /= np.maximum(1, np.isfinite(values).sum(axis=1))
        values /= np.where(denom > 0, denom, 1)[:, None]
    elif mode != "absolute":
        raise ValueError("Unknown signal")
    return np.copysign(np.log1p(np.abs(values)), values)


@njit(cache=True)
def _near_pairs(rows, members):
    # Distinct rows only. Exit immediately after the fourth mismatch.
    pairs = []
    for i in range(len(members)):
        a = members[i]
        for j in range(i):
            b = members[j]
            distance = 0
            for t in range(rows.shape[1]):
                if rows[a, t] != rows[b, t]:
                    distance += 1
                    if distance > 3:
                        break
            if distance <= 3:
                pairs.append((a, b))
    return pairs


def links(signal, folds, components, join=None):
    """Exact groups, then four disjoint interleaved blocks, with no bucket cap."""
    clean = np.ascontiguousarray(signal).copy()
    clean[clean == 0] = 0
    clean[np.isnan(clean)] = np.nan
    bits = clean.view(np.uint32 if clean.dtype.itemsize == 4 else np.uint64)
    groups = defaultdict(list)
    for i, row in enumerate(bits):
        groups[hashlib.sha256(row).digest()].append(i)
    groups = list(groups.values())
    rows = bits[[group[0] for group in groups]]
    pairs = set()
    for offset in range(4):
        buckets = defaultdict(list)
        for i, row in enumerate(rows[:, offset::4]):
            buckets[row.tobytes()].append(i)
        for members in buckets.values():
            if len(members) > 1:
                pairs.update(_near_pairs(rows, np.array(members, dtype=np.int64)))
    memberships = [set(folds[g]) for g in groups]
    crossing = {i for i, f in enumerate(memberships) if len(f) > 1}
    exact_cross = len(crossing)
    near_cross = 0
    # A mask motif can be common to many genuinely different histories.
    distinct = [set(components[g]) for g in groups]
    new_links = sum(len(s) > 1 for s in distinct)
    if join is not None:
        for group in groups:
            for member in group[1:]:
                join(group[0], member)
    for i, j in pairs:
        if join is not None:
            join(groups[i][0], groups[j][0])
        if len(memberships[i] | memberships[j]) > 1:
            crossing.update((i, j))
            near_cross += 1
        new_links += len(distinct[i] | distinct[j]) > 1
    affected = [index for i in crossing for index in groups[i]]
    return dict(unique=len(groups), repeated_groups=sum(len(g) > 1 for g in groups),
                repeated_rows=sum(len(g) for g in groups if len(g) > 1),
                cross_exact_groups=exact_cross, near_pairs=len(pairs), cross_near_pairs=near_cross,
                cross_rows=len(affected), links_across_components=new_links), affected


def eligibility(raw):
    seen = np.isfinite(raw)
    blocks = (seen[:, -365:], seen[:, -730:-365], seen[:, :-730])
    eligible = np.ones(len(raw), dtype=bool)
    for width, block in zip(WINDOWS, blocks):
        extra = block.sum(axis=1)
        whole = seen[:, -width:].sum(axis=1)
        eligible &= extra * 2 >= block.shape[1]
        yield width, extra, whole, eligible.copy()


def prepare(out):
    started = perf_counter()
    frame, x, _ = roster()
    raw, fingerprint = histories(frame, x)
    if fingerprint != "093ca1a9c3bcf69eb625747ff68c7b2e11f8ebc478a29d5fcf341d07abf9520c":
        raise ValueError("Allowlisted raw records changed")
    print("Development calendar verified", raw.shape, fingerprint, flush=True)
    report = {"sha256_selected": fingerprint, "anchor": str(CALENDAR[-1].date()),
              "profiles": PROFILE_HASH, "previous": PRIOR_HASH, "windows": {}, "checks": {}}
    membership = frame.copy()
    from scipy.cluster.hierarchy import DisjointSet
    clusters = DisjointSet(range(len(frame)))
    for group in frame.groupby("component").indices.values():
        for member in group[1:]:
            clusters.merge(group[0], member)
    folds = frame.phase_7_partition.to_numpy()
    components = frame.component.to_numpy()
    for width, extra, whole, keep in eligibility(raw):
        membership[f"observed_{width}"] = whole
        membership[f"eligible_{width}"] = keep
        report["windows"][width] = dict(
            start=str(CALENDAR[-width].date()), added_observed_p10_p50_p90=np.percentile(extra, [10,50,90]).tolist(),
            whole_50=int((whole * 2 >= width).sum()), added_empty=int((extra == 0).sum()),
            eligible=int(keep.sum()), positives=int(frame.target_label[keep].sum()),
            folds=frame[keep].groupby("phase_7_partition").target_label.agg(["size","sum"]).to_dict("index"))
        print(width, report["windows"][width], flush=True)
        ids = np.flatnonzero(keep)
        selected = raw[ids, -width:]
        modes = ["raw", "absolute", "mask"]
        if width == 365:
            modes += ["shape", *(f"shuffle{s}" for s in SHUFFLES)]
        else:
            modes.append(f"shuffle{SHUFFLES[0]}")
        for mode in modes:
            signal = selected if mode == "raw" else representation(selected, mode, ids)
            def union(a, b):
                clusters.merge(ids[a], ids[b])
            audit, _ = links(signal, folds[ids], components[ids], None if mode == "mask" else union)
            report["checks"][f"{width}_{mode}"] = audit
            print(width, mode, audit, flush=True)
            del signal
    membership["audit_group"] = [clusters[i] for i in range(len(frame))]
    membership["quarantine"] = membership.groupby("audit_group").phase_7_partition.transform("nunique").gt(1)
    report["quarantine_rows"] = int(membership.quarantine.sum())
    report["quarantine_components"] = int(frame.component[membership.quarantine].nunique())
    report["quarantine_positives"] = int(frame.target_label[membership.quarantine].sum())
    report["quarantine_missed"] = int(frame.missed[membership.quarantine].sum())
    out.mkdir(parents=True, exist_ok=True)
    if (out / "audit.json").exists():
        raise FileExistsError("Audit already complete. Choose a fresh run ID.")
    membership.to_csv(out / "membership.csv", index=False)
    np.save(out / "calendar.npy", raw, allow_pickle=False)
    report["files"] = {name: digest(out / name) for name in ("calendar.npy", "membership.csv")}
    report["source"] = digest(Path(__file__))
    report["seconds"] = perf_counter() - started
    save(out / "audit.json", report)


def load(out):
    audit = read(out / "audit.json")
    if audit["source"] != digest(Path(__file__)) or any(
            digest(out / name) != h for name, h in audit["files"].items()):
        raise ValueError("Input preparation or checkpoint changed")
    frame, x, previous = roster()
    membership = pd.read_csv(out / "membership.csv", dtype={"consumer_id": str})
    pd.testing.assert_frame_equal(frame, membership[frame.columns])
    raw = np.load(out / "calendar.npy", mmap_mode="r", allow_pickle=False)
    return membership, x, previous, raw


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    prepare(run_path(parser.parse_args().run_id))
