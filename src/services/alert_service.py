"""Operational alert dispatching, deduplication, and cooldown service for GridGuard AI.

Evaluates real-time streaming assessments against utility dispatch rules, strictly segregates
communication dropouts from theft alerts, enforces configurable cooldowns, and generates
transparent, evidence-based alerts for grid operators.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from src.simulator.stream_processor import StreamingAssessment


class AlertSeverity(str, Enum):
    """Operational alert priority levels."""
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    COMMUNICATION = "COMMUNICATION"
    DATA_QUALITY = "DATA_QUALITY"


class AlertCategory(str, Enum):
    """Domain classifications for operational alerts."""
    SUSPECTED_THEFT = "SUSPECTED_THEFT"
    COMMUNICATION_DROPOUT = "COMMUNICATION_DROPOUT"
    METER_MALFUNCTION = "METER_MALFUNCTION"
    DATA_HYGIENE = "DATA_HYGIENE"
    ABNORMAL_CONSUMPTION = "ABNORMAL_CONSUMPTION"


@dataclass
class AlertRecord:
    """Operational incident alert raised by the real-time streaming monitor.

    Attributes:
        alert_id: Unique identifier string for this alert.
        timestamp: Measurement timestamp associated with the alert event.
        consumer_id: Identifier of the affected smart meter.
        severity: Alert severity level (CRITICAL, HIGH, MEDIUM, COMMUNICATION, DATA_QUALITY).
        category: Domain alert classification.
        anomaly_score: Model anomaly score at the time of alert.
        title: Short human-readable alert headline.
        summary: Clear narrative summary of the detected pattern.
        evidence: Specific contributing signals and telemetry facts.
        recommended_action: Actionable diagnostic step for utility dispatchers.
        is_suppressed: True if alert was suppressed due to active cooldown.
        is_simulated: Always True to identify synthetic streaming alerts.
    """
    alert_id: str
    timestamp: str
    consumer_id: str
    severity: AlertSeverity
    category: AlertCategory
    anomaly_score: float
    title: str
    summary: str
    evidence: List[str] = field(default_factory=list)
    recommended_action: str = ""
    is_suppressed: bool = False
    is_simulated: bool = True

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        d["category"] = self.category.value
        return d


class AlertService:
    """Evidence-based operational alerting service with deduplication and cooldowns."""

    def __init__(self, cooldown_days: int = 7) -> None:
        self.cooldown_days = cooldown_days
        self.alert_history: List[AlertRecord] = []
        
        # Track last alert date per (consumer_id, category): (cid, category) -> datetime.date
        self.last_alert_dates: Dict[Tuple[str, str], Any] = {}
        self._alert_counter: int = 0

    def evaluate_assessment(self, assessment: StreamingAssessment) -> Optional[AlertRecord]:
        """Evaluate a streaming assessment against operational dispatch rules.

        FORENSIC PRINCIPLES:
          1. Telecom dropouts / missing telemetry MUST raise COMMUNICATION alerts,
             NEVER automatic theft alerts.
          2. Negative readings or sensor errors raise DATA_QUALITY / METER_MALFUNCTION alerts.
          3. Alerts within the cooldown window are marked as is_suppressed to prevent alert fatigue.
        """
        cid = assessment.consumer_id
        score = assessment.anomaly_score
        cause = assessment.probable_cause
        priority = assessment.review_priority
        warnings = assessment.data_quality_warnings
        signals = assessment.contributing_signals

        alert_cand: Optional[Tuple[AlertSeverity, AlertCategory, str, str, str]] = None

        # Rule 1: Communication Dropout / Telemetry Blackout
        # Strictly separated from theft: routes to telecom maintenance
        if cause == "COMMUNICATION_FAILURE":
            alert_cand = (
                AlertSeverity.COMMUNICATION,
                AlertCategory.COMMUNICATION_DROPOUT,
                f"AMI Telecom Dropout: Meter {cid}",
                f"Continuous telemetry loss detected on consumer {cid}. Packet transmission is offline.",
                "Notify AMI Network Operations Center (NOC) to verify DCU gateway communications.",
            )

        # Rule 2: Meter Malfunction / Negative Readings
        elif cause == "METER_MALFUNCTION" or any("negative" in w.lower() for w in warnings):
            alert_cand = (
                AlertSeverity.DATA_QUALITY,
                AlertCategory.METER_MALFUNCTION,
                f"Hardware Glitch / Reverse CT Polarity: Meter {cid}",
                f"Anomalous negative readings or frozen meter register detected on consumer {cid}.",
                "Dispatch metering technician to inspect CT wiring polarity and test meter calibration.",
            )

        # Missing telemetry cannot substantiate a consumption alert.
        elif pd.isna(assessment.consumption_value):
            return None

        # Rule 3: Critical Theft / Sustained Bypass
        elif priority == "CRITICAL" or (score >= 0.80 and cause == "POSSIBLE_THEFT_OR_TAMPERING"):
            alert_cand = (
                AlertSeverity.CRITICAL,
                AlertCategory.SUSPECTED_THEFT,
                f"CRITICAL: Acute Load Collapse on Meter {cid}",
                f"Severe consumption reduction (score: {score:.2f}) with corroborating signals. Probable tamper/bypass.",
                "Dispatch revenue-protection field audit crew for on-site physical meter inspection.",
            )

        # Rule 4: High Priority Theft / Severe Load Drop
        elif priority == "HIGH" or score >= 0.65 or any("severe consumption drop" in s.lower() for s in signals):
            cat = AlertCategory.SUSPECTED_THEFT if (cause == "POSSIBLE_THEFT_OR_TAMPERING" or any("severe" in s.lower() for s in signals)) else AlertCategory.ABNORMAL_CONSUMPTION
            alert_cand = (
                AlertSeverity.HIGH,
                cat,
                f"HIGH: Elevated Anomaly Pattern on Meter {cid}",
                f"Elevated anomaly score ({score:.2f}) with corroborating load reduction signal(s).",
                "Conduct remote desk audit of billing history; schedule on-site verification within standard audit cycle.",
            )

        # Rule 5: Medium Severity Anomaly / Substantial Load Drop
        elif score >= 0.50 or priority == "MEDIUM" or any("consumption drop" in s.lower() for s in signals):
            alert_cand = (
                AlertSeverity.MEDIUM,
                AlertCategory.ABNORMAL_CONSUMPTION,
                f"MEDIUM: Noticeable Load Deviation on Meter {cid}",
                f"Substantial consumption reduction or deviation detected (score: {score:.2f}).",
                "Flag meter for automated trend tracking over next billing cycle.",
            )

        if alert_cand is None:
            return None

        sev, cat, title, summary, action = alert_cand

        # Check Cooldown Window
        curr_date = datetime.strptime(assessment.timestamp, "%Y-%m-%d").date()
        key = (cid, cat.value)
        is_suppressed = False

        if key in self.last_alert_dates:
            last_date = self.last_alert_dates[key]
            days_since = (curr_date - last_date).days
            if 0 <= days_since < self.cooldown_days:
                is_suppressed = True

        if not is_suppressed:
            self.last_alert_dates[key] = curr_date

        self._alert_counter += 1
        alert_id = f"ALT_{assessment.timestamp.replace('-', '')}_{cid}_{self._alert_counter:04d}"

        record = AlertRecord(
            alert_id=alert_id,
            timestamp=assessment.timestamp,
            consumer_id=cid,
            severity=sev,
            category=cat,
            anomaly_score=score,
            title=title,
            summary=summary,
            evidence=signals + warnings,
            recommended_action=action,
            is_suppressed=is_suppressed,
            is_simulated=True,
        )

        self.alert_history.append(record)
        return record

    def get_alert_history(self, include_suppressed: bool = True) -> List[AlertRecord]:
        """Return chronological alert records."""
        if include_suppressed:
            return list(self.alert_history)
        return [a for a in self.alert_history if not a.is_suppressed]

    def get_active_alerts(self, include_suppressed: bool = False) -> List[AlertRecord]:
        """Return active unsuppressed operational alerts."""
        return self.get_alert_history(include_suppressed=include_suppressed)

    def reset(self) -> None:
        """Reset alert history and cooldown tracking."""
        self.alert_history.clear()
        self.last_alert_dates.clear()
        self._alert_counter = 0
