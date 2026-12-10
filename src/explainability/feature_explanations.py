"""Deterministic forensic explanations and audit trail generator for GridGuard AI.

Translates mathematical anomaly signals into plain-English forensic findings
for utility inspection crews, strictly maintaining the boundary between
anomaly severity, data quality, and cause confidence.
"""

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd


class ReviewPriority(str, Enum):
    """Urgency level for physical meter inspection or meter-reader dispatch."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    ROUTINE = "ROUTINE"


@dataclass(frozen=True)
class ConsumerExplanationRecord:
    """Forensic audit summary and explanations for an individual smart meter."""
    consumer_id: str
    source_dataset: str
    anomaly_score: float
    anomaly_rank: int
    review_priority: str
    candidate_label: Optional[float]
    candidate_label_agreement: str
    cause_confidence: str
    forensic_findings: List[str]
    data_quality_flags: List[str]
    recommended_action: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def determine_review_priority(score: float, data_quality_warnings: List[str]) -> ReviewPriority:
    """Assign field review priority strictly based on score severity and data quality."""
    has_severe_data_issue = any("INSUFFICIENT" in w for w in data_quality_warnings)

    if score >= 0.80:
        return ReviewPriority.CRITICAL
    elif score >= 0.65:
        return ReviewPriority.HIGH
    elif score >= 0.50:
        return ReviewPriority.MEDIUM if not has_severe_data_issue else ReviewPriority.LOW
    elif score >= 0.35:
        return ReviewPriority.LOW
    else:
        return ReviewPriority.ROUTINE


def generate_consumer_explanation(
    consumer_id: str,
    feature_row: pd.Series,
    anomaly_score: float,
    anomaly_rank: int,
    source_dataset: str = "data.csv",
    candidate_label: Optional[float] = None,
    threshold: float = 0.50,
    population_medians: Optional[Dict[str, float]] = None,
) -> ConsumerExplanationRecord:
    """Generate deterministic, interpretable audit summary for a consumer.

    CRITICAL RULES:
    1. Never asserts 'confirmed theft' merely because an anomaly was detected.
    2. Explicitly keeps cause_confidence as NOT_AVAILABLE until Phase 4.
    3. Uses only verified feature values.
    """
    if population_medians is None:
        population_medians = {
            "cv_consumption": 0.60,
            "zero_reading_ratio": 0.05,
            "max_zero_streak": 5.0,
            "half_period_drop_ratio": 0.95,
        }

    findings: List[str] = []
    dq_flags: List[str] = []

    # 1. Macro Trend / Consumption Drop Check
    drop_ratio = feature_row.get("half_period_drop_ratio", 1.0)
    if pd.notna(drop_ratio) and drop_ratio < 0.50:
        reduction_pct = round((1.0 - drop_ratio) * 100, 1)
        findings.append(
            f"Macro Consumption Drop: Average daily consumption dropped by {reduction_pct}% "
            f"between the first and second half of the observation window."
        )

    # 2. Volatility Check
    cv = feature_row.get("cv_consumption", 0.0)
    pop_cv = population_medians.get("cv_consumption", 0.60)
    if pd.notna(cv) and cv > (pop_cv * 2.0):
        findings.append(
            f"Excess Volatility: Consumption coefficient of variation ({cv:.2f}) "
            f"is more than double the population baseline ({pop_cv:.2f})."
        )

    # 3. Zero Consumption Streak Check
    zero_streak = feature_row.get("max_zero_streak", 0)
    if zero_streak >= 14:
        findings.append(
            f"Extended Zero Streak: Meter recorded {zero_streak} consecutive days of zero consumption."
        )

    # 4. Outliers & Extremes
    neg_count = feature_row.get("negative_reading_count", 0)
    if neg_count > 0:
        dq_flags.append(f"NEGATIVE_READINGS: {neg_count} negative measurements recorded.")
        findings.append(
            f"Physical Measurement Anomaly: {neg_count} negative readings detected (indicates reverse CT or solar)."
        )

    missing_streak = feature_row.get("max_missing_streak", 0)
    if missing_streak >= 30:
        dq_flags.append(f"COMM_BLACKOUT: {missing_streak} consecutive missing readings.")
        findings.append(
            f"Communication Gap: Missing telemetry for {missing_streak} consecutive calendar days."
        )

    valid_days = feature_row.get("valid_days_count", 100)
    if valid_days < 30:
        dq_flags.append(f"INSUFFICIENT_HISTORY: Only {valid_days} valid days.")
        findings.append("Data Limitation: Sample size is too small for a high-confidence baseline assessment.")

    if not findings:
        findings.append("Consumption patterns adhere closely to expected domestic baseline statistics.")

    # Candidate Label Agreement
    if candidate_label is not None and pd.notna(candidate_label):
        lbl_int = int(candidate_label)
        is_pred_anom = anomaly_score >= threshold
        if lbl_int == 1 and is_pred_anom:
            label_agreement = "CONCORDANT_FLAGGED: Model flagged anomaly, concordant with candidate label 1."
        elif lbl_int == 0 and not is_pred_anom:
            label_agreement = "CONCORDANT_NORMAL: Model evaluated nominal, concordant with candidate label 0."
        elif lbl_int == 1 and not is_pred_anom:
            label_agreement = "DISCORDANT_FALSE_NEGATIVE: Candidate label is 1, but model scored below threshold."
        else:
            label_agreement = "DISCORDANT_FALSE_POSITIVE: Candidate label is 0, but model scored above threshold."
    else:
        label_agreement = "UNAVAILABLE: No candidate label provided for verification."

    # Priority and Recommended Action
    priority = determine_review_priority(anomaly_score, dq_flags)
    if priority in (ReviewPriority.CRITICAL, ReviewPriority.HIGH):
        action = "Dispatch physical field crew for meter seal and bypass inspection."
    elif priority == ReviewPriority.MEDIUM:
        action = "Schedule remote AMI diagnostic poll and review billing variance."
    else:
        action = "Routine automated monitoring. No manual dispatch required."

    return ConsumerExplanationRecord(
        consumer_id=consumer_id,
        source_dataset=source_dataset,
        anomaly_score=anomaly_score,
        anomaly_rank=anomaly_rank,
        review_priority=priority.value,
        candidate_label=float(candidate_label) if pd.notna(candidate_label) and candidate_label is not None else None,
        candidate_label_agreement=label_agreement,
        cause_confidence="NOT_AVAILABLE (Requires Phase 4 Cause-Classification Engine)",
        forensic_findings=findings,
        data_quality_flags=dq_flags if dq_flags else ["DATA_QUALITY_OK"],
        recommended_action=action,
    )

