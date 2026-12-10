"""GridGuard AI — Reusable Presentation UI Components.

Phase 9.2: Reusable Streamlit Presentation Components.
Provides presentation helpers (metric_card, status_badge, callout_banner, section_header,
consumer_identification_header, transformer_identification_header) that enforce the GridGuard
Enterprise Dark design language without altering any underlying business logic or calculation routines.
"""

from typing import Any, Optional
try:
    import streamlit as st
except ImportError:
    st = None

from .theme import (
    COLOR_AMBER,
    COLOR_BORDER,
    COLOR_CYAN,
    COLOR_ELEVATED,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_SURFACE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
)


def status_badge(text: str, status: str = "info") -> str:
    """Generate an HTML snippet for a compact semantic status pill.

    Args:
        text: Label to display inside badge.
        status: Semantic state ('critical', 'high', 'warning', 'medium',
                'success', 'low', 'routine', 'info', 'neutral', 'balanced').

    Returns:
        HTML string with inline styling.
    """
    s = status.lower().strip()
    if s in ["critical", "high", "error", "tamper", "theft", "suspected_theft", "negative_discrepancy", "data_quality_alert"]:
        bg_col = "rgba(239, 68, 68, 0.15)"
        text_col = COLOR_RED
        border_col = "rgba(239, 68, 68, 0.35)"
    elif s in ["warning", "medium", "excess_measured_discrepancy", "suspected_non_technical_loss", "cooldown", "cooldown suppressed", "suppressed", "abnormal_consumption"]:
        bg_col = "rgba(245, 158, 11, 0.15)"
        text_col = COLOR_AMBER
        border_col = "rgba(245, 158, 11, 0.35)"
    elif s in ["success", "low", "routine", "balanced", "active", "normal", "resolved", "streaming active"]:
        bg_col = "rgba(16, 185, 129, 0.15)"
        text_col = COLOR_GREEN
        border_col = "rgba(16, 185, 129, 0.35)"
    elif s in ["info", "cyan", "concordant", "idle", "ready", "simulated", "communication", "communication_dropout", "meter_malfunction", "data_quality", "data_hygiene"]:
        bg_col = "rgba(6, 182, 212, 0.15)"
        text_col = COLOR_CYAN
        border_col = "rgba(6, 182, 212, 0.35)"
    else:
        bg_col = "rgba(148, 163, 184, 0.12)"
        text_col = COLOR_TEXT_SECONDARY
        border_col = "rgba(148, 163, 184, 0.25)"

    return (
        f'<span style="display: inline-block; font-size: 0.72rem; font-weight: 700; '
        f'padding: 0.15rem 0.5rem; border-radius: 9999px; letter-spacing: 0.04em; '
        f'text-transform: uppercase; background-color: {bg_col}; color: {text_col}; '
        f'border: 1px solid {border_col};">{text}</span>'
    )


