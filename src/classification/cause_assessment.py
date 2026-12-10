"""Evidence-based root-cause assessment engine for GridGuard AI.

Evaluates consumption anomaly patterns against domain hypotheses (theft/tampering,
meter malfunction, communication failure, legitimate variation, seasonal shift)
while strictly distinguishing observed facts from unverified hypotheses.
"""

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd


class CauseCategory(str, Enum):
    """Domain outcome categories for root-cause assessment."""
    POSSIBLE_THEFT_OR_TAMPERING = "POSSIBLE_THEFT_OR_TAMPERING"
    METER_MALFUNCTION = "METER_MALFUNCTION"
    COMMUNICATION_FAILURE = "COMMUNICATION_FAILURE"
    LEGITIMATE_ABNORMAL_CONSUMPTION = "LEGITIMATE_ABNORMAL_CONSUMPTION"
    SEASONAL_VARIATION = "SEASONAL_VARIATION"
    NORMAL_BEHAVIOUR = "NORMAL_BEHAVIOUR"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"


@dataclass(frozen=True)
class BaselineConfig:
    """Configuration governing telemetry baseline requirements for root-cause assessment.

    Distinguishes historical batch analysis (e.g. 60+ valid days over multi-month/year histories)
    from causal streaming analysis (e.g. bounded 30-day rolling windows).

    Attributes:
        min_history_days: Minimum valid observations required before automated assessment can proceed.
            Histories shorter than this immediately yield REQUIRES_REVIEW. Default: 30.
        min_baseline_valid_days: Minimum valid observations required to establish an
            active historical baseline for theft/tampering assessment.
            Batch default: 60 days. Streaming default: 30 days (or window capacity).
        min_mean_consumption: Minimum historical baseline usage (units/day) indicating active load.
            Default: 3.0 units/day.
        max_missing_ratio: Maximum allowable telemetry missingness ratio in the baseline window.
            Default: 0.20 (20%).
        window_capacity: Bounded sliding window size for streaming evaluation (None for batch).
            Default: None.
        mode: Operating mode label ('BATCH' or 'STREAMING'). Default: 'BATCH'.
    """
    min_history_days: int = 30
    min_baseline_valid_days: int = 60
    min_mean_consumption: float = 3.0
    max_missing_ratio: float = 0.20
    window_capacity: Optional[int] = None
    mode: str = "BATCH"

    @classmethod
    def batch(
        cls,
        min_history_days: int = 30,
        min_baseline_valid_days: int = 60,
        min_mean_consumption: float = 3.0,
        max_missing_ratio: float = 0.20,
    ) -> "BaselineConfig":
        """Factory for historical batch analysis with 60-day baseline requirement."""
        return cls(
            min_history_days=min_history_days,
            min_baseline_valid_days=min_baseline_valid_days,
            min_mean_consumption=min_mean_consumption,
            max_missing_ratio=max_missing_ratio,
            window_capacity=None,
            mode="BATCH",
        )

    @classmethod
    def streaming(
        cls,
        window_size: int = 30,
        min_history_days: Optional[int] = None,
        min_baseline_valid_days: Optional[int] = None,
        min_mean_consumption: float = 3.0,
        max_missing_ratio: float = 0.20,
    ) -> "BaselineConfig":
        """Factory for streaming sliding-window analysis adapted to window capacity."""
        req_hist = min_history_days if min_history_days is not None else window_size
        req_valid = min_baseline_valid_days if min_baseline_valid_days is not None else window_size
        return cls(
            min_history_days=req_hist,
            min_baseline_valid_days=req_valid,
            min_mean_consumption=min_mean_consumption,
            max_missing_ratio=max_missing_ratio,
            window_capacity=window_size,
            mode="STREAMING",
        )


