"""Unit tests for consumer profiling and aggregation features."""

import unittest
import numpy as np
import pandas as pd

from src.features.consumer_profiles import (
    calculate_profile_for_series,
    compute_max_streak_1d,
    extract_consumer_profiles_from_matrix,
)


class TestConsumerProfiles(unittest.TestCase):
    """Test suite for consumer profile feature extraction."""

    def test_zero_and_constant_consumption_series(self) -> None:
        """Verify behavior on a constant zero series and constant positive series."""
        # Case A: Constant zero series
        zeros = np.zeros(60)
        p_zero = calculate_profile_for_series(zeros)
        self.assertEqual(p_zero["mean_consumption"], 0.0)
        self.assertEqual(p_zero["std_consumption"], 0.0)
        self.assertEqual(p_zero["cv_consumption"], 0.0)
        self.assertEqual(p_zero["zero_reading_count"], 60)
        self.assertEqual(p_zero["max_zero_streak"], 60)
        self.assertEqual(p_zero["mean_daily_abs_change"], 0.0)

        # Case B: Constant non-zero series
        constant_10 = np.full(60, 10.0)
        p_const = calculate_profile_for_series(constant_10)
        self.assertEqual(p_const["mean_consumption"], 10.0)
        self.assertEqual(p_const["std_consumption"], 0.0)
        self.assertEqual(p_const["cv_consumption"], 0.0)
        self.assertEqual(p_const["zero_reading_count"], 0)
        self.assertEqual(p_const["mean_daily_abs_change"], 0.0)
        self.assertEqual(p_const["relative_daily_change"], 0.0)

    def test_missing_readings_and_streaks(self) -> None:
        """Verify missing reading counts, ratios, and streak tracking."""
        # 10 readings with 4 consecutive NaNs
        arr = np.array([5.0, 5.0, np.nan, np.nan, np.nan, np.nan, 5.0, 5.0, np.nan, 5.0])
        p = calculate_profile_for_series(arr)
        self.assertEqual(p["missing_reading_count"], 5)
        self.assertEqual(p["max_missing_streak"], 4)
        self.assertEqual(p["valid_days_count"], 5)
        self.assertEqual(p["usable_history_ratio"], 0.5)

    def test_all_missing_readings_safe_return(self) -> None:
        """Verify all-missing series does not raise exception and returns safe defaults."""
        all_na = np.full(30, np.nan)
        p = calculate_profile_for_series(all_na)
        self.assertEqual(p["valid_days_count"], 0)
        self.assertEqual(p["mean_consumption"], 0.0)
        self.assertEqual(p["missing_reading_count"], 30)
        self.assertEqual(p["max_missing_streak"], 30)

    def test_macro_drop_ratio_detection(self) -> None:
        """Verify half_period_drop_ratio accurately captures a 75% drop."""
        # 30 days at 20.0, followed by 30 days at 5.0
        drop_series = np.concatenate([np.full(30, 20.0), np.full(30, 5.0)])
        p = calculate_profile_for_series(drop_series)
        self.assertAlmostEqual(p["half_period_drop_ratio"], 0.25, delta=0.01)
        self.assertLess(p["trend_slope"], 0.0)

    def test_negative_readings_and_outliers(self) -> None:
        """Verify tracking of negative readings and high outliers."""
        arr = np.array([10.0, -5.0, 20.0, 1500.0, 0.0])
        p = calculate_profile_for_series(arr, outlier_threshold=1000.0)
        self.assertEqual(p["negative_reading_count"], 1)
        self.assertEqual(p["outlier_count_high"], 1)
        self.assertEqual(p["zero_reading_count"], 1)

    def test_extract_consumer_profiles_from_matrix(self) -> None:
        """Verify batch matrix feature extraction returns consistent DataFrame."""
        matrix = np.array([
            [10.0, 12.0, 14.0],
            [0.0, 0.0, 5.0],
        ])
        cids = ["C1", "C2"]
        df_out = extract_consumer_profiles_from_matrix(cids, matrix)
        self.assertEqual(len(df_out), 2)
        self.assertEqual(list(df_out["consumer_id"]), ["C1", "C2"])
        self.assertIn("mean_consumption", df_out.columns)
        self.assertIn("half_period_drop_ratio", df_out.columns)

    def test_zero_consumption_distinct_from_missing_telemetry_streaks(self) -> None:
        """Verify zero-consumption streaks and missing-telemetry streaks are computed independently."""
        # 12 readings: 3 zeros, then 2 NaNs, then 2 zeros, then 5 non-zero
        readings = np.array([5.0, 0.0, 0.0, 0.0, np.nan, np.nan, 0.0, 0.0, 10.0, 12.0, 8.0, 6.0])
        p = calculate_profile_for_series(readings)

        # NaNs must NOT be counted as zero-consumption days
        self.assertEqual(p["zero_reading_count"], 5)  # 3 + 2 = 5 zeros
        self.assertEqual(p["missing_reading_count"], 2)  # 2 NaNs
        self.assertEqual(p["valid_days_count"], 10)  # 12 - 2 = 10
        self.assertEqual(p["total_days"], 12)

        # Streak check: longest zero streak is 3 (broken by NaNs), longest missing streak is 2
        self.assertEqual(p["max_zero_streak"], 3)
        self.assertEqual(p["max_missing_streak"], 2)

    def test_streak_calculations_across_date_boundaries(self) -> None:
        """Verify streak counting across start, interior, and end boundary positions."""
        # Case A: Streak starting at index 0
        arr_start = np.array([0.0, 0.0, 0.0, 10.0, 20.0])
        self.assertEqual(compute_max_streak_1d(arr_start == 0.0), 3)

        # Case B: Streak ending at the final index
        arr_end = np.array([10.0, 20.0, 0.0, 0.0, 0.0, 0.0])
        self.assertEqual(compute_max_streak_1d(arr_end == 0.0), 4)

        # Case C: Multiple runs of equal length
        arr_multiple = np.array([0.0, 0.0, 10.0, 0.0, 0.0, 5.0])
        self.assertEqual(compute_max_streak_1d(arr_multiple == 0.0), 2)

    def test_baseline_statistics_with_missing_observations(self) -> None:
        """Verify central tendencies and dispersion exclude NaNs without zero-imputation."""
        # Readings: 10, NaN, 20, NaN, 30. Valid values: [10.0, 20.0, 30.0]
        readings = np.array([10.0, np.nan, 20.0, np.nan, 30.0])
        p = calculate_profile_for_series(readings)

        self.assertEqual(p["valid_days_count"], 3)
        self.assertEqual(p["missing_reading_count"], 2)
        self.assertEqual(p["total_days"], 5)

        # Valid values mean: (10 + 20 + 30) / 3 = 20.0 (NOT (10+20+30)/5 = 12.0)
        self.assertEqual(p["mean_consumption"], 20.0)
        self.assertEqual(p["median_consumption"], 20.0)
        # Population std of [10, 20, 30]: sqrt(((10-20)^2 + (20-20)^2 + (30-20)^2)/3) = sqrt(200/3) ≈ 8.1650
        self.assertAlmostEqual(p["std_consumption"], 8.1650, places=3)
        # CV: 8.1650 / 20.0001 ≈ 0.4082
        self.assertAlmostEqual(p["cv_consumption"], 8.1650 / 20.0, places=2)


if __name__ == "__main__":
    unittest.main()