def metric_card(
    label: str,
    value: Any,
    delta: Optional[str] = None,
    delta_color: str = "normal",
    subtext: Optional[str] = None,
    border_color: Optional[str] = None,
    help_text: Optional[str] = None,
    container: Any = None,
) -> None:
    """Render an enterprise dark metric card with optional delta, subtext, and top accent rail.

    Args:
        label: Metric title.
        value: Main metric value string or number.
        delta: Secondary comparison or status indicator.
        delta_color: 'normal', 'inverse', or 'off'.
        subtext: Tertiary descriptive text or breakdown.
        border_color: Optional top-border accent color (e.g. #EF4444).
        help_text: Optional tooltip text.
        container: Streamlit column or container to render inside.
    """
    target = container if container is not None else st

    top_border_style = f"border-top: 3px solid {border_color} !important;" if border_color else ""
    help_html = f'<span title="{help_text}" style="cursor: help; color: {COLOR_TEXT_MUTED}; font-size: 0.75rem;">ℹ️</span>' if help_text else ""

    delta_html = ""
    if delta:
        if delta_color == "inverse":
            d_col = COLOR_RED if not str(delta).startswith("-") else COLOR_GREEN
        elif delta_color == "off":
            d_col = COLOR_TEXT_MUTED
        else:
            d_col = COLOR_CYAN
        delta_html = f'<div style="font-size: 0.775rem; font-weight: 500; color: {d_col}; margin-top: 0.2rem;">{delta}</div>'

    subtext_html = ""
    if subtext:
        subtext_html = f'<div style="font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; margin-top: 0.2rem;">{subtext}</div>'

    html = (
        f'<div class="gridguard-metric-card" style="{top_border_style}">'
        f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 0.25rem; margin-bottom: 0.35rem;">'
        f'<span style="color: {COLOR_TEXT_SECONDARY}; font-weight: 600; font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; line-height: 1.2;">{label}</span>'
        f'{help_html}'
        f'</div>'
        f'<div style="font-size: clamp(1.05rem, 1.15vw, 1.3rem); font-weight: 700; color: {COLOR_TEXT_PRIMARY}; line-height: 1.25; word-break: break-word; margin-bottom: 0.25rem;">{value}</div>'
        f'{delta_html}'
        f'{subtext_html}'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def callout_banner(
    title: str,
    message: str,
    status: str = "info",
    action_label: Optional[str] = None,
    action_text: Optional[str] = None,
    container: Any = None,
) -> None:
    """Render an operational callout banner with high-contrast dark theme styling.

    Args:
        title: Header text for the callout.
        message: Explanatory body text.
        status: One of 'warning', 'critical', 'success', 'info', 'neutral'.
        action_label: Label for actionable diagnostic step.
        action_text: Recommended diagnostic action description.
        container: Streamlit column or container to render inside.
    """
    target = container if container is not None else st
    s = status.lower().strip()

    css_class = f"callout-box callout-box-{s}"
    title_color = {
        "warning": COLOR_AMBER,
        "critical": COLOR_RED,
        "success": COLOR_GREEN,
        "info": COLOR_CYAN,
        "neutral": COLOR_TEXT_SECONDARY,
    }.get(s, COLOR_TEXT_SECONDARY)

    action_html = ""
    if action_label and action_text:
        action_html = (
            f'<div class="callout-action"><b>{action_label}:</b> {action_text}</div>'
        )

    html = (
        f'<div class="{css_class}">'
        f'<div class="callout-title" style="color: {title_color};">{title}</div>'
        f'<div class="callout-desc">{message}</div>'
        f'{action_html}'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def section_header(
    title: str,
    subtitle: Optional[str] = None,
    badge: Optional[str] = None,
    container: Any = None,
) -> None:
    """Render a standardized page or major section header.

    Args:
        title: Primary heading string.
        subtitle: Secondary descriptive sentence.
        badge: Optional status or domain tag.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st
    badge_html = f'<span class="page-header-badge">{badge}</span>' if badge else ""
    sub_html = f'<div class="page-header-subtitle">{subtitle}</div>' if subtitle else ""

    html = (
        f'<div class="page-header-container">'
        f'<div class="page-header-title">'
        f'<span>{title}</span>'
        f'{badge_html}'
        f'</div>'
        f'{sub_html}'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def sidebar_brand(
    app_name: str = "GridGuard AI",
    tagline: str = "Smart Grid Anomaly & Revenue Protection Platform",
) -> None:
    """Render the standardized sidebar brand heading."""
    html = (
        f'<div class="sidebar-brand-container">'
        f'<div class="sidebar-brand-title">'
        f'<span>⚡</span>'
        f'<span>Grid<span class="accent">Guard</span> AI</span>'
        f'</div>'
        f'<div class="sidebar-brand-subtitle">{tagline}</div>'
        f'</div>'
    )
    st.sidebar.markdown(html, unsafe_allow_html=True)


def consumer_identification_header(
    consumer_id: str,
    priority: str,
    dataset: str,
    status: str = "UNDER INVESTIGATION",
    case_id: Optional[str] = None,
    observation_window: Optional[str] = None,
    candidate_label: Optional[float] = None,
    container: Any = None,
) -> None:
    """Render a dedicated high-contrast consumer identification header banner.

    Args:
        consumer_id: Unique smart meter identifier.
        priority: Operational inspection priority (CRITICAL, HIGH, MEDIUM, LOW, ROUTINE).
        dataset: Source AMI dataset or simulation environment.
        status: Investigation state descriptor.
        case_id: Unique forensic report case identifier.
        observation_window: Telemetry date window (e.g. 2014-2016).
        candidate_label: Benchmark ground-truth label if present.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st
    p_badge = status_badge(f"{priority} PRIORITY", status=priority.lower())
    s_badge = status_badge(status, status="info")
    d_badge = status_badge(f"SOURCE: {dataset}", status="neutral")

    extra_badges = [p_badge, s_badge, d_badge]
    if case_id:
        extra_badges.append(status_badge(f"CASE: {case_id}", status="neutral"))
    if observation_window:
        extra_badges.append(status_badge(f"WINDOW: {observation_window}", status="neutral"))
    if candidate_label is not None and candidate_label == candidate_label:
        lbl_str = "BENCHMARK POSITIVE (1.0)" if candidate_label == 1.0 else "BENCHMARK NEGATIVE (0.0)"
        lbl_status = "warning" if candidate_label == 1.0 else "success"
        extra_badges.append(status_badge(lbl_str, status=lbl_status))

    badges_html = " ".join(extra_badges)

    html = (
        f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); '
        f'border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.15rem 1.4rem; margin-bottom: 1.25rem;">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.6rem;">'
        f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase;">'
        f'CONSUMER INVESTIGATION DOSSIER</div>'
        f'<div style="display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;">{badges_html}</div>'
        f'</div>'
        f'<div style="display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap;">'
        f'<span style="font-size: 0.85rem; color: {COLOR_TEXT_SECONDARY}; font-weight: 600; text-transform: uppercase;">TARGET METER:</span>'
        f'<code style="font-size: 1.2rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: rgba(15, 23, 42, 0.7); padding: 0.2rem 0.6rem; border-radius: 0.35rem; border: 1px solid {COLOR_BORDER};">'
        f'{consumer_id}</code>'
        f'</div>'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def transformer_identification_header(
    transformer_id: str,
    feeder_id: str,
    status: str,
    observation_window: Optional[str] = None,
    data_provenance: Optional[str] = None,
    is_synthetic: bool = True,
    rated_kva: Optional[float] = None,
    phases: int = 3,
    description: str = "",
    container: Any = None,
) -> None:
    """Render a dedicated high-contrast distribution transformer identification header banner.

    Args:
        transformer_id: Unique transformer identifier (e.g. DT_NORTH_01).
        feeder_id: Parent feeder circuit identifier (e.g. FEEDER_NORTH_01).
        status: Current reconciliation status string.
        observation_window: Date window (e.g. 2015-01-01 to 2015-01-30).
        data_provenance: Provenance description of data sources.
        is_synthetic: Whether topology and readings are synthetic demonstrations.
        rated_kva: Transformer rated capacity in kVA.
        phases: Operating phase configuration (1 or 3).
        description: Circuit location or engineering context note.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st

    # 1. Badges
    badges: list[str] = []
    if is_synthetic:
        badges.append(status_badge("DEMO: SYNTHETIC TOPOLOGY", status="warning"))
    else:
        badges.append(status_badge("FIELD VERIFIED TOPOLOGY", status="success"))

    badges.append(status_badge(status.replace("_", " "), status=status.lower()))
    badges.append(status_badge(f"FEEDER: {feeder_id}", status="info"))

    if observation_window:
        badges.append(status_badge(f"WINDOW: {observation_window}", status="neutral"))
    if data_provenance:
        badges.append(status_badge(f"DATA: {data_provenance}", status="neutral"))

    badges_html = " ".join(badges)

    # 2. Rating & specs tag
    specs_parts: list[str] = []
    if rated_kva is not None:
        specs_parts.append(f"{rated_kva:.0f} kVA")
    specs_parts.append(f"{phases}-Phase")
    specs_str = " • ".join(specs_parts)

    desc_html = ""
    if description:
        desc_html = (
            f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-top: 0.45rem; line-height: 1.4;">'
            f'{description}'
            f'</div>'
        )

    html = (
        f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); '
        f'border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.15rem 1.4rem; margin-bottom: 1.25rem;">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.6rem;">'
        f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase;">'
        f'DISTRIBUTION FEEDER & TRANSFORMER ENERGY ACCOUNTING</div>'
        f'<div style="display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;">{badges_html}</div>'
        f'</div>'
        f'<div style="display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap;">'
        f'<span style="font-size: 0.85rem; color: {COLOR_TEXT_SECONDARY}; font-weight: 600; text-transform: uppercase;">TARGET TRANSFORMER:</span>'
        f'<code style="font-size: 1.2rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: rgba(15, 23, 42, 0.7); padding: 0.2rem 0.6rem; border-radius: 0.35rem; border: 1px solid {COLOR_BORDER};">'
        f'{transformer_id}</code>'
        f'<span style="font-size: 0.85rem; color: {COLOR_CYAN}; font-weight: 600;">[{specs_str}]</span>'
        f'</div>'
        f'{desc_html}'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def streaming_monitoring_header(
    environment_name: str = "Virtual IoT Telemetry Sandbox",
    simulation_status: str = "STREAMING ACTIVE",
    active_scenario: str = "NORMAL",
    target_consumer: str = "SIM_CONS_001",
    current_date: str = "2026-01-01",
    current_step: int = 0,
    feeder_id: str = "FEEDER_NORTH_01",
    container: Any = None,
) -> None:
    """Render a dedicated real-time virtual IoT monitoring header banner.

    Args:
        environment_name: Virtual environment designation.
        simulation_status: Operational state ('STREAMING ACTIVE', 'IDLE / READY', etc.).
        active_scenario: Anomaly scenario currently selected or injecting.
        target_consumer: Specific meter identifier or 'ALL CONSUMERS'.
        current_date: Current simulation date string.
        current_step: Sequential day count.
        feeder_id: Distribution circuit identifier.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st

    # 1. Badges
    badges: list[str] = [
        status_badge("SIMULATED TELEMETRY: SYNTHETIC DATA", status="warning"),
    ]

    # Simulation Status Badge
    sim_status_lower = simulation_status.lower()
    if "active" in sim_status_lower or "running" in sim_status_lower:
        badges.append(status_badge(f"STATUS: {simulation_status}", status="success"))
    else:
        badges.append(status_badge(f"STATUS: {simulation_status}", status="info"))

    # Active Scenario Badge
    scen_lower = active_scenario.lower()
    if "normal" in scen_lower:
        badges.append(status_badge(f"SCENARIO: {active_scenario}", status="neutral"))
    elif any(k in scen_lower for k in ["theft", "bypass", "drop", "malfunction", "zero"]):
        badges.append(status_badge(f"SCENARIO: {active_scenario}", status="warning"))
    else:
        badges.append(status_badge(f"SCENARIO: {active_scenario}", status="info"))

    badges.append(status_badge(f"FEEDER: {feeder_id}", status="info"))

    badges_html = " ".join(badges)

    step_info = f"Day {current_step} • Date: {current_date}" if current_step > 0 else f"Day 0 • Standby ({current_date})"

    html = (
        f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); '
        f'border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.15rem 1.4rem; margin-bottom: 1.25rem;">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.6rem;">'
        f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase;">'
        f'VIRTUAL IOT SMART-METER MONITOR & OPERATIONAL ALERT CENTER</div>'
        f'<div style="display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;">{badges_html}</div>'
        f'</div>'
        f'<div style="display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap;">'
        f'<span style="font-size: 0.85rem; color: {COLOR_TEXT_SECONDARY}; font-weight: 600; text-transform: uppercase;">MONITORED TARGET:</span>'
        f'<code style="font-size: 1.2rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: rgba(15, 23, 42, 0.7); padding: 0.2rem 0.6rem; border-radius: 0.35rem; border: 1px solid {COLOR_BORDER};">'
        f'{target_consumer}</code>'
        f'<span style="font-size: 0.85rem; color: {COLOR_CYAN}; font-weight: 600;">[{step_info}]</span>'
        f'</div>'
        f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-top: 0.45rem; line-height: 1.4;">'
        f'Virtual Environment: <span style="color: {COLOR_TEXT_PRIMARY}; font-weight: 600;">{environment_name}</span> • '
        f'Causal sliding-window ingestion running with operational alert cooldown dispatch. All readings, faults, and feeder meters are synthetically generated.'
        f'</div>'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def model_benchmark_header(
    model_name: str,
    algorithm_type: str,
    dataset_name: str,
    split_name: str,
    total_evaluated: int,
    actual_positives: int,
    actual_negatives: int,
    positive_ratio: float,
    run_timestamp: Optional[str] = None,
    optimal_threshold: Optional[float] = None,
    container: Any = None,
) -> None:
    """Render a dedicated high-contrast ML model benchmark identification header.

    Args:
        model_name: Model version identifier (e.g. 'Isolation Forest (iforest_v1.0)').
        algorithm_type: Algorithmic family (e.g. 'Unsupervised Tree Ensemble').
        dataset_name: Underlying dataset name (e.g. 'Dataset A (data.csv)').
        split_name: Partition designation ('15% Stratified Test Holdout' or 'Zero-Shot Cross-Utility Transfer').
        total_evaluated: Number of consumers in the evaluation partition.
        actual_positives: Count of candidate label positive consumers.
        actual_negatives: Count of candidate label negative consumers.
        positive_ratio: Ratio of positive class in partition.
        run_timestamp: Evaluation execution timestamp.
        optimal_threshold: Deployed threshold optimized on validation split.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st

    # 1. Badges
    badges: list[str] = [
        status_badge("RESEARCH PROXY LABELS", status="warning"),
        status_badge(f"SPLIT: {split_name}", status="success"),
        status_badge(f"DATASET: {dataset_name}", status="info"),
    ]

    if optimal_threshold is not None:
        badges.append(status_badge(f"DEPLOYED THRESHOLD: {optimal_threshold:.2f}", status="neutral"))

    if run_timestamp:
        badges.append(status_badge(f"RUN: {run_timestamp[:10]}", status="neutral"))

    badges_html = " ".join(badges)

    cohort_str = (
        f"Evaluated: {total_evaluated:,} Consumers • "
        f"Positives: {actual_positives:,} ({positive_ratio*100:.2f}%) • "
        f"Negatives: {actual_negatives:,}"
    )

    html = (
        f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); '
        f'border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.15rem 1.4rem; margin-bottom: 1.25rem;">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.6rem;">'
        f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase;">'
        f'MACHINE LEARNING MODEL BENCHMARK & EVALUATION WORKSPACE</div>'
        f'<div style="display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;">{badges_html}</div>'
        f'</div>'
        f'<div style="display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap;">'
        f'<span style="font-size: 0.85rem; color: {COLOR_TEXT_SECONDARY}; font-weight: 600; text-transform: uppercase;">EVALUATED MODEL:</span>'
        f'<code style="font-size: 1.2rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: rgba(15, 23, 42, 0.7); padding: 0.2rem 0.6rem; border-radius: 0.35rem; border: 1px solid {COLOR_BORDER};">'
        f'{model_name}</code>'
        f'<span style="font-size: 0.85rem; color: {COLOR_CYAN}; font-weight: 600;">[{algorithm_type}]</span>'
        f'</div>'
        f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-top: 0.45rem; line-height: 1.4;">'
        f'<span style="color: {COLOR_TEXT_PRIMARY}; font-weight: 600;">{cohort_str}</span><br>'
        f'Evaluated with zero consumer leakage across partitioned profiles. Target labels (FLAG/CHK_STATE) reflect utility candidate proxies rather than field-confirmed theft verification.'
        f'</div>'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)


def dispatch_audit_header(
    dataset_name: str,
    split_name: str,
    total_evaluated: int,
    raw_flagged_count: int,
    dispatched_shortlist_count: int,
    workload_reduction_pct: float,
    deployed_threshold: float = 0.20,
    container: Any = None,
) -> None:
    """Render a dedicated enterprise False-Positive & Dispatch Audit header.

    Args:
        dataset_name: Evaluated dataset identifier (e.g. 'Dataset A (data.csv)').
        split_name: Partition designation (e.g. '15% Stratified Test Holdout').
        total_evaluated: Number of consumers in the evaluation partition (6,356).
        raw_flagged_count: Number of consumers flagged by raw ML anomaly score >= threshold (2,496).
        dispatched_shortlist_count: Number of consumers escalated to CRITICAL/HIGH dispatch (273).
        workload_reduction_pct: Percentage reduction in dispatch volume (89.06%).
        deployed_threshold: Decision boundary used for anomaly classification.
        container: Streamlit container to render inside.
    """
    target = container if container is not None else st

    badges: list[str] = [
        status_badge("BENCHMARK PROXY LABELS", status="warning"),
        status_badge(f"SPLIT: {split_name}", status="success"),
        status_badge(f"DATASET: {dataset_name}", status="info"),
        status_badge(f"RAW THRESHOLD: τ = {deployed_threshold:.2f}", status="neutral"),
        status_badge(f"WORKLOAD REDUCTION: -{workload_reduction_pct:.1f}% (vs {raw_flagged_count:,} Raw Flags)", status="success"),
    ]
    badges_html = " ".join(badges)

    cohort_str = (
        f"Evaluated Test Cohort: {total_evaluated:,} Consumers • "
        f"Raw Model Flags (Baseline Denominator): {raw_flagged_count:,} ({raw_flagged_count/total_evaluated*100:.1f}%) • "
        f"Field Dispatch Shortlist (CRITICAL + HIGH): {dispatched_shortlist_count:,} ({dispatched_shortlist_count/total_evaluated*100:.1f}%)"
    )

    html = (
        f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); '
        f'border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.15rem 1.4rem; margin-bottom: 1.25rem;">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.6rem;">'
        f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase;">'
        f'FALSE-POSITIVE AUDIT & OPERATIONAL DISPATCH WORKSPACE</div>'
        f'<div style="display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center;">{badges_html}</div>'
        f'</div>'
        f'<div style="display: flex; align-items: baseline; gap: 0.75rem; flex-wrap: wrap;">'
        f'<span style="font-size: 0.85rem; color: {COLOR_TEXT_SECONDARY}; font-weight: 600; text-transform: uppercase;">AUDIT OBJECTIVE:</span>'
        f'<code style="font-size: 1.15rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: rgba(15, 23, 42, 0.7); padding: 0.2rem 0.6rem; border-radius: 0.35rem; border: 1px solid {COLOR_BORDER};">'
        f'Field Workload Optimization & Root-Cause Mitigation</code>'
        f'<span style="font-size: 0.85rem; color: {COLOR_GREEN}; font-weight: 600;">[-{workload_reduction_pct:.1f}% Candidate Dispatch Reduction ({raw_flagged_count - dispatched_shortlist_count:,} Excluded Raw Flags)]</span>'
        f'</div>'
        f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-top: 0.45rem; line-height: 1.4;">'
        f'<span style="color: {COLOR_TEXT_PRIMARY}; font-weight: 600;">{cohort_str}</span><br>'
        f'Quantifying proxy-label discordance and reducing candidate field-dispatch volume by filtering benign premise vacancy and communications outages through multi-criteria operational triage.'
        f'</div>'
        f'</div>'
    )
    target.markdown(html, unsafe_allow_html=True)

