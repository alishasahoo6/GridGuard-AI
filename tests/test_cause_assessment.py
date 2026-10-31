"""Unit tests for evidence-based root-cause assessment engine."""

import unittest
import numpy as np
import pandas as pd

from src.classification.cause_assessment import (
    BaselineConfig,
    CauseAssessmentResult,
    CauseCategory,
    assess_probable_cause,
)


class TestCauseAssessment(unittest.TestCase):
    """Test suite for Cause Assessment decision logic, safety guards, and confidence policies."""

    def setUp(self) -> None:
        """Create standard baseline feature profile series for testing."""
        self.base_features = pd.Series({
            "valid_days_count": 100,
            "total_days": 100,
            "mean_consumption": 10.0,
            "std_consumption": 3.0,
            "cv_consumption": 0.30,
            "half_period_drop_ratio": 1.0,
            "max_zero_streak": 0,
            "max_missing_streak": 0,
            "missing_reading_ratio": 0.0,
            "zero_reading_ratio": 0.0,
            "negative_reading_count": 0,
            "monthly_cv": 0.20,
        })

    def test_normal_behaviour(self) -> None:
        """Nominal profile with low anomaly score classifies as NORMAL_BEHAVIOUR."""
        res = assess_probable_cause(
            consumer_id="CONS_NORM",
            feature_row=self.base_features,
            anomaly_score=0.20,
        )
        self.assertEqual(res.probable_cause, CauseCategory.NORMAL_BEHAVIOUR)
        self.assertEqual(res.cause_confidence, "NOT_AVAILABLE")
        self.assertIn("Nominal domestic or commercial", res.competing_hypotheses[0])

    def test_possible_theft_or_tampering(self) -> None:
        """Severe drop after established baseline classifies as POSSIBLE_THEFT_OR_TAMPERING."""
        theft_features = self.base_features.copy()
        theft_features["half_period_drop_ratio"] = 0.25  # 75% drop
        theft_features["mean_consumption"] = 15.0

        res = assess_probable_cause(
            consumer_id="CONS_THEFT",
            feature_row=theft_features,
            anomaly_score=0.85,
        )
        self.assertEqual(res.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)
        self.assertEqual(res.cause_confidence, "NOT_AVAILABLE")
        self.assertTrue(any("bypass" in h.lower() for h in res.competing_hypotheses))
        self.assertTrue(len(res.contradicting_evidence) > 0)

    def test_meter_malfunction_negative_readings(self) -> None:
        """Negative readings indicative of CT polarity reversal or sensor glitch."""
        fault_features = self.base_features.copy()
        fault_features["negative_reading_count"] = 8

        res = assess_probable_cause(
            consumer_id="CONS_FAULT_NEG",
            feature_row=fault_features,
            anomaly_score=0.75,
        )
        self.assertEqual(res.probable_cause, CauseCategory.METER_MALFUNCTION)
        self.assertTrue(any("reverse" in h.lower() for h in res.competing_hypotheses))

    def test_meter_malfunction_frozen_register(self) -> None:
        """Zero variance on non-zero consumption signals frozen register ADC."""
        frozen_features = self.base_features.copy()
        frozen_features["std_consumption"] = 0.0
        frozen_features["mean_consumption"] = 8.5

        res = assess_probable_cause(
            consumer_id="CONS_FROZEN",
            feature_row=frozen_features,
            anomaly_score=0.70,
        )
        self.assertEqual(res.probable_cause, CauseCategory.METER_MALFUNCTION)
        self.assertTrue(any("frozen" in h.lower() or "lockup" in h.lower() for h in res.competing_hypotheses))

    def test_communication_failure(self) -> None:
        """High missing ratio and long blackout streak indicates AMI telecom drop."""
        comm_features = self.base_features.copy()
        comm_features["missing_reading_ratio"] = 0.60
        comm_features["max_missing_streak"] = 55

        res = assess_probable_cause(
            consumer_id="CONS_COMM_FAIL",
            feature_row=comm_features,
            anomaly_score=0.65,
        )
        self.assertEqual(res.probable_cause, CauseCategory.COMMUNICATION_FAILURE)
        self.assertTrue(any("gateway" in h.lower() for h in res.competing_hypotheses))

    def test_seasonal_variation(self) -> None:
        """High seasonal monthly CV with moderate drop indicates weather cycle."""
        seasonal_features = self.base_features.copy()
        seasonal_features["monthly_cv"] = 0.85
        seasonal_features["half_period_drop_ratio"] = 0.70

        res = assess_probable_cause(
            consumer_id="CONS_SEASONAL",
            feature_row=seasonal_features,
            anomaly_score=0.55,
        )
        self.assertEqual(res.probable_cause, CauseCategory.SEASONAL_VARIATION)
        self.assertTrue(any("seasonal" in h.lower() for h in res.competing_hypotheses))

    def test_legitimate_abnormal_vacancy(self) -> None:
        """Continuous 95% zero usage across entire duration indicates vacant premise."""
        vacant_features = self.base_features.copy()
        vacant_features["zero_reading_ratio"] = 0.95
        vacant_features["half_period_drop_ratio"] = 1.0

        res = assess_probable_cause(
            consumer_id="CONS_VACANT",
            feature_row=vacant_features,
            anomaly_score=0.60,
        )
        self.assertEqual(res.probable_cause, CauseCategory.LEGITIMATE_ABNORMAL_CONSUMPTION)
        self.assertTrue(any("vacancy" in h.lower() for h in res.competing_hypotheses))

    def test_requires_review_insufficient_history(self) -> None:
        """Meters with < 30 days history must defer judgment to REQUIRES_REVIEW."""
        short_features = self.base_features.copy()
        short_features["valid_days_count"] = 18

        res = assess_probable_cause(
            consumer_id="CONS_SHORT",
            feature_row=short_features,
            anomaly_score=0.80,
        )
        self.assertEqual(res.probable_cause, CauseCategory.REQUIRES_REVIEW)
        self.assertTrue(any("Collect at least 30" in res.recommended_diagnostic_action for _ in [1]))

    def test_external_hardware_and_telemetry_logs(self) -> None:
        """Verified external logs take precedence when genuine hardware records exist."""
        res_meter = assess_probable_cause(
            consumer_id="CONS_EXT_MTR",
            feature_row=self.base_features,
            anomaly_score=0.30,
            external_meter_status="HARDWARE_FAULT_CT_OPEN",
        )
        self.assertEqual(res_meter.probable_cause, CauseCategory.METER_MALFUNCTION)

        res_comm = assess_probable_cause(
            consumer_id="CONS_EXT_COMM",
            feature_row=self.base_features,
            anomaly_score=0.30,
            external_comm_status="GATEWAY_OFFLINE_CARRIER_TIMEOUT",
        )
        self.assertEqual(res_comm.probable_cause, CauseCategory.COMMUNICATION_FAILURE)

    def test_valid_plus_missing_derives_total_days(self) -> None:
        """850 valid readings + 184 missing readings must produce 1,034 calendar days."""
        features = self.base_features.copy()
        features = features.drop("total_days", errors="ignore")
        features["valid_days_count"] = 850
        features["missing_reading_count"] = 184

        res = assess_probable_cause("METER_1034", features, anomaly_score=0.80)
        expected_fact = "Recorded history contains 850 valid readings out of 1034 calendar days."
        self.assertIn(expected_fact, res.observed_facts)

    def test_missing_total_days_without_hardcoded_100_fallback(self) -> None:
        """Missing total_days and missing count must not invent a 100-day fallback."""
        features = self.base_features.copy()
        features = features.drop(["total_days", "missing_reading_count"], errors="ignore")
        features["valid_days_count"] = 75

        res = assess_probable_cause("METER_NO_TOTAL", features, anomaly_score=0.40)
        self.assertFalse(any("out of 100 calendar days" in f for f in res.observed_facts))
        self.assertIn(
            "Recorded history contains 75 valid readings (total calendar duration unavailable).",
            res.observed_facts,
        )

    def test_empty_or_inconsistent_feature_records(self) -> None:
        """Handle empty Series and inconsistent total_days < valid_days defensibly."""
        # Case A: Inconsistent record where total_days < valid_days
        inconsistent_features = pd.Series({
            "valid_days_count": 850,
            "total_days": 100,  # Invalid: less than valid count
        })
        res_inconsistent = assess_probable_cause("METER_INCONSISTENT", inconsistent_features, anomaly_score=0.5)
        # Must reject the impossible 100-day total and not claim 850 out of 100
        self.assertFalse(any("850 valid readings out of 100" in f for f in res_inconsistent.observed_facts))
        self.assertIn(
            "Recorded history contains 850 valid readings (total calendar duration unavailable).",
            res_inconsistent.observed_facts,
        )

        # Case B: Completely empty Series
        empty_features = pd.Series(dtype=object)
        res_empty = assess_probable_cause("METER_EMPTY", empty_features, anomaly_score=0.5)
        self.assertEqual(res_empty.probable_cause, CauseCategory.REQUIRES_REVIEW)
        self.assertIn(
            "Recorded history contains 0 valid readings (total calendar duration unavailable).",
            res_empty.observed_facts,
        )


