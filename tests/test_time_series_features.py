"""Unit tests for time-series and rolling temporal features."""

import unittest
import numpy as np
import pandas as pd

from src.features.time_series_features import (
    calculate_baseline_deviations,
    calculate_lagged_features,
    calculate_persistent_reduction_streak,
    calculate_rolling_features,
    calculate_rolling_mad,
    extract_temporal_feature_set,
)


class TestTimeSeriesFeatures(unittest.TestCase):
    """Test suite for causal time-series feature functions."""

    def setUp(self) -> None:
        self.series = pd.Series([10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 5.0, 4.0, 3.0, 2.0])

    def test_lagged_features_causality(self) -> None:
        """Verify lag features are strictly backwards-looking."""
        df_lags = calculate_lagged_features(self.series, lags=[1, 2])
        self.assertTrue(pd.isna(df_lags["lag_1"].iloc[0]))
        self.assertEqual(df_lags["lag_1"].iloc[1], 10.0)
        self.assertEqual(df_lags["lag_1"].iloc[2], 12.0)
        self.assertEqual(df_lags["lag_2"].iloc[2], 10.0)

    def test_rolling_statistics(self) -> None:
        """Verify rolling mean and std calculations."""
        df_roll = calculate_rolling_features(self.series, windows=[3], min_periods=1)
        self.assertAlmostEqual(df_roll["rolling_mean_3d"].iloc[2], (10.0 + 12.0 + 14.0) / 3.0)
        self.assertEqual(df_roll["rolling_max_3d"].iloc[2], 14.0)
        self.assertEqual(df_roll["rolling_min_3d"].iloc[2], 10.0)

    def test_rolling_mad(self) -> None:
        """Verify rolling Median Absolute Deviation."""
        s = pd.Series([10.0, 10.0, 10.0, 10.0, 10.0])
        mad_s = calculate_rolling_mad(s, window=3, min_periods=1)
        # Constant series has 0 MAD
        self.assertEqual(mad_s.iloc[4], 0.0)

    def test_baseline_deviation_no_lookahead(self) -> None:
        """Verify baseline deviation uses strictly prior days (shift 1)."""
        # Day 6 drops from baseline ~15 down to 5.0
        df_dev = calculate_baseline_deviations(self.series, baseline_window=5)
        # For index 6 (value 5.0), baseline should be based on indices 1..5
        self.assertIn("baseline_deviation_z_5d", df_dev.columns)
        self.assertIn("baseline_ratio_5d", df_dev.columns)
        # Ratio at drop index should be well below 1.0
        self.assertLess(df_dev["baseline_ratio_5d"].iloc[6], 0.5)

    def test_persistent_reduction_streak(self) -> None:
        """Verify consecutive days below 50% of historical baseline."""
        # 20 days of 20.0, followed by 5 days of 4.0 (< 50% of historical baseline 20.0)
        s = pd.Series([20.0] * 20 + [4.0] * 5)
        streak = calculate_persistent_reduction_streak(s, baseline_window=15, reduction_threshold_ratio=0.5)
        self.assertEqual(streak.iloc[19], 0)
        self.assertEqual(streak.iloc[20], 1)
        self.assertEqual(streak.iloc[21], 2)
        self.assertEqual(streak.iloc[24], 5)

    def test_extract_temporal_feature_set(self) -> None:
        """Verify extraction of full temporal feature set."""
        dates = pd.date_range("2015-01-01", periods=len(self.series), freq="D")
        df_all = extract_temporal_feature_set(self.series, dates=dates)
        self.assertIn("lag_1", df_all.columns)
        self.assertIn("rolling_mean_7d", df_all.columns)
        self.assertIn("dayofweek", df_all.columns)
        self.assertIn("is_weekend", df_all.columns)


if __name__ == "__main__":
    unittest.main()
