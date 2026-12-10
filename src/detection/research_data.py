"""Versioned fixed-window data and history-group splits for offline research."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from src.data.dataset_inspector import parse_and_sort_date_columns
from src.features import consumer_profiles


SCHEMA_VERSION = "calendar-profile-v1"
FEATURES = (
    "total_days", "mean_consumption", "median_consumption", "std_consumption",
    "p25_consumption", "p75_consumption", "iqr_consumption", "cv_consumption",
    "zero_reading_count", "zero_reading_ratio", "missing_reading_count",
    "missing_reading_ratio", "max_missing_streak", "max_zero_streak",
    "mean_daily_abs_change", "median_daily_abs_change", "std_daily_abs_change",
    "relative_daily_change", "positive_change_frequency", "negative_change_frequency",
    "half_period_drop_ratio", "trend_slope", "monthly_cv", "valid_days_count",
    "usable_history_ratio", "outlier_count_high", "negative_reading_count",
)
METADATA = ("consumer_id", "target_label", "history_group", "exclusion")


@dataclass(frozen=True)
class Observation:
    cutoff: str
    days: int = 365
    min_valid_days: int = 30
    min_coverage: float = 0.50

    def calendar(self):
        if not 1 <= self.min_valid_days <= self.days or not 0 <= self.min_coverage <= 1:
            raise ValueError("Invalid window or coverage configuration")
        return pd.date_range(end=pd.Timestamp(self.cutoff).normalize(), periods=self.days)


def file_hash(path):
    with Path(path).open("rb") as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    digest = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def history_fingerprint(readings):
    values = np.asarray(readings, dtype="<f8").copy()
    missing = ~np.isfinite(values)
    values[missing | (values == 0)] = 0.0
    return sha256(missing.tobytes() + values.tobytes()).hexdigest()


def load_profiles(raw, label, observation, cache):
    """Return fixed-window rows, audit, and provenance. Refuse incompatible caches."""
    raw, cache = Path(raw), Path(cache)
    metadata_path = cache.with_suffix(".json")
    metadata = {
        "schema": SCHEMA_VERSION, "features": list(FEATURES),
        "raw_file": raw.name, "raw_sha256": file_hash(raw), "label_column": label,
        "observation": asdict(observation), "pandas": pd.__version__, "numpy": np.__version__,
        "extractor_sha256": file_hash(consumer_profiles.__file__),
        "window_code_sha256": file_hash(__file__),
    }
    if cache.exists() or metadata_path.exists():
        if not cache.exists() or not metadata_path.exists():
            raise ValueError(f"Incomplete research cache: {cache}")
        saved = json.loads(metadata_path.read_text(encoding="utf-8"))
        if saved["provenance"] != metadata or saved["csv_sha256"] != file_hash(cache):
            raise ValueError(f"Incompatible research cache: {cache}")
        frame = pd.read_csv(cache, dtype={"consumer_id": str}, keep_default_na=False,
                            na_values={"target_label": [""]})
        if tuple(frame.columns) != (*METADATA, *FEATURES):
            raise ValueError(f"Unexpected feature columns: {cache}")
        return frame, saved["audit"], metadata

    calendar = observation.calendar()
    columns = pd.read_csv(raw, nrows=0).columns.tolist()
    parsed, _, _ = parse_and_sort_date_columns(columns)
    dates = dict(parsed)
    if len(dates) != len(parsed):
        raise ValueError("Multiple input columns map to the same date")
    window = [(index, dates[date]) for index, date in enumerate(calendar) if date in dates]
    if not window:
        raise ValueError("No source dates in observation window")
    indices, date_columns = zip(*window)
    parts = []
    invalid_ids = 0
    reader = pd.read_csv(raw, usecols=["CONS_NO", label, *date_columns],
                         dtype={"CONS_NO": str}, chunksize=2000)
    with reader:
        for chunk in reader:
            ids = chunk["CONS_NO"].fillna("").str.strip()
            valid_ids = ~ids.str.lower().isin(["", "nan", "none"])
            invalid_ids += int((~valid_ids).sum())
            chunk = chunk.loc[valid_ids]
            if chunk.empty:
                continue
            labels = pd.to_numeric(chunk[label], errors="coerce").to_numpy()
            readings = chunk[list(date_columns)].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
            matrix = np.full((len(chunk), observation.days), np.nan)
            matrix[:, indices] = np.where(np.isfinite(readings), readings, np.nan)
            profiles = consumer_profiles.extract_consumer_profiles_from_matrix(
                ids[valid_ids].tolist(), matrix, dates=calendar.to_pydatetime().tolist()
            )
            if set(profiles.columns) != {"consumer_id", *FEATURES}:
                raise ValueError("Extractor output changed. Review and version the research schema.")
            coverage = profiles["valid_days_count"] / observation.days
            profiles["target_label"] = labels
            profiles["history_group"] = [history_fingerprint(row) for row in matrix]
            profiles["exclusion"] = np.select(
                [~np.isin(labels, [0, 1]), profiles["valid_days_count"] < observation.min_valid_days,
                 coverage < observation.min_coverage],
                ["invalid_label", "insufficient_valid_days", "below_minimum_coverage"], default=""
            )
            parts.append(profiles[list((*METADATA, *FEATURES))])
    frame = pd.concat(parts, ignore_index=True).sort_values("consumer_id").reset_index(drop=True)
    if frame["consumer_id"].duplicated().any():
        raise ValueError("Repeated consumer IDs require source reconciliation")
    group_sizes = frame.groupby("history_group").size()
    binary = frame[frame.target_label.isin([0, 1])]
    conflicts = binary.groupby("history_group").target_label.nunique().eq(2)
    audit = {
        "raw_rows": len(frame) + invalid_ids, "invalid_ids": invalid_ids,
        "eligible": int(frame.exclusion.eq("").sum()),
        "excluded": int(frame.exclusion.ne("").sum()) + invalid_ids,
        "exclusion_reasons": frame.loc[frame.exclusion.ne(""), "exclusion"].value_counts().to_dict(),
        "missing_calendar_dates": [date.date().isoformat() for date in calendar if date not in dates],
        "calendar_days": len(calendar), "source_date_columns": len(window),
        "valid_days_quantiles": frame.valid_days_count.quantile([0, .25, .5, .75, 1]).to_dict(),
        "history_groups": len(group_sizes), "duplicate_history_rows": int((group_sizes - 1).sum()),
        "conflicting_groups": int(conflicts.sum()),
        "consumers_in_conflicting_groups": int(frame.history_group.isin(conflicts[conflicts].index).sum()),
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(cache, index=False)
    metadata_path.write_text(json.dumps({
        "provenance": metadata, "audit": audit, "csv_sha256": file_hash(cache),
    }, indent=2), encoding="utf-8")
    return frame, audit, metadata


def group_partitions(eligible, seed):
    """Use 20 stratified group folds to approximate a 14/3/3 allocation."""
    eligible = eligible.sort_values("consumer_id").reset_index(drop=True).copy()
    folds = StratifiedGroupKFold(n_splits=20, shuffle=True, random_state=seed)
    eligible["partition"] = ""
    for fold, (_, indices) in enumerate(folds.split(
        eligible, eligible.target_label, eligible.history_group
    )):
        eligible.loc[indices, "partition"] = "train" if fold < 14 else "validation" if fold < 17 else "holdout"
    for key in ("history_group", "consumer_id"):
        if eligible.groupby(key).partition.nunique().gt(1).any():
            raise ValueError(f"{key} crosses partitions")
    for name in ("train", "validation", "holdout"):
        if eligible.loc[eligible.partition.eq(name), "target_label"].nunique() != 2:
            raise ValueError(f"{name} needs both label classes")
    return eligible