class TestStreamingBaselineRequirements(unittest.TestCase):
    """Test suite verifying context-aware baseline requirements for batch and streaming analysis."""

    def setUp(self) -> None:
        self.drop_features_30d = pd.Series({
            "valid_days_count": 30,
            "total_days": 30,
            "mean_consumption": 15.0,
            "std_consumption": 4.0,
            "cv_consumption": 0.27,
            "half_period_drop_ratio": 0.25,  # 75% drop
            "max_zero_streak": 0,
            "max_missing_streak": 0,
            "missing_reading_ratio": 0.0,
            "missing_reading_count": 0,
            "zero_reading_ratio": 0.0,
            "negative_reading_count": 0,
            "monthly_cv": 0.20,
        })

    def test_batch_analysis_requires_60_day_baseline(self) -> None:
        """Historical batch analysis preserves the 60-day baseline requirement."""
        # Case A: 45 valid days (< 60) with severe drop in batch mode -> REQUIRES_REVIEW
        features_45d = self.drop_features_30d.copy()
        features_45d["valid_days_count"] = 45
        features_45d["total_days"] = 45

        res_batch_45 = assess_probable_cause(
            consumer_id="CONS_BATCH_45",
            feature_row=features_45d,
            anomaly_score=0.85,
            baseline_config=BaselineConfig.batch(),
        )
        self.assertEqual(res_batch_45.probable_cause, CauseCategory.REQUIRES_REVIEW)

        # Also verify default invocation (no baseline_config argument) defaults to batch (60 days)
        res_batch_default = assess_probable_cause(
            consumer_id="CONS_BATCH_DEFAULT",
            feature_row=features_45d,
            anomaly_score=0.85,
        )
        self.assertEqual(res_batch_default.probable_cause, CauseCategory.REQUIRES_REVIEW)

        # Case B: 60 valid days (>= 60) with severe drop in batch mode -> POSSIBLE_THEFT_OR_TAMPERING
        features_60d = self.drop_features_30d.copy()
        features_60d["valid_days_count"] = 60
        features_60d["total_days"] = 60

        res_batch_60 = assess_probable_cause(
            consumer_id="CONS_BATCH_60",
            feature_row=features_60d,
            anomaly_score=0.85,
            baseline_config=BaselineConfig.batch(),
        )
        self.assertEqual(res_batch_60.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)

    def test_streaming_complete_30_day_window_establishes_baseline(self) -> None:
        """A complete 30-day streaming window establishes an active baseline under streaming configuration."""
        stream_cfg = BaselineConfig.streaming(window_size=30)

        # 30 valid days with 75% drop under streaming config -> POSSIBLE_THEFT_OR_TAMPERING
        res_stream = assess_probable_cause(
            consumer_id="CONS_STREAM_30",
            feature_row=self.drop_features_30d,
            anomaly_score=0.85,
            baseline_config=stream_cfg,
        )
        self.assertEqual(res_stream.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)
        self.assertTrue(any("30-day streaming window" in ce for ce in res_stream.contradicting_evidence))

        # Classification safety: nominal 30-day streaming window is NOT classified as theft
        nominal_features = self.drop_features_30d.copy()
        nominal_features["half_period_drop_ratio"] = 1.0
        res_nominal = assess_probable_cause(
            consumer_id="CONS_STREAM_NOM",
            feature_row=nominal_features,
            anomaly_score=0.10,
            baseline_config=stream_cfg,
        )
        self.assertEqual(res_nominal.probable_cause, CauseCategory.NORMAL_BEHAVIOUR)

    def test_streaming_short_history_cannot_establish_baseline(self) -> None:
        """Incomplete streaming history (< 30 valid days) cannot establish an unreliable baseline."""
        stream_cfg = BaselineConfig.streaming(window_size=30)

        for short_days in [10, 15, 25]:
            with self.subTest(short_days=short_days):
                short_features = self.drop_features_30d.copy()
                short_features["valid_days_count"] = short_days
                short_features["total_days"] = short_days

                res_short = assess_probable_cause(
                    consumer_id=f"CONS_STREAM_{short_days}",
                    feature_row=short_features,
                    anomaly_score=0.85,
                    baseline_config=stream_cfg,
                )
                self.assertEqual(res_short.probable_cause, CauseCategory.REQUIRES_REVIEW)
                self.assertTrue(any("Collect at least 30" in res_short.recommended_diagnostic_action for _ in [1]))

    def test_streaming_poor_quality_readings_cannot_establish_baseline(self) -> None:
        """High missingness or negative readings in streaming window prevent baseline establishment."""
        stream_cfg = BaselineConfig.streaming(window_size=30)

        # Case A: 30 calendar days but high missingness (10 missing, ratio 0.33 > 0.20 max)
        missing_features = self.drop_features_30d.copy()
        missing_features["valid_days_count"] = 20
        missing_features["missing_reading_count"] = 10
        missing_features["missing_reading_ratio"] = 0.333

        res_missing = assess_probable_cause(
            consumer_id="CONS_STREAM_MISSING",
            feature_row=missing_features,
            anomaly_score=0.85,
            baseline_config=stream_cfg,
        )
        self.assertNotEqual(res_missing.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)
        self.assertEqual(res_missing.probable_cause, CauseCategory.REQUIRES_REVIEW)

        # Case B: Negative readings (sensor fault) with 28 valid days
        corrupt_features = self.drop_features_30d.copy()
        corrupt_features["valid_days_count"] = 28
        corrupt_features["negative_reading_count"] = 2

        res_corrupt = assess_probable_cause(
            consumer_id="CONS_STREAM_CORRUPT",
            feature_row=corrupt_features,
            anomaly_score=0.85,
            baseline_config=stream_cfg,
        )
        self.assertNotEqual(res_corrupt.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)

    def test_backward_compatibility_and_defaults(self) -> None:
        """Verify BaselineConfig factory defaults, mode flags, and string parameter support."""
        batch_cfg = BaselineConfig.batch()
        self.assertEqual(batch_cfg.min_history_days, 30)
        self.assertEqual(batch_cfg.min_baseline_valid_days, 60)
        self.assertEqual(batch_cfg.mode, "BATCH")
        self.assertIsNone(batch_cfg.window_capacity)

        stream_cfg = BaselineConfig.streaming(window_size=30)
        self.assertEqual(stream_cfg.min_history_days, 30)
        self.assertEqual(stream_cfg.min_baseline_valid_days, 30)
        self.assertEqual(stream_cfg.window_capacity, 30)
        self.assertEqual(stream_cfg.mode, "STREAMING")

        # String mode support
        res_str_batch = assess_probable_cause(
            "C_STR_BATCH", self.drop_features_30d, anomaly_score=0.85, baseline_config="BATCH"
        )
        self.assertEqual(res_str_batch.probable_cause, CauseCategory.REQUIRES_REVIEW)

        res_str_stream = assess_probable_cause(
            "C_STR_STREAM", self.drop_features_30d, anomaly_score=0.85, baseline_config="STREAMING"
        )
        self.assertEqual(res_str_stream.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)

    def test_duplicate_readings_cannot_inflate_effective_total(self) -> None:
        """Duplicate readings cannot artificially inflate observation counts to meet window capacity."""
        stream_cfg = BaselineConfig.streaming(window_size=30)

        # 30 nominal records but 6 are duplicates -> effective distinct history is 24 days (< 30)
        dup_features = self.drop_features_30d.copy()
        dup_features["valid_days_count"] = 30
        dup_features["total_days"] = 30
        dup_features["duplicate_reading_count"] = 6

        res = assess_probable_cause(
            consumer_id="CONS_STREAM_DUP",
            feature_row=dup_features,
            anomaly_score=0.85,
            baseline_config=stream_cfg,
        )
        # Cannot establish theft baseline because effective distinct days is 24 < 30
        self.assertEqual(res.probable_cause, CauseCategory.REQUIRES_REVIEW)
        self.assertTrue(any("6 duplicate readings" in f for f in res.observed_facts))
        self.assertTrue(any("Collect at least 30" in res.recommended_diagnostic_action for _ in [1]))

    def test_missing_ratio_evaluated_against_window_capacity(self) -> None:
        """Streaming missingness is strictly evaluated against expected window capacity."""
        stream_cfg = BaselineConfig.streaming(window_size=30)

        # 22 valid days in a 30-day window with 8 missing readings (8/30 = 26.7% > 20% max)
        cap_features = self.drop_features_30d.copy()
        cap_features["valid_days_count"] = 22
        cap_features["total_days"] = 30
        cap_features["missing_reading_count"] = 8
        cap_features["missing_reading_ratio"] = 0.0  # Even if uncalibrated ratio field was passed as 0.0

        res = assess_probable_cause(
            consumer_id="CONS_STREAM_CAP_MISSING",
            feature_row=cap_features,
            anomaly_score=0.85,
            baseline_config=stream_cfg,
        )
        self.assertNotEqual(res.probable_cause, CauseCategory.POSSIBLE_THEFT_OR_TAMPERING)
        self.assertEqual(res.probable_cause, CauseCategory.REQUIRES_REVIEW)


if __name__ == "__main__":
    unittest.main()

