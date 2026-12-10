"""Consumer-level profile feature extraction for GridGuard AI.

Calculates aggregated statistical, variability, trend, and streak features
from historical daily smart-meter readings.
"""

from datetime import datetime
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

# Ensure project root in sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import numpy as np
import pandas as pd

from src.data.dataset_inspector import parse_and_sort_date_columns

logger = logging.getLogger(__name__)

FEATURE_DEFINITIONS: Dict[str, Dict[str, str]] = {
    "mean_consumption": {
        "formula": "mean(x_valid)",
        "rationale": "Baseline central consumption scale of the consumer.",
        "limitations": "Sensitive to extreme single-day spikes.",
    },
    "median_consumption": {
        "formula": "median(x_valid)",
        "rationale": "Robust central consumption scale resistant to outliers.",
        "limitations": "May be 0.0 for severely vacant properties.",
    },
    "std_consumption": {
        "formula": "std(x_valid)",
        "rationale": "Absolute dispersion of day-to-day energy usage.",
        "limitations": "Scales directly with total load size.",
    },
    "p25_consumption": {
        "formula": "percentile(x_valid, 25)",
        "rationale": "Lower quartile base load proxy.",
        "limitations": "Influenced by zero readings.",
    },
    "p75_consumption": {
        "formula": "percentile(x_valid, 75)",
        "rationale": "Upper quartile peak load proxy.",
        "limitations": "Can be inflated by air conditioning or seasonal heating.",
    },
    "iqr_consumption": {
        "formula": "p75 - p25",
        "rationale": "Robust measure of load spread.",
        "limitations": "Zero for constant or heavily zero-inflated meters.",
    },
    "cv_consumption": {
        "formula": "std / (mean + eps)",
        "rationale": "Normalized consumption volatility invariant to meter scale.",
        "limitations": "Unstable for meters with near-zero average consumption.",
    },
    "zero_reading_count": {
        "formula": "count(x == 0.0)",
        "rationale": "Number of zero-consumption calendar days.",
        "limitations": "Does not distinguish vacancy from complete line disconnect.",
    },
    "zero_reading_ratio": {
        "formula": "count(x == 0.0) / (valid_count + eps)",
        "rationale": "Proportion of active days with zero recorded consumption.",
        "limitations": "Can reflect legitimate unoccupied vacation periods.",
    },
    "missing_reading_count": {
        "formula": "count(isnan(x))",
        "rationale": "Total days where telemetry reading was absent.",
        "limitations": "Reflects communication gateway reliability rather than consumer theft directly.",
    },
    "missing_reading_ratio": {
        "formula": "count(isnan(x)) / total_calendar_days",
        "rationale": "Fraction of calendar observation window with absent data.",
        "limitations": "Higher in early AMI deployments.",
    },
    "max_missing_streak": {
        "formula": "max consecutive run of NaN",
        "rationale": "Detects prolonged communication or data-logger blackout periods.",
        "limitations": "Cannot distinguish physical meter removal from cell network outage.",
    },
    "max_zero_streak": {
        "formula": "max consecutive run of 0.0",
        "rationale": "Detects extended unmetered periods, bypass, or property abandonment.",
        "limitations": "Common in seasonal holiday properties or bankrupt commercial sites.",
    },
    "mean_daily_abs_change": {
        "formula": "mean(|x_t - x_{t-1}|)",
        "rationale": "Typical daily load volatility.",
        "limitations": "Dependent on consumer consumption scale.",
    },
    "median_daily_abs_change": {
        "formula": "median(|x_t - x_{t-1}|)",
        "rationale": "Robust daily load change step.",
        "limitations": "Can be zero for highly predictable baseline loads.",
    },
    "std_daily_abs_change": {
        "formula": "std(|x_t - x_{t-1}|)",
        "rationale": "Fluctuation variability in daily increments.",
        "limitations": "Elevated during sudden tariff or season transitions.",
    },
    "relative_daily_change": {
        "formula": "mean(|x_t - x_{t-1}| / (x_{t-1} + eps))",
        "rationale": "Fractional day-to-day volatility normalized to previous day load.",
        "limitations": "Requires safe epsilon clipping on zero-consumption days.",
    },
    "positive_change_frequency": {
        "formula": "count(x_t > x_{t-1}) / (valid_diffs + eps)",
        "rationale": "Proportion of days consumption increased.",
        "limitations": "Expected near 0.50 in steady-state households.",
    },
    "negative_change_frequency": {
        "formula": "count(x_t < x_{t-1}) / (valid_diffs + eps)",
        "rationale": "Proportion of days consumption decreased.",
        "limitations": "Expected near 0.50 in steady-state households.",
    },
    "half_period_drop_ratio": {
        "formula": "mean(period_2) / (mean(period_1) + eps)",
        "rationale": "Quantifies macro downward shift in latter half of observation history.",
        "limitations": "Can drop legitimately due to solar PV installation or family down-sizing.",
    },
    "trend_slope": {
        "formula": "linear_regression_slope(t_norm, x)",
        "rationale": "Directional linear drift over time.",
        "limitations": "Assumes monotonic change; misses seasonal sinusoidal behavior.",
    },
    "monthly_cv": {
        "formula": "std(monthly_means) / (overall_mean + eps)",
        "rationale": "Seasonal variability across calendar months.",
        "limitations": "Requires at least 60-90 days of data for stable estimation.",
    },
    "valid_days_count": {
        "formula": "count(~isnan(x))",
        "rationale": "Sample size of usable measurements for statistical confidence.",
        "limitations": "Meters with < 30 days should be flagged with warning.",
    },
    "total_days": {
        "formula": "len(readings)",
        "rationale": "Total calendar days within the observation window.",
        "limitations": "Fixed by dataset duration (e.g. 1,034 days for Dataset A, 365 days for Dataset B).",
    },
    "usable_history_ratio": {
        "formula": "valid_days_count / total_calendar_days",
        "rationale": "Data completeness fraction.",
        "limitations": "Identical to 1 - missing_reading_ratio.",
    },
    "outlier_count_high": {
        "formula": "count(x > 1000.0)",
        "rationale": "Count of extreme spikes exceeding standard domestic bounds.",
        "limitations": "High-volume commercial/industrial accounts legitimately exceed 1,000 units.",
    },
    "negative_reading_count": {
        "formula": "count(x < 0.0)",
        "rationale": "Count of physically anomalous negative readings.",
        "limitations": "May represent unmetered bidirectional solar or CT wiring error.",
    },
}