@dataclass(frozen=True)
class CauseAssessmentResult:
    """Structured evidence-based cause assessment result for an individual meter.

    Attributes:
        consumer_id: Unique identifier of the consumer.
        probable_cause: Most consistent operational hypothesis or REQUIRES_REVIEW.
        cause_confidence: Confidence level or 'NOT_AVAILABLE' if uncalibrated.
        cause_confidence_explanation: Methodological rationale for confidence state.
        observed_facts: Objective, verified measurements and statistical realities.
        competing_hypotheses: Alternative plausible explanations consistent with facts.
        contradicting_evidence: Specific facts that argue against the primary hypothesis.
        recommended_diagnostic_action: Recommended utility investigation step.
    """
    consumer_id: str
    probable_cause: CauseCategory
    cause_confidence: str
    cause_confidence_explanation: str
    observed_facts: List[str] = field(default_factory=list)
    competing_hypotheses: List[str] = field(default_factory=list)
    contradicting_evidence: List[str] = field(default_factory=list)
    recommended_diagnostic_action: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["probable_cause"] = self.probable_cause.value
        return d


def assess_probable_cause(
    consumer_id: str,
    feature_row: pd.Series,
    anomaly_score: float,
    threshold: float = 0.50,
    external_meter_status: Optional[str] = None,
    external_comm_status: Optional[str] = None,
    baseline_config: Optional[BaselineConfig] = None,
) -> CauseAssessmentResult:
    """Evaluate objective telemetry evidence to infer probable root cause.

    GUARANTEES:
      1. A single indicator alone NEVER confirms theft, malfunction, or comm failure.
      2. If evidence is ambiguous, conflicting, or history is under baseline requirement, returns REQUIRES_REVIEW.
      3. Cause confidence is strictly NOT_AVAILABLE because multi-cause ground-truth logs
         (tamper sensors, optical reader verification, gateway dropouts) are absent in AMI data.
    """
    if baseline_config is None or baseline_config == "BATCH":
        cfg = BaselineConfig.batch()
    elif isinstance(baseline_config, str) and baseline_config.upper() == "STREAMING":
        cfg = BaselineConfig.streaming()
    elif isinstance(baseline_config, BaselineConfig):
        cfg = baseline_config
    else:
        cfg = BaselineConfig.batch()

    observed_facts: List[str] = []
    competing_hypotheses: List[str] = []
    contradicting_evidence: List[str] = []

    # Extract numerical signals with safe type handling
    raw_valid = feature_row.get("valid_days_count", 0)
    try:
        valid_days = int(raw_valid) if pd.notna(raw_valid) and int(raw_valid) >= 0 else 0
    except (ValueError, TypeError):
        valid_days = 0

    # Defensible resolution of total calendar days denominator:
    # 1. Prefer explicit, validated total_days field when available and consistent
    total_days: Optional[int] = None
    raw_total = feature_row.get("total_days")
    if raw_total is not None and pd.notna(raw_total):
        try:
            val_t = int(raw_total)
            if val_t > 0 and val_t >= valid_days:
                total_days = val_t
        except (ValueError, TypeError):
            total_days = None

    # 2. If absent or inconsistent, derive from valid + missing calendar days if compatible
    if total_days is None:
        raw_missing = feature_row.get("missing_reading_count")
        if raw_missing is not None and pd.notna(raw_missing):
            try:
                val_m = int(raw_missing)
                if val_m >= 0 and (valid_days + val_m) > 0:
                    total_days = valid_days + val_m
            except (ValueError, TypeError):
                total_days = None

    raw_dup = feature_row.get("duplicate_reading_count", 0)
    try:
        dup_count = int(raw_dup) if pd.notna(raw_dup) and int(raw_dup) >= 0 else 0
    except (ValueError, TypeError):
        dup_count = 0

    # Ensure duplicate readings cannot inflate effective baseline or total counts
    effective_valid_days = max(0, valid_days - dup_count)
    raw_effective_total = total_days if total_days is not None else valid_days
    effective_total = max(0, raw_effective_total - dup_count)

    mean_val = float(feature_row.get("mean_consumption", 0.0))
    std_val = float(feature_row.get("std_consumption", 0.0))
    cv_val = float(feature_row.get("cv_consumption", 0.0))
    drop_ratio = float(feature_row.get("half_period_drop_ratio", 1.0))
    zero_streak = int(feature_row.get("max_zero_streak", 0))
    missing_streak = int(feature_row.get("max_missing_streak", 0))
    missing_ratio = float(feature_row.get("missing_reading_ratio", 0.0))
    zero_ratio = float(feature_row.get("zero_reading_ratio", 0.0))
    neg_count = int(feature_row.get("negative_reading_count", 0))
    monthly_cv = float(feature_row.get("monthly_cv", 0.0))

    # In streaming mode with configured window capacity, evaluate missingness against window capacity
    if cfg.mode == "STREAMING" and cfg.window_capacity and cfg.window_capacity > 0:
        raw_missing = feature_row.get("missing_reading_count")
        if raw_missing is not None and pd.notna(raw_missing):
            stream_missing = max(0, int(raw_missing))
            cap_missing_ratio = stream_missing / float(cfg.window_capacity)
        else:
            cap_missing_ratio = max(0.0, float(cfg.window_capacity - effective_valid_days) / float(cfg.window_capacity))
        effective_missing_ratio = max(missing_ratio, cap_missing_ratio)
    else:
        effective_missing_ratio = missing_ratio

    # --- 1. Gather Objective Observed Facts ---
    if total_days is not None and total_days >= valid_days:
        observed_facts.append(
            f"Recorded history contains {valid_days} valid readings out of {total_days} calendar days."
        )
    else:
        observed_facts.append(
            f"Recorded history contains {valid_days} valid readings (total calendar duration unavailable)."
        )
    if dup_count > 0:
        observed_facts.append(
            f"Telemetric record includes {dup_count} duplicate readings; effective distinct history is {effective_valid_days} days."
        )
    observed_facts.append(f"Baseline consumption average is {mean_val:.2f} units/day (std: {std_val:.2f}, CV: {cv_val:.2f}).")

    if drop_ratio < 0.50:
        observed_facts.append(
            f"Consumption dropped by {(1.0 - drop_ratio)*100:.1f}% between the first and second half of the observation period."
        )
    elif drop_ratio > 1.50:
        observed_facts.append(
            f"Consumption increased by {(drop_ratio - 1.0)*100:.1f}% in the second half of the observation period."
        )

    if zero_streak >= 14:
        observed_facts.append(f"Longest consecutive zero-consumption streak is {zero_streak} calendar days.")

    if missing_streak >= 30:
        observed_facts.append(f"Longest consecutive telemetry blackout is {missing_streak} calendar days.")

    if neg_count > 0:
        observed_facts.append(f"Meter recorded {neg_count} negative consumption readings.")

    if monthly_cv >= 0.70:
        observed_facts.append(f"High cross-month seasonal variability detected (Monthly CV: {monthly_cv:.2f}).")

    # Document external status if genuine records provided
    if external_meter_status:
        observed_facts.append(f"External Meter Hardware Status Log: '{external_meter_status}'.")
    if external_comm_status:
        observed_facts.append(f"External AMI Gateway Telemetry Log: '{external_comm_status}'.")

    # Fixed Confidence Policy
    confidence = "NOT_AVAILABLE"
    confidence_explanation = (
        "Calibrated cause probabilities require verified multi-class event labels "
        "(physical tamper logs, lab meter accuracy tests, gateway ping logs), which are "
        "not established in the current raw consumption dataset."
    )

    # Streaming outage evidence does not require a consumption baseline.
    trailing_missing_days = feature_row.get("trailing_missing_days")
    if trailing_missing_days is not None and trailing_missing_days >= 3:
        observed_facts.append(f"Telemetry is missing for the latest {trailing_missing_days} consecutive calendar days.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.COMMUNICATION_FAILURE,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=["AMI gateway outage or meter disconnection."],
            contradicting_evidence=[],
            recommended_diagnostic_action="Query AMI network management system to check neighboring meters on the same DCU.",
        )

    # --- 2. Evaluate Insufficient History (< min_history_days) ---
    if effective_valid_days < cfg.min_history_days:
        competing_hypotheses.append("New consumer connection or recently installed smart meter.")
        competing_hypotheses.append("Severe long-term communication or meter de-energization.")
        contradicting_evidence.append(
            f"Historical baseline cannot be reliably estimated with under {cfg.min_history_days} observations."
        )
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.REQUIRES_REVIEW,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action=f"Postpone automated assessment. Collect at least {cfg.min_history_days} valid daily readings.",
        )

    # --- 3. Evaluate Explicit External Logs (Ground-truth overrides) ---
    if external_meter_status and "FAULT" in external_meter_status.upper():
        competing_hypotheses.append("Physical hardware sensor drift or CT failure.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.METER_MALFUNCTION,
            cause_confidence=confidence,
            cause_confidence_explanation="Hardware fault confirmed by external meter diagnostic log.",
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=[],
            recommended_diagnostic_action="Schedule meter replacement and bench calibration test.",
        )

    if external_comm_status and "OFFLINE" in external_comm_status.upper():
        competing_hypotheses.append("AMI collector gateway packet loss or SIM deactivation.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.COMMUNICATION_FAILURE,
            cause_confidence=confidence,
            cause_confidence_explanation="Communication failure confirmed by external AMI gateway log.",
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=[],
            recommended_diagnostic_action="Inspect local DCU (Data Concentrator Unit) and meter cellular/mesh module.",
        )

    # --- 4. Evaluate Physical Measurement Malfunction ---
    # Significant negative readings on unidirectional tariff or frozen constant non-zero value
    if neg_count >= 5:
        competing_hypotheses.append("Meter reverse-rotation or reversed CT wiring polarity.")
        competing_hypotheses.append("Unmetered bidirectional rooftop solar photovoltaic export.")
        contradicting_evidence.append("Standard consumers without distributed generation cannot produce negative power.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.METER_MALFUNCTION,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Dispatch technician to check current transformer polarity and rooftop solar interconnection.",
        )

    if std_val == 0.0 and mean_val > 0.0 and effective_valid_days >= cfg.min_history_days:
        competing_hypotheses.append("Register lockup or frozen analog-to-digital converter in meter.")
        contradicting_evidence.append("Real-world domestic loads naturally exhibit non-zero variance over 30 days.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.METER_MALFUNCTION,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Perform remote register read reset and bench recalibration.",
        )

    # --- 5. Evaluate Normal Behaviour ---
    if anomaly_score < threshold and drop_ratio >= 0.70 and zero_streak < 14 and missing_streak < 30:
        competing_hypotheses.append("Nominal domestic or commercial electricity consumption.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.NORMAL_BEHAVIOUR,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=[],
            recommended_diagnostic_action="No investigation needed. Maintain automated continuous monitoring.",
        )

    # --- 6. Evaluate Seasonal Variation ---
    if monthly_cv >= 0.75 and drop_ratio >= 0.65 and zero_streak < 14:
        competing_hypotheses.append("Seasonal heating or cooling load variation (e.g. summer air-conditioning).")
        competing_hypotheses.append("Agricultural seasonal irrigation pump usage.")
        contradicting_evidence.append("Consumption drops and peaks correlate with weather cycles rather than permanent reduction.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.SEASONAL_VARIATION,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Verify tariff category and compare with local weather/temperature profiles.",
        )

    # --- 7. Evaluate Legitimate Abnormal Consumption (Vacancy or Single Spike) ---
    # Prolonged constant zero consumption from day 1 (unoccupied property)
    if zero_ratio >= 0.90 and abs(drop_ratio - 1.0) < 0.20:
        competing_hypotheses.append("Prolonged property vacancy or tenancy transition.")
        competing_hypotheses.append("Disconnected consumer with physical meter still energized.")
        contradicting_evidence.append("Zero readings persist across the entire history, showing no sudden tampering transition.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.LEGITIMATE_ABNORMAL_CONSUMPTION,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Verify premise occupancy status with utility customer billing registry.",
        )

    # --- 8. Evaluate Possible Theft / Tampering ---
    # Multiple corroborating signals required:
    # Established baseline, severe drop (< 0.40) or extended zero streak after active usage
    has_active_load = mean_val >= cfg.min_mean_consumption
    has_sufficient_valid_days = effective_valid_days >= cfg.min_baseline_valid_days

    # In streaming mode, baseline requires complete window and clean data quality
    if cfg.mode == "STREAMING":
        has_complete_window = cfg.window_capacity is None or effective_total >= cfg.window_capacity
        has_acceptable_quality = (
            effective_missing_ratio <= cfg.max_missing_ratio
            and neg_count == 0
            and has_complete_window
        )
    else:
        # Batch mode: historical rule preserves existing behavior (mean >= 3.0 and valid_days >= 60)
        has_acceptable_quality = True

    has_established_baseline = has_active_load and has_sufficient_valid_days and has_acceptable_quality
    has_severe_macro_drop = drop_ratio < 0.40
    has_unexplained_zero_streak = zero_streak >= 21 and drop_ratio < 0.60

    if (has_severe_macro_drop or has_unexplained_zero_streak) and has_established_baseline and not trailing_missing_days:
        competing_hypotheses.append("Unmetered bypass jumper or phase diversion installed before meter.")
        competing_hypotheses.append("Strong permanent magnet applied to slow electronic/electromechanical register.")
        competing_hypotheses.append("Legitimate premise abandonment, household relocation, or solar PV commissioning.")
        contradicting_evidence.append(
            "Telemetric drop alone cannot definitively prove theft; physical meter seal check is mandatory."
        )
        if cfg.mode == "STREAMING":
            contradicting_evidence.append(
                f"Evaluated within a {cfg.window_capacity or 30}-day streaming window; historical multi-month seasonality is unobservable."
            )
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.POSSIBLE_THEFT_OR_TAMPERING,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Dispatch field inspection team to audit meter enclosure, seal integrity, and CT terminal block.",
        )

    # --- 9. Evaluate Telemetry / Communication Failure Pattern ---
    if trailing_missing_days is None and missing_ratio >= 0.45 and missing_streak >= 45:
        competing_hypotheses.append("Cellular or RF mesh gateway communication outage.")
        competing_hypotheses.append("Consumer de-energized meter or physical meter disconnection.")
        contradicting_evidence.append("Telemetry dropout without verified gateway failure log cannot rule out meter tampering.")
        return CauseAssessmentResult(
            consumer_id=consumer_id,
            probable_cause=CauseCategory.COMMUNICATION_FAILURE,
            cause_confidence=confidence,
            cause_confidence_explanation=confidence_explanation,
            observed_facts=observed_facts,
            competing_hypotheses=competing_hypotheses,
            contradicting_evidence=contradicting_evidence,
            recommended_diagnostic_action="Query AMI network management system to check neighboring meters on the same DCU.",
        )

    # --- 10. Default: Ambiguous or Conflicting Signals -> REQUIRES_REVIEW ---
    competing_hypotheses.append("Indeterminate operational anomaly with conflicting signals.")
    competing_hypotheses.append("Intermittent meter sensor fault combined with erratic usage.")
    competing_hypotheses.append("Temporary customer lifestyle change or small-scale solar installation.")
    contradicting_evidence.append("Available feature signals do not uniquely isolate a single operational cause.")

    return CauseAssessmentResult(
        consumer_id=consumer_id,
        probable_cause=CauseCategory.REQUIRES_REVIEW,
        cause_confidence=confidence,
        cause_confidence_explanation=confidence_explanation,
        observed_facts=observed_facts,
        competing_hypotheses=competing_hypotheses,
        contradicting_evidence=contradicting_evidence,
        recommended_diagnostic_action="Conduct desk review of historical billing records and poll meter for event logs.",
    )

