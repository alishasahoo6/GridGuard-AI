"""Time-series and rolling temporal feature engineering for GridGuard AI.

Calculates lagged consumption, causal rolling statistics, median absolute deviation,
baseline deviations, and persistent reduction streaks.

CRITICAL INVARIANT:
All time-series features are strictly causal (lagged and backward-looking).
Features evaluated at timestamp t depend strictly on observations at tau <= t.
"""

from typing import Dict, List, Optional
import numpy as np
import pandas as pd


def calculate_lagged_features(
    series: pd.Series,
    lags: Optional[List[int]] = None,
) -> pd.DataFrame:
    """Calculate causal lagged consumption features.

    Args:
        series: Time-ordered consumption values.
        lags: List of lag steps (default: [1, 7, 14, 30]).

    Returns:
        DataFrame containing columns lag_1, lag_7, etc.
    """
    if lags is None:
        lags = [1, 7, 14, 30]

    lag_dict = {}
    for lag in lags:
        lag_dict[f"lag_{lag}"] = series.shift(lag)

    return pd.DataFrame(lag_dict, index=series.index)


def calculate_rolling_features(
    series: pd.Series,
    windows: Optional[List[int]] = None,
    min_periods: int = 3,
) -> pd.DataFrame:
    """Calculate causal backward-looking rolling statistics.

    Args:
        series: Time-ordered consumption values.
        windows: List of window lengths in days (default: [7, 14, 30]).
        min_periods: Minimum observations required in window to calculate statistic.

    Returns:
        DataFrame with rolling mean, std, min, max for each window.
    """
    if windows is None:
        windows = [7, 14, 30]

    feature_dict = {}
    for w in windows:
        # Strictly closed='left' or shift(1) can be used to ensure we use strictly prior history
        # Here rolling window covers up to and including t
        roll = series.rolling(window=w, min_periods=min_periods)
        feature_dict[f"rolling_mean_{w}d"] = roll.mean()
        feature_dict[f"rolling_std_{w}d"] = roll.std()
        feature_dict[f"rolling_min_{w}d"] = roll.min()
        feature_dict[f"rolling_max_{w}d"] = roll.max()

    return pd.DataFrame(feature_dict, index=series.index)


def calculate_rolling_mad(
    series: pd.Series,
    window: int = 14,
    min_periods: int = 3,
) -> pd.Series:
    """Calculate rolling Median Absolute Deviation (MAD).

    MAD = 1.4826 * median(|x_i - median(x)|)
    """
    # Rolling median
    roll_med = series.rolling(window=window, min_periods=min_periods).median()
    # Absolute deviation from rolling median
    abs_dev = (series - roll_med).abs()
    roll_mad = abs_dev.rolling(window=window, min_periods=min_periods).median() * 1.4826
    roll_mad.name = f"rolling_mad_{window}d"
    return roll_mad


def calculate_baseline_deviations(
    series: pd.Series,
    baseline_window: int = 30,
    eps: float = 1e-4,
) -> pd.DataFrame:
    """Calculate standardized deviation of current reading from historical baseline.

    Uses strictly past observations (shifted by 1 day) to establish baseline.
    Deviation Z = (x_t - baseline_median) / (baseline_mad + eps)
    """
    past_series = series.shift(1)
    base_median = past_series.rolling(window=baseline_window, min_periods=5).median()
    base_mad = (
        (past_series - base_median).abs().rolling(window=baseline_window, min_periods=5).median()
        * 1.4826
    )

    deviation_z = (series - base_median) / (base_mad + eps)
    relative_ratio = series / (base_median + eps)

    return pd.DataFrame(
        {
            f"baseline_median_{baseline_window}d": base_median,
            f"baseline_mad_{baseline_window}d": base_mad,
            f"baseline_deviation_z_{baseline_window}d": deviation_z,
            f"baseline_ratio_{baseline_window}d": relative_ratio,
        },
        index=series.index,
    )


def calculate_persistent_reduction_streak(
    series: pd.Series,
    baseline_window: int = 30,
    reduction_threshold_ratio: float = 0.5,
    eps: float = 1e-4,
) -> pd.Series:
    """Detect persistent consecutive days of consumption reduced by > 50% vs historical baseline.

    Args:
        series: Chronological consumption series.
        baseline_window: Rolling days to determine normal consumption.
        reduction_threshold_ratio: Fraction of baseline below which is considered suppressed (0.50).
        eps: Safe denominator constant.

    Returns:
        Series containing count of consecutive low-consumption days at each timestamp.
    """
    past_series = series.shift(1)
    baseline = past_series.rolling(window=baseline_window, min_periods=5).median()

    is_reduced = (series < (baseline * reduction_threshold_ratio)) & (series.notna()) & (baseline > eps)

    streaks = []
    current_streak = 0
    for val in is_reduced:
        if val:
            current_streak += 1
        else:
            current_streak = 0
        streaks.append(current_streak)

    return pd.Series(streaks, index=series.index, name=f"reduction_streak_{baseline_window}d")


def extract_temporal_feature_set(
    series: pd.Series,
    dates: Optional[pd.DatetimeIndex] = None,
) -> pd.DataFrame:
    """Extract a full set of causal temporal features for a single consumer time series."""
    frames = [
        calculate_lagged_features(series),
        calculate_rolling_features(series),
        calculate_rolling_mad(series).to_frame(),
        calculate_baseline_deviations(series),
        calculate_persistent_reduction_streak(series).to_frame(),
    ]

    df_temporal = pd.concat(frames, axis=1)

    if dates is not None and len(dates) == len(series):
        df_temporal["dayofweek"] = dates.dayofweek
        df_temporal["is_weekend"] = dates.dayofweek.isin([5, 6]).astype(int)
        df_temporal["month"] = dates.month

    return df_temporal