def compute_max_streak_1d(arr_bool: np.ndarray) -> int:
    """Compute longest consecutive run of True in a 1D boolean array."""
    if arr_bool.size == 0 or not np.any(arr_bool):
        return 0
    max_streak = 0
    cur_streak = 0
    for val in arr_bool:
        if val:
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
        else:
            cur_streak = 0
    return max_streak


def calculate_profile_for_series(
    readings: np.ndarray,
    dates: Optional[List[datetime]] = None,
    month_arr: Optional[np.ndarray] = None,
    t_norm: Optional[np.ndarray] = None,
    eps: float = 1e-4,
    outlier_threshold: float = 1000.0,
) -> Dict[str, float]:
    """Calculate consumer profile features for a single 1D array of daily readings."""
    total_days = len(readings)
    is_na = np.isnan(readings)
    valid_vals = readings[~is_na]
    valid_count = len(valid_vals)

    if valid_count == 0:
        return {
            "total_days": total_days,
            "mean_consumption": 0.0,
            "median_consumption": 0.0,
            "std_consumption": 0.0,
            "p25_consumption": 0.0,
            "p75_consumption": 0.0,
            "iqr_consumption": 0.0,
            "cv_consumption": 0.0,
            "zero_reading_count": 0,
            "zero_reading_ratio": 0.0,
            "missing_reading_count": total_days,
            "missing_reading_ratio": 1.0,
            "max_missing_streak": total_days,
            "max_zero_streak": 0,
            "mean_daily_abs_change": 0.0,
            "median_daily_abs_change": 0.0,
            "std_daily_abs_change": 0.0,
            "relative_daily_change": 0.0,
            "positive_change_frequency": 0.0,
            "negative_change_frequency": 0.0,
            "half_period_drop_ratio": 1.0,
            "trend_slope": 0.0,
            "monthly_cv": 0.0,
            "valid_days_count": 0,
            "usable_history_ratio": 0.0,
            "outlier_count_high": 0,
            "negative_reading_count": 0,
        }

    mean_val = float(np.mean(valid_vals))
    std_val = float(np.std(valid_vals)) if valid_count > 1 else 0.0
    median_val = float(np.median(valid_vals))
    p25_val = float(np.percentile(valid_vals, 25))
    p75_val = float(np.percentile(valid_vals, 75))
    iqr_val = p75_val - p25_val
    cv_val = std_val / (abs(mean_val) + eps)

    zero_count = int(np.sum(valid_vals == 0.0))
    zero_ratio = zero_count / (valid_count + eps)
    missing_count = int(np.sum(is_na))
    missing_ratio = missing_count / (total_days or 1)
    negative_count = int(np.sum(valid_vals < 0.0))
    outlier_count = int(np.sum(valid_vals > outlier_threshold))

    max_missing_streak = compute_max_streak_1d(is_na)
    max_zero_streak = compute_max_streak_1d(readings == 0.0)

    # Day-to-day changes
    diffs = np.diff(readings)
    valid_diffs = diffs[~np.isnan(diffs)]
    if len(valid_diffs) > 0:
        abs_diffs = np.abs(valid_diffs)
        mean_abs_diff = float(np.mean(abs_diffs))
        median_abs_diff = float(np.median(abs_diffs))
        std_abs_diff = float(np.std(abs_diffs)) if len(abs_diffs) > 1 else 0.0

        valid_pairs_mask = (~is_na[:-1]) & (~is_na[1:])
        if np.any(valid_pairs_mask):
            rel_changes = np.abs(readings[1:][valid_pairs_mask] - readings[:-1][valid_pairs_mask]) / (
                np.abs(readings[:-1][valid_pairs_mask]) + eps
            )
            rel_daily_change = float(np.mean(rel_changes))
        else:
            rel_daily_change = 0.0

        pos_freq = float(np.mean(valid_diffs > 0.0))
        neg_freq = float(np.mean(valid_diffs < 0.0))
    else:
        mean_abs_diff, median_abs_diff, std_abs_diff = 0.0, 0.0, 0.0
        rel_daily_change, pos_freq, neg_freq = 0.0, 0.0, 0.0

    # Macro trend and Half-period shift
    half_idx = total_days // 2
    r_first_half = readings[:half_idx]
    r_second_half = readings[half_idx:]
    valid_h1 = r_first_half[~np.isnan(r_first_half)]
    valid_h2 = r_second_half[~np.isnan(r_second_half)]

    mean_h1 = float(np.mean(valid_h1)) if len(valid_h1) > 0 else mean_val
    mean_h2 = float(np.mean(valid_h2)) if len(valid_h2) > 0 else mean_val
    half_drop_ratio = mean_h2 / (abs(mean_h1) + eps)

    # Linear trend slope using precomputed t_norm
    trend_slope = 0.0
    if valid_count >= 2:
        if t_norm is None:
            t_norm = np.arange(total_days) / (max(1, total_days - 1))
        t_v = t_norm[~is_na]
        t_mean = np.mean(t_v)
        t_var = np.var(t_v)
        if t_var > 1e-6:
            trend_slope = float(np.mean((t_v - t_mean) * (valid_vals - mean_val)) / t_var)

    # Monthly seasonal variability using fast precomputed month array
    monthly_cv = 0.0
    if month_arr is not None and valid_count >= 30:
        m_means = []
        for m in range(1, 13):
            m_mask = (month_arr == m) & (~is_na)
            if np.any(m_mask):
                m_means.append(np.mean(readings[m_mask]))
        if len(m_means) >= 2:
            monthly_cv = float(np.std(m_means) / (abs(mean_val) + eps))
    elif dates is not None and len(dates) == total_days and valid_count >= 30:
        m_arr = np.array([d.month for d in dates])
        m_means = []
        for m in range(1, 13):
            m_mask = (m_arr == m) & (~is_na)
            if np.any(m_mask):
                m_means.append(np.mean(readings[m_mask]))
        if len(m_means) >= 2:
            monthly_cv = float(np.std(m_means) / (abs(mean_val) + eps))

    return {
        "total_days": total_days,
        "mean_consumption": round(mean_val, 4),
        "median_consumption": round(median_val, 4),
        "std_consumption": round(std_val, 4),
        "p25_consumption": round(p25_val, 4),
        "p75_consumption": round(p75_val, 4),
        "iqr_consumption": round(iqr_val, 4),
        "cv_consumption": round(cv_val, 4),
        "zero_reading_count": zero_count,
        "zero_reading_ratio": round(zero_ratio, 4),
        "missing_reading_count": missing_count,
        "missing_reading_ratio": round(missing_ratio, 4),
        "max_missing_streak": max_missing_streak,
        "max_zero_streak": max_zero_streak,
        "mean_daily_abs_change": round(mean_abs_diff, 4),
        "median_daily_abs_change": round(median_abs_diff, 4),
        "std_daily_abs_change": round(std_abs_diff, 4),
        "relative_daily_change": round(rel_daily_change, 4),
        "positive_change_frequency": round(pos_freq, 4),
        "negative_change_frequency": round(neg_freq, 4),
        "half_period_drop_ratio": round(half_drop_ratio, 4),
        "trend_slope": round(trend_slope, 4),
        "monthly_cv": round(monthly_cv, 4),
        "valid_days_count": valid_count,
        "usable_history_ratio": round(valid_count / (total_days or 1), 4),
        "outlier_count_high": outlier_count,
        "negative_reading_count": negative_count,
    }


