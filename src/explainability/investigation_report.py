"""Deterministic forensic investigation report generator for GridGuard AI.

Produces structured multi-format forensic reports (JSON, CSV, Markdown, PDF)
for individual smart-meter anomaly investigations, detailing observed facts,
competing hypotheses, data quality risks, and operational inspection priorities.
"""

import csv
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from src.classification.cause_assessment import (
    CauseAssessmentResult,
    CauseCategory,
    assess_probable_cause,
)
from src.classification.inspection_priority import (
    InspectionPriority,
    InspectionPriorityAssignment,
    assign_inspection_priority,
)


@dataclass
class InvestigationReport:
    """Comprehensive investigation case dossier for an individual smart meter."""

    report_id: str
    consumer_id: str
    source_dataset: str
    observation_window: str
    evaluation_timestamp: str

    # Quantitative Anomaly Metrics
    anomaly_score: float
    anomaly_severity: str
    candidate_label: Optional[float]
    candidate_label_agreement: str

    # Actual vs Historical Baseline
    actual_vs_baseline_summary: Dict[str, Any]
    contributing_features: List[Dict[str, Any]]

    # Data Quality Warnings
    data_quality_warnings: List[str]

    # Objective Telemetry Facts vs Hypotheses
    observed_facts: List[str]
    competing_hypotheses: List[str]
    contradicting_evidence: List[str]

    # Root Cause Assessment
    probable_cause: str
    cause_confidence: str
    cause_confidence_explanation: str

    # Prioritization & Field Operations
    inspection_priority: str
    priority_score: float
    priority_rationale: str
    recommended_diagnostic_action: str

    # Metadata & Versioning
    report_version: str = "1.0.0"

    def to_dict(self) -> Dict[str, Any]:
        """Convert investigation report to serializable dictionary."""
        return asdict(self)

    def to_json(self, output_path: Optional[str] = None, indent: int = 2) -> str:
        """Export report to JSON string and optionally save to file."""
        data = self.to_dict()
        json_str = json.dumps(data, indent=indent, default=str)
        if output_path:
            p = Path(output_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json_str, encoding="utf-8")
        return json_str

    def to_csv(self, output_path: Optional[str] = None) -> str:
        """Export flattened key-value summary to CSV format."""
        flat_records = [
            ("report_id", self.report_id),
            ("consumer_id", self.consumer_id),
            ("source_dataset", self.source_dataset),
            ("observation_window", self.observation_window),
            ("evaluation_timestamp", self.evaluation_timestamp),
            ("anomaly_score", f"{self.anomaly_score:.4f}"),
            ("anomaly_severity", self.anomaly_severity),
            ("candidate_label", str(self.candidate_label) if self.candidate_label is not None else "N/A"),
            ("candidate_label_agreement", self.candidate_label_agreement),
            ("probable_cause", self.probable_cause),
            ("cause_confidence", self.cause_confidence),
            ("cause_confidence_explanation", self.cause_confidence_explanation),
            ("inspection_priority", self.inspection_priority),
            ("priority_score", f"{self.priority_score:.4f}"),
            ("priority_rationale", self.priority_rationale),
            ("recommended_action", self.recommended_diagnostic_action),
            ("observed_facts_count", str(len(self.observed_facts))),
            ("competing_hypotheses_count", str(len(self.competing_hypotheses))),
            ("data_quality_warnings_count", str(len(self.data_quality_warnings))),
            ("total_calendar_days", str(self.actual_vs_baseline_summary.get("total_days", "N/A"))),
            ("valid_days_count", str(self.actual_vs_baseline_summary.get("valid_days_count", "N/A"))),
            ("mean_consumption", str(self.actual_vs_baseline_summary.get("mean_consumption", "N/A"))),
            ("drop_ratio", str(self.actual_vs_baseline_summary.get("half_period_drop_ratio", "N/A"))),
            ("zero_streak_days", str(self.actual_vs_baseline_summary.get("max_zero_streak", "N/A"))),
            ("missing_streak_days", str(self.actual_vs_baseline_summary.get("max_missing_streak", "N/A"))),
            ("report_version", self.report_version),
        ]

        import io
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Field", "Value"])
        for k, v in flat_records:
            writer.writerow([k, v])
        csv_str = buf.getvalue()

        if output_path:
            p = Path(output_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(csv_str, encoding="utf-8")
        return csv_str

    def to_markdown(self) -> str:
        """Generate human-readable Markdown investigation audit dossier."""
        lines = [
            f"# GridGuard AI — Forensic Investigation Report: Consumer `{self.consumer_id}`",
            "",
            f"**Report ID:** `{self.report_id}` | **Generated:** {self.evaluation_timestamp} | **Version:** {self.report_version}",
            f"**Dataset Source:** `{self.source_dataset}` | **Observation Window:** {self.observation_window}",
            "",
            "---",
            "",
            "## 1. Executive Summary & Operational Priority",
            "",
            f"- **Inspection Priority:** **{self.inspection_priority}** (Composite Score: `{self.priority_score:.2f}`)",
            f"- **Anomaly Score:** `{self.anomaly_score:.4f}` ({self.anomaly_severity})",
            f"- **Probable Operational Cause:** `{self.probable_cause}`",
            f"- **Cause Confidence:** `{self.cause_confidence}`",
            f"> *Methodology Note:* {self.cause_confidence_explanation}",
            "",
            f"**Priority Rationale:**",
            f"> {self.priority_rationale}",
            "",
            f"**Recommended Diagnostic Action:**",
            f"> **{self.recommended_diagnostic_action}**",
            "",
            "---",
            "",
            "## 2. Telemetry Baseline vs Observed Deviations",
            "",
            "| Metric | Observed Value | Interpretation |",
            "|---|---|---|",
        ]

        for k, v in self.actual_vs_baseline_summary.items():
            lines.append(f"| `{k}` | `{v}` | Historical statistical profile feature |")

        lines.extend([
            "",
            "### Top Contributing Anomaly Signals",
            "",
            "| Feature | Feature Value | Direction / Deviation | Rationale |",
            "|---|---|---|---|",
        ])

        for feat in self.contributing_features:
            lines.append(
                f"| `{feat.get('name', 'N/A')}` | `{feat.get('value', 'N/A')}` | "
                f"`{feat.get('direction', 'N/A')}` | {feat.get('description', '')} |"
            )

        lines.extend([
            "",
            "---",
            "",
            "## 3. Objective Evidence & Hypothesis Analysis",
            "",
            "### Observed Facts (Verified Telemetric Measurements)",
        ])
        for fact in self.observed_facts:
            lines.append(f"- [x] {fact}")

        lines.extend([
            "",
            "### Competing Hypotheses (Alternative Explanations)",
        ])
        for hyp in self.competing_hypotheses:
            lines.append(f"- [ ] {hyp}")

        if self.contradicting_evidence:
            lines.extend([
                "",
                "### Contradicting Evidence & Constraints",
            ])
            for contra in self.contradicting_evidence:
                lines.append(f"- [!] {contra}")

        if self.data_quality_warnings:
            lines.extend([
                "",
                "---",
                "",
                "## 4. Telemetry Data Quality Warnings",
                "",
            ])
            for w in self.data_quality_warnings:
                lines.append(f"- ⚠️ {w}")

        lines.extend([
            "",
            "---",
            "",
            "## 5. Candidate Label Agreement & Audit Benchmark",
            "",
            f"- **Historical Candidate Label:** `{self.candidate_label if self.candidate_label is not None else 'N/A'}`",
            f"- **Label Agreement Status:** `{self.candidate_label_agreement}`",
            "",
            "> [!NOTE]",
            "> Candidate labels (`FLAG` or `CHK_STATE`) represent historical utility audit records, ",
            "> not absolute physical ground-truth. Anomaly scores reflect telemetric statistical divergence, ",
            "> and must never be interpreted as verified proof of theft without physical field inspection.",
            "",
        ])

        return "\n".join(lines)

    def generate_pdf(self, output_path: str) -> str:
        """Generate a clean, professional PDF investigation report using ReportLab.

        Args:
            output_path: Destination path for the generated PDF.

        Returns:
            The resolved string path to the created PDF file.
        """
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        doc = SimpleDocTemplate(
            str(out),
            pagesize=letter,
            leftMargin=40,
            rightMargin=40,
            topMargin=40,
            bottomMargin=40,
        )

        styles = getSampleStyleSheet()

        # Custom typography
        title_style = ParagraphStyle(
            "DocTitle",
            parent=styles["Heading1"],
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#1A365D"),
            fontName="Helvetica-Bold",
        )
        subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=styles["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#4A5568"),
            fontName="Helvetica",
        )
        h2_style = ParagraphStyle(
            "SectionH2",
            parent=styles["Heading2"],
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#2B6CB0"),
            fontName="Helvetica-Bold",
            spaceBefore=10,
            spaceAfter=4,
        )
        body_style = ParagraphStyle(
            "ReportBody",
            parent=styles["Normal"],
            fontSize=8.5,
            leading=11.5,
            textColor=colors.HexColor("#2D3748"),
            fontName="Helvetica",
        )
        bold_body = ParagraphStyle(
            "BoldReportBody",
            parent=body_style,
            fontName="Helvetica-Bold",
        )
        callout_style = ParagraphStyle(
            "Callout",
            parent=styles["Normal"],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#742A2A"),
            fontName="Helvetica-Oblique",
        )

        story = []

        # --- Header ---
        story.append(Paragraph("GRIDGUARD AI — FORENSIC INVESTIGATION REPORT", title_style))
        story.append(Paragraph(
            f"Consumer ID: <b>{self.consumer_id}</b> | Case Report ID: {self.report_id} | "
            f"Generated: {self.evaluation_timestamp} | Ver: {self.report_version}",
            subtitle_style,
        ))
        story.append(Spacer(1, 6))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#2B6CB0"), spaceAfter=8))

        # --- Executive Summary Box (Table) ---
        prio_color = colors.HexColor("#E53E3E") if self.inspection_priority in ["CRITICAL", "HIGH"] else colors.HexColor("#319795")
        
        summary_data = [
            [
                Paragraph("<b>Inspection Priority:</b>", bold_body),
                Paragraph(f"<font color='{prio_color.hexval()}'><b>{self.inspection_priority}</b></font> (Score: {self.priority_score:.2f})", body_style),
                Paragraph("<b>Anomaly Score:</b>", bold_body),
                Paragraph(f"<b>{self.anomaly_score:.4f}</b> ({self.anomaly_severity})", body_style),
            ],
            [
                Paragraph("<b>Probable Cause:</b>", bold_body),
                Paragraph(f"<b>{self.probable_cause}</b>", body_style),
                Paragraph("<b>Cause Confidence:</b>", bold_body),
                Paragraph(f"<b>{self.cause_confidence}</b>", body_style),
            ],
            [
                Paragraph("<b>Source Dataset:</b>", bold_body),
                Paragraph(f"{self.source_dataset}", body_style),
                Paragraph("<b>Label Agreement:</b>", bold_body),
                Paragraph(f"{self.candidate_label_agreement}", body_style),
            ],
        ]

        summary_table = Table(summary_data, colWidths=[110, 160, 110, 150])
        summary_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDF2F7")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 8))

        # --- Priority Rationale & Action ---
        action_data = [
            [
                Paragraph("<b>Priority Rationale:</b>", bold_body),
                Paragraph(self.priority_rationale, body_style),
            ],
            [
                Paragraph("<b>Recommended Diagnostic Action:</b>", bold_body),
                Paragraph(f"<b>{self.recommended_diagnostic_action}</b>", body_style),
            ],
        ]
        action_table = Table(action_data, colWidths=[130, 400])
        action_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEFCBF")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#D69E2E")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#ECC94B")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(action_table)
        story.append(Spacer(1, 10))

        # --- Section 2: Observed Facts vs Competing Hypotheses ---
        story.append(Paragraph("2. Objective Telemetry Evidence & Hypotheses", h2_style))

        evidence_data = [
            [
                Paragraph("<b>Observed Facts (Measurements)</b>", bold_body),
                Paragraph("<b>Competing Hypotheses & Explanations</b>", bold_body),
            ]
        ]

        facts_p = [Paragraph(f"• {f}", body_style) for f in self.observed_facts] or [Paragraph("None recorded", body_style)]
        hyps_p = [Paragraph(f"• {h}", body_style) for h in self.competing_hypotheses] or [Paragraph("None", body_style)]

        # Group facts and hypotheses into vertical table
        evidence_data.append([facts_p, hyps_p])
        evidence_table = Table(evidence_data, colWidths=[265, 265])
        evidence_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(evidence_table)
        story.append(Spacer(1, 10))

        # --- Section 3: Baseline vs Deviations & Contributing Features ---
        story.append(Paragraph("3. Telemetry Baseline & Signal Attributions", h2_style))

        feat_rows = [
            [
                Paragraph("<b>Signal / Feature</b>", bold_body),
                Paragraph("<b>Observed Value</b>", bold_body),
                Paragraph("<b>Direction</b>", bold_body),
                Paragraph("<b>Domain Meaning</b>", bold_body),
            ]
        ]
        for f in self.contributing_features[:5]:
            feat_rows.append([
                Paragraph(str(f.get("name", "")), body_style),
                Paragraph(str(f.get("value", "")), body_style),
                Paragraph(str(f.get("direction", "")), body_style),
                Paragraph(str(f.get("description", "")), body_style),
            ])

        feat_table = Table(feat_rows, colWidths=[130, 80, 80, 240])
        feat_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(feat_table)
        story.append(Spacer(1, 8))

        # --- Section 4: Data Quality Warnings & Disclaimer ---
        if self.data_quality_warnings:
            story.append(Paragraph("4. Telemetry Data Quality Warnings", h2_style))
            for w in self.data_quality_warnings:
                story.append(Paragraph(f"• <font color='#C53030'><b>WARNING:</b></font> {w}", body_style))
            story.append(Spacer(1, 6))

        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E0"), spaceAfter=6))
        disclaimer_text = (
            "<b>LEGAL & COMPLIANCE DISCLAIMER:</b> This report is generated algorithmically by GridGuard AI "
            "as a statistical decision-support aid. Statistical anomaly scores and probable causes DO NOT "
            "constitute legal proof of electricity theft or equipment tampering. Physical on-site inspection "
            "by authorized personnel is required prior to any punitive or billing remediation action."
        )
        story.append(Paragraph(disclaimer_text, callout_style))

        # Build PDF document
        doc.build(story)
        return str(out.resolve())


