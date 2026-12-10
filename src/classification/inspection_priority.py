"""Inspection prioritization engine for GridGuard AI.

Assigns operational field-investigation priority by synthesizing anomaly severity,
historical baseline magnitude, corroborating evidence count, cause assessment,
and telemetry data-quality risks.
"""

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from src.classification.cause_assessment import CauseAssessmentResult, CauseCategory


class InspectionPriority(str, Enum):
    """Operational priority tier for on-site inspection or utility audit dispatch."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    ROUTINE = "ROUTINE"


@dataclass(frozen=True)
class InspectionPriorityAssignment:
    """Structured inspection priority output for an individual consumer.

    Attributes:
        consumer_id: Unique identifier of the consumer.
        priority: Final operational priority tier.
        priority_score: Composite 0.0 to 1.0 prioritization score.
        priority_rationale: Human-interpretable justification for the tier assignment.
        corroborating_evidence_count: Number of independent anomaly indicators present.
        data_quality_concerns: List of telemetry warnings that moderate priority.
        baseline_load_tier: Categorical magnitude of historical consumption.
    """
    consumer_id: str
    priority: InspectionPriority
    priority_score: float
    priority_rationale: str
    corroborating_evidence_count: int
    data_quality_concerns: List[str] = field(default_factory=list)
    baseline_load_tier: str = "MEDIUM"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["priority"] = self.priority.value
        return d


def assign_inspection_priority(
    consumer_id: str,
    anomaly_score: float,
    feature_row: pd.Series,
    cause_assessment: Optional[CauseAssessmentResult] = None,
) -> InspectionPriorityAssignment:
    """Assign operational inspection priority based on multi-criteria synthesis.

    CRITERIA:
      1. Anomaly score & anomaly persistence.
      2. Baseline load magnitude (revenue/safety exposure).
      3. Corroborating evidence count (independent physical & statistical signals).
      4. Telemetry data quality concerns (missingness streaks, low sample counts).
      5. Cause classification context (normal/seasonal vs theft/meter fault).

    POLICY:
      - Insufficient data (< 30 days) is downgraded to prevent misallocating field crews.
      - Normal or purely seasonal patterns are routed to ROUTINE or LOW.
      - High-impact commercial/heavy residential loads with corroborated drop are escalated.
    """
    data_quality_concerns: List[str] = []
    corroborating_count = 0

    valid_days = int(feature_row.get("valid_days_count", 0))
    mean_val = float(feature_row.get("mean_consumption", 0.0))
    drop_ratio = float(feature_row.get("half_period_drop_ratio", 1.0))
    zero_streak = int(feature_row.get("max_zero_streak", 0))
    missing_streak = int(feature_row.get("max_missing_streak", 0))
    missing_ratio = float(feature_row.get("missing_reading_ratio", 0.0))
    neg_count = int(feature_row.get("negative_reading_count", 0))
    cv_val = float(feature_row.get("cv_consumption", 0.0))
    std_val = float(feature_row.get("std_consumption", 0.0))

    # --- 1. Identify Data Quality Concerns ---
    if valid_days < 30:
        data_quality_concerns.append(f"Insufficient history: only {valid_days} valid readings (< 30 required).")
    if missing_ratio >= 0.40:
        data_quality_concerns.append(f"High data missingness: {missing_ratio*100:.1f}% readings absent.")
    if missing_streak >= 45:
        data_quality_concerns.append(f"Extended telemetry blackout: {missing_streak} consecutive days missing.")

    # --- 2. Count Corroborating Physical & Statistical Signals ---
    if drop_ratio < 0.50:
        corroborating_count += 1
    if zero_streak >= 14:
        corroborating_count += 1
    if neg_count > 0:
        corroborating_count += 1
    if cv_val >= 1.5 or (std_val == 0.0 and mean_val > 0.0):
        corroborating_count += 1
    if anomaly_score >= 0.65:
        corroborating_count += 1

    # --- 3. Evaluate Baseline Load Tier (Revenue & Grid Impact) ---
    if mean_val >= 25.0:
        baseline_load_tier = "VERY_HIGH"
        load_weight = 1.0
    elif mean_val >= 10.0:
        baseline_load_tier = "HIGH"
        load_weight = 0.8
    elif mean_val >= 3.0:
        baseline_load_tier = "MEDIUM"
        load_weight = 0.5
    else:
        baseline_load_tier = "LOW"
        load_weight = 0.2

    # --- 4. Calculate Composite Priority Score (0.0 to 1.0) ---
    # 45% anomaly score, 35% corroborating evidence density (max 5), 20% baseline load exposure
    norm_corroborating = min(1.0, corroborating_count / 4.0)
    composite_raw = (0.45 * anomaly_score) + (0.35 * norm_corroborating) + (0.20 * load_weight)

    # Moderate score if severe data quality concerns exist
    if valid_days < 30:
        composite_raw *= 0.40
    elif len(data_quality_concerns) >= 2:
        composite_raw *= 0.70

    priority_score = round(float(np.clip(composite_raw, 0.0, 1.0)), 4)

    # --- 5. Determine Operational Priority Tier & Rationale ---
    cause = cause_assessment.probable_cause if cause_assessment else None

    # Hard guardrail: Insufficient data (< 30 days) cannot be CRITICAL or HIGH
    if valid_days < 30:
        priority = InspectionPriority.ROUTINE if priority_score < 0.25 else InspectionPriority.LOW
        rationale = (
            f"Prioritized as {priority.value} due to insufficient telemetry history "
            f"({valid_days} days). Dispatching physical crew without adequate baseline is deferred."
        )
        return InspectionPriorityAssignment(
            consumer_id=consumer_id,
            priority=priority,
            priority_score=priority_score,
            priority_rationale=rationale,
            corroborating_evidence_count=corroborating_count,
            data_quality_concerns=data_quality_concerns,
            baseline_load_tier=baseline_load_tier,
        )

    # Normal behaviour filter
    if cause == CauseCategory.NORMAL_BEHAVIOUR or (anomaly_score < 0.35 and corroborating_count == 0):
        priority = InspectionPriority.ROUTINE
        rationale = "Nominal consumption within historical variance. No operational dispatch required."
        return InspectionPriorityAssignment(
            consumer_id=consumer_id,
            priority=priority,
            priority_score=priority_score,
            priority_rationale=rationale,
            corroborating_evidence_count=corroborating_count,
            data_quality_concerns=data_quality_concerns,
            baseline_load_tier=baseline_load_tier,
        )

    # Seasonal variation filter
    if cause == CauseCategory.SEASONAL_VARIATION and anomaly_score < 0.65:
        priority = InspectionPriority.LOW
        rationale = "Variance attributable to weather or agricultural cycles; field inspection deferred."
        return InspectionPriorityAssignment(
            consumer_id=consumer_id,
            priority=priority,
            priority_score=priority_score,
            priority_rationale=rationale,
            corroborating_evidence_count=corroborating_count,
            data_quality_concerns=data_quality_concerns,
            baseline_load_tier=baseline_load_tier,
        )

    # Communication failure filter (Network maintenance rather than theft inspection)
    if cause == CauseCategory.COMMUNICATION_FAILURE:
        priority = InspectionPriority.MEDIUM if priority_score >= 0.50 else InspectionPriority.LOW
        rationale = "Communication failure suspected. Routed to AMI telecom maintenance rather than revenue audit."
        return InspectionPriorityAssignment(
            consumer_id=consumer_id,
            priority=priority,
            priority_score=priority_score,
            priority_rationale=rationale,
            corroborating_evidence_count=corroborating_count,
            data_quality_concerns=data_quality_concerns,
            baseline_load_tier=baseline_load_tier,
        )

    # Tier mapping based on composite score & corroborating signals
    if priority_score >= 0.75 and corroborating_count >= 2:
        priority = InspectionPriority.CRITICAL
        rationale = (
            f"CRITICAL: High anomaly score ({anomaly_score:.2f}) with {corroborating_count} corroborating signals "
            f"and {baseline_load_tier} baseline load ({mean_val:.1f} units/day). Urgent on-site inspection warranted."
        )
    elif priority_score >= 0.58 or (anomaly_score >= 0.65 and corroborating_count >= 1):
        priority = InspectionPriority.HIGH
        rationale = (
            f"HIGH: Elevated anomaly score ({anomaly_score:.2f}) with corroborating evidence "
            f"({corroborating_count} signals). Inspection recommended within standard audit cycle."
        )
    elif priority_score >= 0.42 or anomaly_score >= 0.45:
        priority = InspectionPriority.MEDIUM
        rationale = (
            f"MEDIUM: Moderate anomaly indicators ({anomaly_score:.2f}, {corroborating_count} signals). "
            f"Queue for secondary automated monitoring or desk billing review."
        )
    elif priority_score >= 0.25:
        priority = InspectionPriority.LOW
        rationale = "LOW: Minor consumption discrepancy with low revenue impact. Continuous monitoring active."
    else:
        priority = InspectionPriority.ROUTINE
        rationale = "ROUTINE: Score within expected operational tolerance. No action required."

    return InspectionPriorityAssignment(
        consumer_id=consumer_id,
        priority=priority,
        priority_score=priority_score,
        priority_rationale=rationale,
        corroborating_evidence_count=corroborating_count,
        data_quality_concerns=data_quality_concerns,
        baseline_load_tier=baseline_load_tier,
    )