def extract_consumer_profiles_from_matrix(
    consumer_ids: List[str],
    matrix: np.ndarray,
    dates: Optional[List[datetime]] = None,
) -> pd.DataFrame:
    """Batch extract consumer profile features from a 2D matrix (consumers × days)."""
    total_days = matrix.shape[1]
    t_norm = np.arange(total_days) / max(1, total_days - 1)
    month_arr = np.array([d.month for d in dates]) if dates is not None else None

    records = []
    num_consumers = len(consumer_ids)

    for i in range(num_consumers):
        row_vals = matrix[i]
        profile = calculate_profile_for_series(
            row_vals, dates=dates, month_arr=month_arr, t_norm=t_norm
        )
        profile["consumer_id"] = str(consumer_ids[i])
        records.append(profile)

    df_profiles = pd.DataFrame(records)
    cols = ["consumer_id"] + [c for c in df_profiles.columns if c != "consumer_id"]
    return df_profiles[cols]


def extract_dataset_profiles(
    raw_csv_path: Path,
    id_col: str,
    label_col: str,
    max_consumers: Optional[int] = None,
    chunk_size: int = 5000,
) -> Tuple[pd.DataFrame, pd.Series]:
    """Stream dataset and generate comprehensive consumer profile feature matrix."""
    raw_csv_path = Path(raw_csv_path)
    if not raw_csv_path.exists():
        raise FileNotFoundError(f"File not found: {raw_csv_path}")

    header_df = pd.read_csv(raw_csv_path, nrows=1)
    sorted_dates, non_dates, _ = parse_and_sort_date_columns(list(header_df.columns))
    date_cols = [c for _, c in sorted_dates]
    dates = [dt for dt, _ in sorted_dates]

    all_profiles: List[pd.DataFrame] = []
    all_labels: List[Tuple[str, Optional[float]]] = []

    total_processed = 0

    reader = pd.read_csv(
        raw_csv_path,
        chunksize=chunk_size,
        dtype={id_col: str},
    )
    try:
        for chunk in reader:
            valid_mask = chunk[id_col].notna() & (~chunk[id_col].astype(str).str.strip().isin(["", "nan", "None"]))
            valid_chunk = chunk[valid_mask].copy()

            if valid_chunk.empty:
                continue

            if max_consumers is not None:
                rem = max_consumers - total_processed
                if rem <= 0:
                    break
                if len(valid_chunk) > rem:
                    valid_chunk = valid_chunk.iloc[:rem]

            c_ids = valid_chunk[id_col].astype(str).str.strip().tolist()
            c_lbls = pd.to_numeric(valid_chunk[label_col], errors="coerce").tolist()

            for cid, lbl in zip(c_ids, c_lbls):
                all_labels.append((cid, lbl))

            matrix = valid_chunk[date_cols].apply(pd.to_numeric, errors="coerce").values
            chunk_profiles = extract_consumer_profiles_from_matrix(c_ids, matrix, dates=dates)
            all_profiles.append(chunk_profiles)

            total_processed += len(valid_chunk)
            if max_consumers is not None and total_processed >= max_consumers:
                break
    finally:
        reader.close()

    df_all_features = pd.concat(all_profiles, ignore_index=True) if all_profiles else pd.DataFrame()
    labels_series = pd.Series(
        data=[lbl for _, lbl in all_labels],
        index=[cid for cid, _ in all_labels],
        name="target_label",
    )

    return df_all_features, labels_series