def build_investigation_report(
    consumer_id: str,
    source_dataset: str,
    anomaly_score: float,
    feature_row: pd.Series,
    candidate_label: Optional[float] = None,
    observation_window: str = "2014-2016",
    external_meter_status: Optional[str] = None,
    external_comm_status: Optional[str] = None,
    model_name: str = "statistical_v1.0",
) -> InvestigationReport:
    """Build a complete, verified investigation case dossier for an individual consumer.

    Synthesizes cause assessment, inspection priority, feature attributions,
    and telemetry baselines into a single immutable case artifact.
    """
    import hashlib

    # 1. Run Cause Assessment
    cause_res = assess_probable_cause(
        consumer_id=consumer_id,
        feature_row=feature_row,
        anomaly_score=anomaly_score,
        external_meter_status=external_meter_status,
        external_comm_status=external_comm_status,
    )

    # 2. Run Inspection Prioritization
    priority_res = assign_inspection_priority(
        consumer_id=consumer_id,
        anomaly_score=anomaly_score,
        feature_row=feature_row,
        cause_assessment=cause_res,
    )

    # 3. Anomaly Severity
    if anomaly_score >= 0.80:
        severity = "CRITICAL"
    elif anomaly_score >= 0.65:
        severity = "HIGH"
    elif anomaly_score >= 0.50:
        severity = "MEDIUM"
    elif anomaly_score >= 0.35:
        severity = "LOW"
    else:
        severity = "ROUTINE"

    # 4. Candidate Label Agreement
    if candidate_label is None or np.isnan(candidate_label):
        label_agreement = "LABEL_UNAVAILABLE"
    elif candidate_label == 1.0 and anomaly_score >= 0.50:
        label_agreement = "AGREEMENT_ANOMALOUS_POSITIVE"
    elif candidate_label == 0.0 and anomaly_score < 0.50:
        label_agreement = "AGREEMENT_NORMAL_NEGATIVE"
    elif candidate_label == 0.0 and anomaly_score >= 0.50:
        label_agreement = "DISAGREEMENT_BENCHMARK_FALSE_POSITIVE"
    else:
        label_agreement = "DISAGREEMENT_BENCHMARK_FALSE_NEGATIVE"

    # 5. Actual vs Baseline Summary
    raw_total = feature_row.get("total_days")
    valid_cnt = int(feature_row.get("valid_days_count", 0)) if pd.notna(feature_row.get("valid_days_count")) else 0
    if raw_total is not None and pd.notna(raw_total):
        try:
            val_t = int(raw_total)
            resolved_total = val_t if val_t >= valid_cnt and val_t > 0 else None
        except (ValueError, TypeError):
            resolved_total = None
    else:
        resolved_total = None

    if resolved_total is None:
        raw_miss = feature_row.get("missing_reading_count")
        if raw_miss is not None and pd.notna(raw_miss):
            try:
                val_m = int(raw_miss)
                resolved_total = valid_cnt + val_m if val_m >= 0 and (valid_cnt + val_m) > 0 else None
            except (ValueError, TypeError):
                resolved_total = None

    actual_vs_baseline = {
        "total_days": resolved_total if resolved_total is not None else "N/A",
        "valid_days_count": valid_cnt,
        "mean_consumption": round(float(feature_row.get("mean_consumption", 0.0)), 2),
        "median_consumption": round(float(feature_row.get("median_consumption", 0.0)), 2),
        "std_consumption": round(float(feature_row.get("std_consumption", 0.0)), 2),
        "cv_consumption": round(float(feature_row.get("cv_consumption", 0.0)), 2),
        "half_period_drop_ratio": round(float(feature_row.get("half_period_drop_ratio", 1.0)), 3),
        "max_zero_streak": int(feature_row.get("max_zero_streak", 0)),
        "max_missing_streak": int(feature_row.get("max_missing_streak", 0)),
    }

    # 6. Contributing Features
    contributing_features: List[Dict[str, Any]] = []
    drop_val = float(feature_row.get("half_period_drop_ratio", 1.0))
    if drop_val < 0.50:
        contributing_features.append({
            "name": "half_period_drop_ratio",
            "value": round(drop_val, 3),
            "direction": "HIGH_SUPPRESSION",
            "description": f"Consumption dropped by {(1.0 - drop_val)*100:.1f}% in the second half of observation.",
        })

    zero_strk = int(feature_row.get("max_zero_streak", 0))
    if zero_strk >= 14:
        contributing_features.append({
            "name": "max_zero_streak",
            "value": zero_strk,
            "direction": "PROLONGED_ZERO",
            "description": f"{zero_strk} consecutive days of zero recorded energy usage.",
        })

    neg_cnt = int(feature_row.get("negative_reading_count", 0))
    if neg_cnt > 0:
        contributing_features.append({
            "name": "negative_reading_count",
            "value": neg_cnt,
            "direction": "PHYSICAL_ANOMALY",
            "description": f"{neg_cnt} days with impossible negative consumption values.",
        })

    cv_val = float(feature_row.get("cv_consumption", 0.0))
    if cv_val >= 1.5:
        contributing_features.append({
            "name": "cv_consumption",
            "value": round(cv_val, 2),
            "direction": "HIGH_VOLATILITY",
            "description": f"Excessive load fluctuation (coefficient of variation {cv_val:.2f}).",
        })
    elif cv_val == 0.0 and actual_vs_baseline["mean_consumption"] > 0:
        contributing_features.append({
            "name": "cv_consumption",
            "value": 0.0,
            "direction": "FROZEN_REGISTER",
            "description": "Zero variance detected across non-zero consumption readings.",
        })

    # Fallback feature if none met specific thresholds
    if not contributing_features:
        contributing_features.append({
            "name": "mean_consumption",
            "value": actual_vs_baseline["mean_consumption"],
            "direction": "BASELINE_LEVEL",
            "description": "Consumption within typical expected operating bounds.",
        })

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    report_hash = hashlib.sha256(f"{consumer_id}_{anomaly_score}_{now_iso}".encode()).hexdigest()[:10].upper()
    report_id = f"GG-INV-{report_hash}"

    return InvestigationReport(
        report_id=report_id,
        consumer_id=consumer_id,
        source_dataset=source_dataset,
        observation_window=observation_window,
        evaluation_timestamp=now_iso,
        anomaly_score=round(anomaly_score, 4),
        anomaly_severity=severity,
        candidate_label=float(candidate_label) if candidate_label is not None and not np.isnan(candidate_label) else None,
        candidate_label_agreement=label_agreement,
        actual_vs_baseline_summary=actual_vs_baseline,
        contributing_features=contributing_features,
        data_quality_warnings=priority_res.data_quality_concerns,
        observed_facts=cause_res.observed_facts,
        competing_hypotheses=cause_res.competing_hypotheses,
        contradicting_evidence=cause_res.contradicting_evidence,
        probable_cause=cause_res.probable_cause.value,
        cause_confidence=cause_res.cause_confidence,
        cause_confidence_explanation=cause_res.cause_confidence_explanation,
        inspection_priority=priority_res.priority.value,
        priority_score=priority_res.priority_score,
        priority_rationale=priority_res.priority_rationale,
        recommended_diagnostic_action=cause_res.recommended_diagnostic_action or priority_res.priority_rationale,
        report_version="1.0.0",
    )

