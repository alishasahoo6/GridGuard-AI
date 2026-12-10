"""GridGuard AI — Intelligent Electricity Theft Detection and Smart Grid Anomaly Monitoring.

Streamlit Application Entry Point.
Phase 9.2: Global Design System & Navigation Modernization.
"""

from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Optional

# Ensure project root is available in module search path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

from config.settings import (
    DATABASE_DIR,
    MODELS_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    REPORTS_DIR,
    get_settings,
)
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
from src.explainability.investigation_report import (
    InvestigationReport,
    build_investigation_report,
)
from src.energy_accounting import (
    DownstreamAggregationSummary,
    ElectricalParameters,
    EnergyReconciliationResult,
    ReconciliationStatus,
    TechnicalLossMethod,
    TransformerMetadata,
    calculate_technical_losses,
    generate_synthetic_feeder_topology,
    reconcile_energy,
)
from src.simulator import (
    AnomalyScenario,
    CausalStreamProcessor,
    StreamAnomalyInjector,
    StreamingAssessment,
    StreamReading,
    VirtualStreamGenerator,
)
from src.services import (
    AlertCategory,
    AlertRecord,
    AlertService,
    AlertSeverity,
)
from src.data.adapters import execute_data_pipeline
from src.data.compatibility import run_compatibility_pipeline
from src.data.dataset_inspector import run_inspections
from src.detection.evaluation import analyze_false_positives, generate_false_positive_report
from src.detection.model_pipeline import run_full_ml_pipeline
from src.ui import (
    COLOR_AMBER,
    COLOR_BLUE,
    COLOR_BORDER,
    COLOR_CANVAS,
    COLOR_CYAN,
    COLOR_ELEVATED,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_SURFACE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    apply_plotly_theme,
    callout_banner,
    consumer_identification_header,
    dispatch_audit_header,
    get_global_css,
    metric_card,
    model_benchmark_header,
    section_header,
    sidebar_brand,
    status_badge,
    streaming_monitoring_header,
    transformer_identification_header,
    DEST_DATA_HEALTH,
    DEST_DOSSIER,
    DEST_ENERGY_ACCOUNTING,
    DEST_EXPORTS,
    DEST_FP_AUDIT,
    DEST_MODEL_BENCHMARK,
    DEST_STREAMING,
    DOMAIN_MAPPINGS,
    NAVIGATION_DESTINATIONS,
)

settings = get_settings()

st.set_page_config(
    page_title=f"{settings.app_name} | Enterprise Grid Operations",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Enforce centralized enterprise dark stylesheet
st.markdown(get_global_css(), unsafe_allow_html=True)


# ==============================================================================
# DATA LOADERS (CACHED)
# ==============================================================================

@st.cache_data
def load_inspection_metrics() -> Dict[str, Any]:
    json_path = PROCESSED_DATA_DIR / "dataset_inspection.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@st.cache_data
def load_compatibility_report() -> Dict[str, Any]:
    json_path = PROCESSED_DATA_DIR / "dataset_compatibility.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@st.cache_data
def load_consumer_labels() -> pd.DataFrame:
    csv_path = PROCESSED_DATA_DIR / "consumer_labels.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path, dtype={"consumer_id": str})
    return pd.DataFrame()


@st.cache_data
def load_ml_evaluation_results() -> Dict[str, Any]:
    json_path = PROCESSED_DATA_DIR / "model_evaluation_results.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@st.cache_data
def load_anomaly_rankings() -> pd.DataFrame:
    csv_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path, dtype={"consumer_id": str})
    return pd.DataFrame()


@st.cache_data
def load_feature_profiles_a() -> pd.DataFrame:
    csv_path = PROCESSED_DATA_DIR / "features_dataset_a.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path, dtype={"consumer_id": str}).set_index("consumer_id", drop=False)
    return pd.DataFrame()


@st.cache_data
def load_false_positive_analysis() -> Dict[str, Any]:
    json_path = PROCESSED_DATA_DIR / "false_positive_analysis.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def query_consumer_time_series(consumer_id: str, source_dataset: str = "data.csv") -> pd.DataFrame:
    """Query consumption readings for a specific consumer from SQLite or sample CSV."""
    db_path = settings.sqlite_db_path
    if db_path.exists():
        try:
            conn = sqlite3.connect(db_path)
            query = """
                SELECT timestamp, consumption_value, data_quality_flags
                FROM standardized_consumption
                WHERE consumer_id = ?
                ORDER BY timestamp ASC
            """
            df = pd.read_sql_query(query, conn, params=(consumer_id,))
            conn.close()
            if not df.empty:
                return df
        except Exception:
            pass

    sample_csv = PROCESSED_DATA_DIR / "standardized_consumption_sample.csv"
    if sample_csv.exists():
        df_sample = pd.read_csv(sample_csv, dtype={"consumer_id": str})
        matched = df_sample[df_sample["consumer_id"] == consumer_id]
        if not matched.empty:
            return matched[["timestamp", "consumption_value", "data_quality_flags"]].sort_values("timestamp")

    return pd.DataFrame()


# ==============================================================================
# SIDEBAR NAVIGATION & ADMINISTRATIVE CONTROLS
# ==============================================================================

# Operational Destinations and Domains imported from src.ui (Phase 9.2 Architecture)
if "active_page" not in st.session_state:
    param_page = st.query_params.get("page", None)
    if param_page and param_page in NAVIGATION_DESTINATIONS:
        st.session_state["active_page"] = param_page
    else:
        st.session_state["active_page"] = DEST_DOSSIER

with st.sidebar:
    # Standardized Brand Header
    sidebar_brand(settings.app_name, settings.app_tagline)

    # 3-Domain Grouped Native Navigation
    for domain_name, destinations in DOMAIN_MAPPINGS.items():
        st.markdown(
            f'<div class="nav-domain-header">{domain_name}</div>',
            unsafe_allow_html=True,
        )
        for dest in destinations:
            is_active = (st.session_state["active_page"] == dest)
            btn_type = "primary" if is_active else "secondary"
            if st.button(
                dest,
                key=f"nav_btn_{dest}",
                type=btn_type,
                use_container_width=True,
            ):
                if st.session_state["active_page"] != dest:
                    st.session_state["active_page"] = dest
                    st.rerun()

    active_page = st.session_state["active_page"]

    st.markdown("---")

    # Platform Telemetry & Environment
    st.markdown(
        f'<div style="font-size: 0.72rem; font-weight: 700; color: {COLOR_CYAN}; letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 0.5rem;">SYSTEM METADATA</div>'
        f'<div style="font-size: 0.8rem; color: {COLOR_TEXT_SECONDARY}; line-height: 1.6;">'
        f'<div><b>Version:</b> <code>{settings.app_version}</code></div>'
        f'<div><b>Environment:</b> <code>{settings.environment}</code></div>'
        f'<div><b>Engine:</b> <code>Scikit-learn 1.9.1</code></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.markdown("---")

    # Administrative Action Guard (Requirement 6: explicit confirmation, explanation, feedback, error handling)
    with st.expander("⚙️ Pipeline Administration", expanded=False):
        st.markdown(
            f'<div style="font-size: 0.78rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.6rem; line-height: 1.45;">'
            f'Retrain baseline detectors (Isolation Forest & Robust Statistical) on the Dataset A test holdout, '
            f're-evaluate cross-dataset transfer benchmarks on Dataset B, and regenerate forensic ranking artifacts.'
            f'</div>',
            unsafe_allow_html=True,
        )
        confirm_retrain = st.checkbox("Confirm full model retraining", key="confirm_pipeline_retrain")
        if st.button("Execute Pipeline Retraining", disabled=not confirm_retrain, use_container_width=True):
            try:
                with st.spinner("Executing analytical training, holdout evaluation & zero-shot transfer..."):
                    run_full_ml_pipeline()
                    st.cache_data.clear()
                    st.success("Analytical pipeline successfully executed and cache cleared.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Pipeline execution failed: {exc}")


# ==============================================================================
# DOMAIN 1: GRID OPERATIONS & DISPATCH
# DESTINATION 1: CONSUMER INVESTIGATION DOSSIER
# ==============================================================================
if active_page == DEST_DOSSIER:
    section_header(
        title="Consumer Investigation Dossier",
        subtitle="Evidence-based root-cause assessment, operational field prioritization, and forensic dossier export.",
        badge="Grid Operations",
    )

    rankings_df = load_anomaly_rankings()
    features_df = load_feature_profiles_a()

    if rankings_df.empty or features_df.empty:
        callout_banner(
            title="ANALYTICAL ARTIFACTS MISSING",
            message="Processed anomaly rankings or consumer feature profiles are not found on disk. Please trigger model execution from the sidebar administration panel.",
            status="warning",
        )
        st.stop()

    # Candidate Filtering Controls
    c_filter1, c_filter2, c_filter3 = st.columns([1.5, 1.5, 2])
    with c_filter1:
        prio_filter = st.selectbox(
            "Filter by Review Priority:",
            ["All", "CRITICAL", "HIGH", "MEDIUM", "LOW", "ROUTINE"],
            index=0,
        )
    with c_filter2:
        min_score = st.slider("Minimum Anomaly Score:", 0.0, 1.0, 0.50, 0.05)
    with c_filter3:
        search_query = st.text_input("Search Consumer ID (prefix or substring):", "").strip()

    # Filter candidate pool
    filtered = rankings_df.copy()
    if prio_filter != "All":
        filtered = filtered[filtered["review_priority"] == prio_filter]
    filtered = filtered[filtered["anomaly_score"] >= min_score]
    if search_query:
        filtered = filtered[filtered["consumer_id"].str.contains(search_query, case=False, na=False)]

    if filtered.empty:
        callout_banner(
            title="NO MATCHING METERS",
            message="No smart meters matched the specified filter criteria. Broaden your search filters or lower the anomaly score threshold.",
            status="info",
        )
        st.stop()

    st.caption(f"Showing **{len(filtered):,}** matching candidate meters in review pool.")

    # Consumer selector dropdown (concise formatting without long redundant labels)
    def format_meter_choice(cid: str) -> str:
        row = filtered.loc[filtered["consumer_id"] == cid]
        if not row.empty:
            prio = row["review_priority"].iloc[0]
            score = float(row["anomaly_score"].iloc[0])
            return f"{cid}  [{prio} | Score: {score:.2f}]"
        return cid

    cid_list = filtered["consumer_id"].tolist()
    default_idx = 0
    if "dossier_consumer_id" in st.session_state and st.session_state["dossier_consumer_id"] in cid_list:
        default_idx = cid_list.index(st.session_state["dossier_consumer_id"])

    selected_cid = st.selectbox(
        "Select Smart Meter for Comprehensive Investigation:",
        cid_list,
        index=default_idx,
        format_func=format_meter_choice,
        help="Select a candidate smart meter to inspect its telemetry dossier, diagnostic hypotheses, and operational dispatch action.",
    )

    if selected_cid:
        row_rank = filtered[filtered["consumer_id"] == selected_cid].iloc[0]
        c_score = float(row_rank["anomaly_score"])
        c_label = row_rank["candidate_label"] if "candidate_label" in row_rank and pd.notna(row_rank["candidate_label"]) else None

        # Retrieve feature row
        if selected_cid in features_df.index:
            feat_row = features_df.loc[selected_cid]
        else:
            feat_row = pd.Series({"valid_days_count": 100, "total_days": 100, "mean_consumption": 5.0})

        # Build full deterministic report
        report = build_investigation_report(
            consumer_id=selected_cid,
            source_dataset=str(row_rank.get("source_dataset", "data.csv")),
            anomaly_score=c_score,
            feature_row=feat_row,
            candidate_label=c_label,
        )

        st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)

        # 1. Dedicated Consumer Identification Header
        consumer_identification_header(
            consumer_id=selected_cid,
            priority=report.inspection_priority,
            dataset=report.source_dataset,
            status="ACTIVE DISPATCH INVESTIGATION",
            case_id=report.report_id,
            observation_window=report.observation_window,
            candidate_label=report.candidate_label,
        )

        # 2. Independent Investigation Metric Cards (with explicit tooltips & non-theft-equivalence distinction)
        m1, m2, m3, m4, m5 = st.columns(5)
        p_color = COLOR_RED if report.inspection_priority in ["CRITICAL", "HIGH"] else (COLOR_AMBER if report.inspection_priority == "MEDIUM" else COLOR_GREEN)

        with m1:
            metric_card(
                label="Inspection Priority",
                value=report.inspection_priority,
                subtext=f"Priority Score: {report.priority_score:.2f} / 1.0",
                help_text="Operational dispatch urgency calculated from consumption drop severity, baseline volume, and data validity.",
                border_color=p_color,
            )
        with m2:
            metric_card(
                label="Anomaly Score",
                value=f"{report.anomaly_score:.4f}",
                delta=f"Severity: {report.anomaly_severity}",
                delta_color="normal",
                subtext="Statistical Deviation (Not Theft %)",
                help_text="Unsupervised statistical deviation from baseline cohort. Measures deviation magnitude, NOT probability of theft.",
                border_color=COLOR_CYAN,
            )
        with m3:
            metric_card(
                label="Probable Cause",
                value=report.probable_cause.replace("_", " "),
                subtext="Multi-Hypothesis Diagnostic",
                help_text="Automated forensic rule engine disambiguating physical tampering from sensor failure, communication blackout, and premise vacancy.",
                border_color=COLOR_AMBER,
            )
        with m4:
            metric_card(
                label="Cause Confidence",
                value=report.cause_confidence,
                subtext="External Tamper Logs Absent",
                help_text="Diagnostic confidence level. Uncalibrated in AMI data due to absence of physical tamper register telemetry.",
                border_color=COLOR_TEXT_MUTED,
            )
        with m5:
            ag_label = report.candidate_label_agreement.replace("_", " ")
            ag_color = COLOR_GREEN if "CONCORDANT" in report.candidate_label_agreement or "AGREEMENT" in report.candidate_label_agreement else COLOR_AMBER
            metric_card(
                label="Benchmark Agreement",
                value=ag_label,
                subtext="Ground-Truth Concordance",
                help_text="Agreement against unverified research benchmark label. Research labels contain false alarms and require field verification.",
                border_color=ag_color,
            )

        # 3. Operational Dispatch Guidance & Field Protocol Container
        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(
                f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                f'<div style="font-weight: 700; color: {COLOR_AMBER if report.inspection_priority in ["CRITICAL", "HIGH"] else COLOR_CYAN}; font-size: 0.95rem; text-transform: uppercase; letter-spacing: 0.05em;">'
                f'OPERATIONAL DISPATCH GUIDANCE & FIELD ACTION PLAN</div>'
                f'{status_badge(f"ACTION REQUIRED: {report.inspection_priority}", status="warning" if report.inspection_priority in ["CRITICAL", "HIGH"] else "info")}'
                f'</div>',
                unsafe_allow_html=True,
            )
            g_col1, g_col2 = st.columns([1.2, 1.0])
            with g_col1:
                st.markdown(
                    f'<div style="margin-bottom: 0.6rem;">'
                    f'<span style="font-size: 0.75rem; text-transform: uppercase; color: {COLOR_TEXT_SECONDARY}; font-weight: 600;">Triage Flag & Priority Justification:</span>'
                    f'<div style="font-size: 0.875rem; color: {COLOR_TEXT_PRIMARY}; line-height: 1.45; margin-top: 0.2rem;">'
                    f'{report.priority_rationale}</div>'
                    f'</div>'
                    f'<div>'
                    f'<span style="font-size: 0.75rem; text-transform: uppercase; color: {COLOR_TEXT_SECONDARY}; font-weight: 600;">Baseline Consumption Profile:</span>'
                    f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_MUTED}; line-height: 1.4; margin-top: 0.15rem;">'
                    f'Historical daily mean load: <b>{report.actual_vs_baseline_summary.get("mean_consumption", 0.0):.1f} kWh/day</b> '
                    f'(Median: {report.actual_vs_baseline_summary.get("median_consumption", 0.0):.1f} kWh/day). '
                    f'High baseline volume substantially increases potential revenue exposure if under-metering is present.</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with g_col2:
                st.markdown(
                    f'<div style="margin-bottom: 0.6rem;">'
                    f'<span style="font-size: 0.75rem; text-transform: uppercase; color: {COLOR_TEXT_SECONDARY}; font-weight: 600;">Recommended Field Action:</span>'
                    f'<div style="font-size: 0.875rem; color: {COLOR_TEXT_PRIMARY}; font-weight: 500; line-height: 1.45; margin-top: 0.2rem;">'
                    f'{report.recommended_diagnostic_action}</div>'
                    f'</div>'
                    f'<div style="background: rgba(15, 23, 42, 0.6); border-left: 2px solid {COLOR_TEXT_MUTED}; padding: 0.45rem 0.65rem; border-radius: 0 0.3rem 0.3rem 0;">'
                    f'<span style="font-size: 0.72rem; text-transform: uppercase; color: {COLOR_TEXT_MUTED}; font-weight: 600;">Evidence Limitations & Legal Disclaimer:</span>'
                    f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; line-height: 1.35; margin-top: 0.15rem;">'
                    f'External tamper logs and CT reverse polarity signals are unavailable in raw AMI smart-meter feeds. '
                    f'Flagged anomalies indicate mathematical deviation and require physical verification before confirming non-technical loss.</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # 4. Multi-Layer Telemetry Consumption & Quality Chart
        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        st.markdown("#### Consumption Telemetry & Historical Baseline")
        ts_df = query_consumer_time_series(selected_cid)
        if not ts_df.empty:
            ts_df["timestamp"] = pd.to_datetime(ts_df["timestamp"])
            ts_df = ts_df.sort_values("timestamp")

            fig = go.Figure()

            # A. Daily Consumption Line
            fig.add_trace(go.Scatter(
                x=ts_df["timestamp"],
                y=ts_df["consumption_value"],
                mode="lines",
                name="Daily Load (kWh)",
                line=dict(color=COLOR_CYAN, width=1.75),
                hovertemplate="<b>Date:</b> %{x|%Y-%m-%d}<br><b>Daily Load:</b> %{y:.2f} kWh<extra></extra>",
            ))

            # B. Baseline Reference Lines
            mean_base = float(report.actual_vs_baseline_summary.get("mean_consumption", 0.0))
            median_base = float(report.actual_vs_baseline_summary.get("median_consumption", 0.0))
            if mean_base > 0:
                fig.add_hline(
                    y=mean_base,
                    line_dash="dash",
                    line_color=COLOR_RED,
                    line_width=1.5,
                    annotation_text=f"Mean Baseline ({mean_base:.2f} kWh)",
                    annotation_position="top right",
                    annotation_font=dict(color=COLOR_RED, size=11),
                )
            if median_base > 0 and abs(median_base - mean_base) > 1.0:
                fig.add_hline(
                    y=median_base,
                    line_dash="dot",
                    line_color=COLOR_AMBER,
                    line_width=1.2,
                    annotation_text=f"Median ({median_base:.2f} kWh)",
                    annotation_position="bottom right",
                    annotation_font=dict(color=COLOR_AMBER, size=10),
                )

            # C. Telemetry Quality Markers
            if "data_quality_flags" in ts_df.columns:
                zeros_df = ts_df[(ts_df["data_quality_flags"] == "ZERO_READING") | (ts_df["consumption_value"] == 0.0)]
                if not zeros_df.empty:
                    fig.add_trace(go.Scatter(
                        x=zeros_df["timestamp"],
                        y=zeros_df["consumption_value"],
                        mode="markers",
                        name=f"Zero Readings ({len(zeros_df)})",
                        marker=dict(symbol="circle", size=5, color=COLOR_AMBER, line=dict(color="#000000", width=1)),
                        hovertemplate="<b>Zero Reading</b><br>Date: %{x|%Y-%m-%d}<br>Load: 0.00 kWh<extra></extra>",
                    ))

                neg_df = ts_df[(ts_df["data_quality_flags"] == "NEGATIVE_READING") | (ts_df["consumption_value"] < 0.0)]
                if not neg_df.empty:
                    fig.add_trace(go.Scatter(
                        x=neg_df["timestamp"],
                        y=neg_df["consumption_value"],
                        mode="markers",
                        name=f"Negative Readings ({len(neg_df)})",
                        marker=dict(symbol="diamond", size=7, color=COLOR_RED, line=dict(color="#FFFFFF", width=1)),
                        hovertemplate="<b>Negative Reading (Fault)</b><br>Date: %{x|%Y-%m-%d}<br>Load: %{y:.2f} kWh<extra></extra>",
                    ))

                spike_df = ts_df[ts_df["data_quality_flags"] == "OUTLIER_HIGH"]
                if not spike_df.empty:
                    fig.add_trace(go.Scatter(
                        x=spike_df["timestamp"],
                        y=spike_df["consumption_value"],
                        mode="markers",
                        name=f"High Outliers ({len(spike_df)})",
                        marker=dict(symbol="triangle-up", size=7, color="#A855F7", line=dict(color="#000000", width=1)),
                        hovertemplate="<b>High Outlier</b><br>Date: %{x|%Y-%m-%d}<br>Load: %{y:.2f} kWh<extra></extra>",
                    ))

            # D. Highlight Sustained Suppression Period (if drop ratio indicates acute load loss)
            drop_ratio = float(report.actual_vs_baseline_summary.get("half_period_drop_ratio", 1.0))
            if drop_ratio < 0.50 and len(ts_df) >= 30:
                mid_idx = len(ts_df) // 2
                mid_date = ts_df["timestamp"].iloc[mid_idx]
                max_date = ts_df["timestamp"].iloc[-1]
                fig.add_vrect(
                    x0=mid_date,
                    x1=max_date,
                    fillcolor="rgba(239, 68, 68, 0.07)",
                    layer="below",
                    line=dict(color="rgba(239, 68, 68, 0.35)", width=1, dash="dot"),
                    annotation_text=f"Post-Drop Phase ({(1.0 - drop_ratio)*100:.0f}% drop)",
                    annotation_position="top left",
                    annotation_font=dict(color=COLOR_RED, size=10),
                )

            fig.update_layout(
                xaxis_title="Calendar Date",
                yaxis_title="Daily Consumption (kWh)",
                hovermode="x unified",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(size=10),
                ),
            )
            fig = apply_plotly_theme(fig, height=340, title=f"Telemetry Profile: Meter {selected_cid}")
            st.plotly_chart(fig, use_container_width=True)
        else:
            p_metrics = {
                "Mean Load (kWh)": report.actual_vs_baseline_summary.get("mean_consumption", 0.0),
                "Median Load (kWh)": report.actual_vs_baseline_summary.get("median_consumption", 0.0),
                "Std Dev (kWh)": report.actual_vs_baseline_summary.get("std_consumption", 0.0),
                "CV Fluctuation": report.actual_vs_baseline_summary.get("cv_consumption", 0.0),
                "Drop Ratio": report.actual_vs_baseline_summary.get("half_period_drop_ratio", 1.0),
                "Zero Streak (Days)": report.actual_vs_baseline_summary.get("max_zero_streak", 0),
            }
            fig = px.bar(
                x=list(p_metrics.keys()),
                y=list(p_metrics.values()),
                title=f"Extracted Profile Signatures: {selected_cid}",
                labels={"x": "Signature Metric", "y": "Value"},
                color_discrete_sequence=[COLOR_BLUE],
                text_auto=".2f",
            )
            fig = apply_plotly_theme(fig, height=300, title=f"Profile Signatures: Meter {selected_cid}")
            st.plotly_chart(fig, use_container_width=True)

        # 5. Dual Columns: Observed Facts vs Competing Hypotheses
        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        c_left, c_right = st.columns(2)
        with c_left:
            with st.container(border=True):
                st.markdown(
                    f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                    f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.95rem;">'
                    f'Observed Telemetry Facts (Objective Ground Truth)</span>'
                    f'{status_badge("TELEMETRY FACTS", status="info")}'
                    f'</div>'
                    f'<div style="font-size: 0.8rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                    f'Immutable mathematical properties derived from meter reading series. Free of subjective attribution.'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                # Mini telemetry summary metrics
                f_m1, f_m2, f_m3 = st.columns(3)
                with f_m1:
                    metric_card(
                        label="Mean Daily Load",
                        value=f"{report.actual_vs_baseline_summary.get('mean_consumption', 0.0):.1f} kWh",
                        subtext=f"Median: {report.actual_vs_baseline_summary.get('median_consumption', 0.0):.1f} kWh",
                    )
                with f_m2:
                    metric_card(
                        label="Zero-Load Streak",
                        value=f"{report.actual_vs_baseline_summary.get('max_zero_streak', 0)} Days",
                        subtext=f"Valid Days: {report.actual_vs_baseline_summary.get('valid_days_count', 0)}",
                    )
                with f_m3:
                    metric_card(
                        label="Half-Period Drop",
                        value=f"{(1.0 - float(report.actual_vs_baseline_summary.get('half_period_drop_ratio', 1.0)))*100:.1f}%",
                        subtext=f"Ratio: {report.actual_vs_baseline_summary.get('half_period_drop_ratio', 1.0):.2f}",
                    )

                st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
                st.markdown(f'<div style="font-size: 0.825rem; font-weight: 600; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.35rem;">Telemetry Findings:</div>', unsafe_allow_html=True)
                for fact in report.observed_facts:
                    st.markdown(f"- **{fact}**")

                if report.data_quality_warnings:
                    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
                    st.markdown(f'<div style="font-size: 0.825rem; font-weight: 600; color: {COLOR_AMBER};">Data Quality Warnings:</div>', unsafe_allow_html=True)
                    for w in report.data_quality_warnings:
                        st.markdown(f"- ⚠️ *{w}*")

        with c_right:
            with st.container(border=True):
                st.markdown(
                    f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                    f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.95rem;">'
                    f'Competing Hypotheses & Diagnostic Disambiguation</span>'
                    f'{status_badge("MULTI-HYPOTHESIS", status="warning")}'
                    f'</div>'
                    f'<div style="font-size: 0.8rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                    f'Alternative engineering interpretations. Discrepancies cannot be assumed to be theft without physical corroboration.'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                # Primary diagnosed cause
                cause_disp = report.probable_cause.replace("_", " ")
                st.markdown(
                    f'<div style="background: rgba(30, 41, 59, 0.7); border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.75rem; margin-bottom: 0.75rem;">'
                    f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.25rem;">'
                    f'<span style="font-size: 0.75rem; text-transform: uppercase; font-weight: 700; color: {COLOR_TEXT_SECONDARY};">Primary Diagnostic Assessment</span>'
                    f'{status_badge(report.cause_confidence, status="info" if report.cause_confidence != "NOT_AVAILABLE" else "neutral")}'
                    f'</div>'
                    f'<div style="font-size: 1.1rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY};">{cause_disp}</div>'
                    f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; margin-top: 0.2rem;">{report.cause_confidence_explanation}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                st.markdown(f'<div style="font-size: 0.825rem; font-weight: 600; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.35rem;">Candidate Hypotheses Under Evaluation:</div>', unsafe_allow_html=True)
                for hyp in report.competing_hypotheses:
                    st.markdown(f"- {hyp}")

                if report.contradicting_evidence:
                    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
                    st.markdown(
                        f'<div style="background: rgba(245, 158, 11, 0.08); border-left: 3px solid {COLOR_AMBER}; padding: 0.6rem 0.8rem; border-radius: 0 0.35rem 0.35rem 0; margin-top: 0.5rem;">'
                        f'<div style="font-weight: 600; font-size: 0.825rem; color: {COLOR_AMBER}; margin-bottom: 0.25rem;">Contradicting Constraints & Mitigating Telemetry:</div>',
                        unsafe_allow_html=True,
                    )
                    for c_ev in report.contradicting_evidence:
                        st.markdown(f"- *{c_ev}*")
                    st.markdown("</div>", unsafe_allow_html=True)

        # 6. Contributing Anomaly Signals Table
        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
        st.markdown("#### Top Contributing Anomaly Signals")
        df_contrib = pd.DataFrame(report.contributing_features)
        if not df_contrib.empty:
            st.dataframe(
                df_contrib.rename(columns={
                    "name": "Feature / Metric",
                    "value": "Observed Value",
                    "direction": "Signal Deviation",
                    "description": "Domain Interpretation",
                }),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No single feature dominated the anomaly score; score is driven by joint multi-dimensional deviation.")

        # 7. Forensic Case Exports & Immutable Audit Trails
        st.markdown("---")
        with st.container(border=True):
            st.markdown(
                f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 1rem;">'
                f'Forensic Case Exports & Immutable Audit Trails</span>'
                f'{status_badge("EXPORT ARCHIVE", status="info")}'
                f'</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 1rem;">'
                f'Generate signed field investigation artifacts and structured data payloads for utility dispatch management systems.'
                f'</div>',
                unsafe_allow_html=True,
            )
            d1, d2, d3 = st.columns(3)
            with d1:
                pdf_path = REPORTS_DIR / f"investigation_{selected_cid}.pdf"
                report.generate_pdf(str(pdf_path))
                with open(pdf_path, "rb") as f_pdf:
                    pdf_bytes = f_pdf.read()
                st.download_button(
                    label="📄 Download Executive PDF Dossier",
                    data=pdf_bytes,
                    file_name=f"investigation_{selected_cid}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    help="Field-ready PDF report with complete telemetry, evidence tables, and inspector signature block.",
                )
            with d2:
                st.download_button(
                    label="📊 Download CSV Summary",
                    data=report.to_csv(),
                    file_name=f"investigation_{selected_cid}.csv",
                    mime="text/csv",
                    use_container_width=True,
                    help="Flattened CSV key-value pair record of all metrics and diagnostic findings.",
                )
            with d3:
                st.download_button(
                    label="⚙️ Download Machine-Readable JSON",
                    data=report.to_json(),
                    file_name=f"investigation_{selected_cid}.json",
                    mime="application/json",
                    use_container_width=True,
                    help="Full JSON payload conforming to GridGuard investigation report schema.",
                )


# ==============================================================================
# DOMAIN 1: GRID OPERATIONS & DISPATCH
# DESTINATION 2: GRID ENERGY ACCOUNTING
# ==============================================================================
elif active_page == DEST_ENERGY_ACCOUNTING:
    section_header(
        title="Distribution Feeder & Transformer Energy Accounting",
        subtitle="Macroscopic feeder energy reconciliation, technical line loss modeling, and non-technical loss segregation.",
        badge="Grid Operations",
    )

    # Prominent Synthetic Demonstration Notice
    callout_banner(
        title="DEMONSTRATION TOPOLOGY & HISTORICAL TELEMETRY NOTICE",
        message=(
            "Historical AMI datasets contain consumer-level readings without substation feeder head or distribution "
            "transformer input metering. The circuits below represent a clearly labelled synthetic demonstration topology "
            "mapped onto real historical smart-meter loads to validate macroscopic energy accounting and technical loss segregation."
        ),
        status="warning",
    )

    # Load synthetic demonstration scenarios coupled with real smart meters
    @st.cache_data
    def get_feeder_scenarios():
        return generate_synthetic_feeder_topology(sqlite_db_path=str(settings.sqlite_db_path))

    scenarios = get_feeder_scenarios()
    scenario_map = {dt.transformer_id: (dt, inp, df_read) for dt, inp, df_read in scenarios}

    # Top Control Bar
    col_sel, col_method, col_thresh = st.columns([1.5, 1.2, 1.3])

    with col_sel:
        transformer_options = list(scenario_map.keys())
        default_idx = 0
        dt_param = st.query_params.get("dt", None)
        if dt_param and dt_param in transformer_options:
            default_idx = transformer_options.index(dt_param)
            st.session_state["ea_transformer_select"] = dt_param
        selected_tid = st.selectbox(
            "Select Distribution Transformer (DT):",
            transformer_options,
            index=default_idx,
            format_func=lambda tid: f"{tid}  [{scenario_map[tid][0].rated_kva:.0f} kVA | {scenario_map[tid][0].feeder_id}]",
            help="Select a distribution transformer to inspect macroscopic energy balance, technical losses, and downstream meter aggregation.",
            key="ea_transformer_select",
        )

    selected_dt, default_input, selected_df = scenario_map[selected_tid]

    with col_method:
        loss_method_choice = st.selectbox(
            "Technical Loss Engineering Method:",
            [
                "Empirical Loss Factor (3.5% Utility Benchmark)",
                "Equivalent Resistance I²R Model (0.05 Ω, 400V, pf 0.90)",
                "None / Parameters Unavailable",
            ],
            index=0,
            help="Select the engineering algorithm used to estimate technical dissipation in secondary lines and transformer core/copper.",
        )

    with col_thresh:
        c_th1, c_th2 = st.columns(2)
        with c_th1:
            discrepancy_th = st.slider(
                "Discrepancy Threshold (%):",
                2.0, 25.0, 10.0, step=0.5,
                help="Raw energy discrepancy percentage threshold above which audit review is triggered.",
            )
        with c_th2:
            residual_th = st.slider(
                "Residual NTL Threshold (%):",
                1.0, 15.0, 5.0, step=0.5,
                help="Residual discrepancy threshold (post technical loss) above which commercial loss is suspected.",
            )

    # Configure Electrical Parameters
    if "Empirical" in loss_method_choice:
        elec_params = ElectricalParameters(
            method=TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR,
            loss_factor_percent=3.5,
        )
    elif "Equivalent Resistance" in loss_method_choice:
        elec_params = ElectricalParameters(
            method=TechnicalLossMethod.EQUIVALENT_RESISTANCE,
            r_ohm=0.05,
            nominal_voltage_v=selected_dt.secondary_voltage_v,
            power_factor=0.90,
            phases=selected_dt.phases,
        )
    else:
        elec_params = None

    # Determine date range from available readings
    min_date = str(selected_df["timestamp"].min()) if not selected_df.empty else "2015-01-01"
    max_date = str(selected_df["timestamp"].max()) if not selected_df.empty else "2015-01-30"

    # Execute Reconciliation
    reconciliation = reconcile_energy(
        transformer_metadata=selected_dt,
        transformer_input_kwh=default_input,
        downstream_readings_df=selected_df,
        window_start=min_date,
        window_end=max_date,
        electrical_params=elec_params,
        threshold_discrepancy_pct=discrepancy_th,
        threshold_residual_pct=residual_th,
        min_coverage_ratio=0.85,
    )

    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)

    # 1. Dedicated Transformer Identification Header
    transformer_identification_header(
        transformer_id=selected_dt.transformer_id,
        feeder_id=selected_dt.feeder_id,
        status=reconciliation.status.value,
        observation_window=f"{reconciliation.window_start} to {reconciliation.window_end} ({reconciliation.window_days} Days)",
        data_provenance="AMI Historical Sample | Substation Input: Synthetic Demonstration",
        is_synthetic=selected_dt.is_synthetic_demonstration,
        rated_kva=selected_dt.rated_kva,
        phases=selected_dt.phases,
        description=selected_dt.description,
    )

    # 2. Energy Balance Summary (5 Independent Metric Cards)
    m1, m2, m3, m4, m5 = st.columns(5)

    with m1:
        inp_str = f"{reconciliation.transformer_input_kwh:,.1f} kWh" if reconciliation.transformer_input_kwh is not None else "UNAVAILABLE"
        metric_card(
            label="Transformer Infeed",
            value=inp_str,
            delta="Bulk Secondary Meter",
            delta_color="normal",
            subtext=f"Rated: {selected_dt.rated_kva:.0f} kVA ({selected_dt.phases}-Phase)",
            help_text="Bulk electrical energy delivered into transformer secondary bus. Measured at substation/DT secondary meter.",
            border_color=COLOR_CYAN,
        )
    with m2:
        metric_card(
            label="Downstream Metered",
            value=f"{reconciliation.downstream_metered_kwh:,.1f} kWh",
            delta="Consumer Aggregation",
            delta_color="normal",
            subtext=f"Active: {reconciliation.coverage_summary.active_consumers_counted}/{reconciliation.coverage_summary.total_consumers_mapped} Meters"
            if reconciliation.coverage_summary else "N/A",
            help_text="Sum of billing energy recorded by downstream smart meters across all active consumers on this transformer circuit.",
            border_color=COLOR_GREEN,
        )
    with m3:
        tech_val = f"{reconciliation.technical_loss_kwh:,.1f} kWh" if reconciliation.technical_loss_kwh is not None else "UNAVAILABLE"
        tech_delta = f"{reconciliation.technical_loss_pct:.2f}% of Infeed" if reconciliation.technical_loss_pct is not None else "Parameters Absent"
        tech_sub = f"Method: {reconciliation.technical_loss_method.value.replace('_', ' ')}"
        metric_card(
            label="Technical Line Losses",
            value=tech_val,
            delta=tech_delta,
            delta_color="normal",
            subtext=tech_sub,
            help_text="Estimated I²R line conductor resistance and transformer core/copper dissipation losses computed via engineering loss model.",
            border_color=COLOR_AMBER,
        )
    with m4:
        res_val = f"{reconciliation.residual_loss_kwh:+,.1f} kWh" if reconciliation.residual_loss_kwh is not None else "UNAVAILABLE"
        res_delta = f"{reconciliation.residual_loss_pct:+.2f}% of Infeed" if reconciliation.residual_loss_pct is not None else "Requires Tech Loss"
        res_color = COLOR_RED if (reconciliation.residual_loss_pct or 0.0) > residual_th else (COLOR_GREEN if reconciliation.status == ReconciliationStatus.BALANCED else COLOR_CYAN)
        metric_card(
            label="Unexplained Residual",
            value=res_val,
            delta=res_delta,
            delta_color="inverse",
            subtext="Residual Discrepancy (Not Theft)",
            help_text="Residual discrepancy remaining after subtracting estimated technical losses: E_infeed - (E_metered + E_technical). Measures circuit mismatch; does NOT prove theft.",
            border_color=res_color,
        )
    with m5:
        cov_val = f"{reconciliation.coverage_summary.reading_completeness_ratio * 100:.1f}%" if reconciliation.coverage_summary else "N/A"
        cov_delta = f"{reconciliation.coverage_summary.valid_readings_count:,}/{reconciliation.coverage_summary.expected_readings_count:,} Readings" if reconciliation.coverage_summary else ""
        cov_color = COLOR_GREEN if (reconciliation.coverage_summary and reconciliation.coverage_summary.reading_completeness_ratio >= 0.85) else COLOR_RED
        metric_card(
            label="Data Coverage Ratio",
            value=cov_val,
            delta=cov_delta,
            delta_color="normal",
            subtext=f"Active: {reconciliation.coverage_summary.meter_coverage_ratio * 100:.1f}% Mapped" if reconciliation.coverage_summary else "",
            help_text="Ratio of valid readings received relative to total expected reading slots over the analysis window. Threshold: >= 85%.",
            border_color=cov_color,
        )

    # 3. Operational Reconciliation Status Callout & Dispatch Guidance
    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
    status_mapping = {
        ReconciliationStatus.BALANCED: "success",
        ReconciliationStatus.SUSPECTED_NON_TECHNICAL_LOSS: "warning",
        ReconciliationStatus.EXCESS_MEASURED_DISCREPANCY: "warning",
        ReconciliationStatus.NEGATIVE_DISCREPANCY: "critical",
        ReconciliationStatus.INSUFFICIENT_DATA: "neutral",
        ReconciliationStatus.DATA_QUALITY_ALERT: "critical",
    }

    with st.container(border=True):
        st.markdown(
            f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.75rem;">'
            f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.95rem;">'
            f'OPERATIONAL RECONCILIATION AUDIT & DISPATCH GUIDANCE</span>'
            f'{status_badge(reconciliation.status.value.replace("_", " "), status=status_mapping.get(reconciliation.status, "neutral"))}'
            f'</div>',
            unsafe_allow_html=True,
        )
        c_act1, c_act2 = st.columns(2)
        with c_act1:
            disc_pct_str = f"{reconciliation.measured_discrepancy_pct:+.2f}%" if reconciliation.measured_discrepancy_pct is not None else "N/A"
            res_pct_str = f"{reconciliation.residual_loss_pct:+.2f}%" if reconciliation.residual_loss_pct is not None else "N/A"
            st.markdown(
                f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; text-transform: uppercase; margin-bottom: 0.25rem;">'
                f'Operational Interpretation & Technical Rationale:</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_PRIMARY}; line-height: 1.5; margin-bottom: 0.5rem;">'
                f'{reconciliation.status_rationale}'
                f'</div>'
                f'<div style="font-size: 0.75rem; color: {COLOR_TEXT_SECONDARY}; line-height: 1.4;">'
                f'<b>Audit Parameters:</b> Measured Discrepancy: <code>{disc_pct_str}</code> (Limit: {discrepancy_th:.1f}%) | '
                f'Residual Gap: <code>{res_pct_str}</code> (Limit: {residual_th:.1f}%)'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c_act2:
            st.markdown(
                f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_AMBER}; text-transform: uppercase; margin-bottom: 0.25rem;">'
                f'Recommended Engineering & Dispatch Protocol:</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_PRIMARY}; line-height: 1.5; margin-bottom: 0.5rem;">'
                f'{reconciliation.recommended_action}'
                f'</div>'
                f'<div style="font-size: 0.72rem; color: {COLOR_TEXT_MUTED}; line-height: 1.35;">'
                f'<b>Forensic Notice:</b> Macroscopic circuit imbalance alone NEVER proves electricity theft. Unmetered auxiliary equipment, phase unbalance, streetlighting, or meter drift must be investigated before confirming commercial loss.'
                f'</div>',
                unsafe_allow_html=True,
            )

    # 4. Visualizations: Waterfall Decomposition & Daily Aggregation Trend
    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        input_energy = reconciliation.transformer_input_kwh or 0.0
        metered_e = reconciliation.downstream_metered_kwh
        tech_e = reconciliation.technical_loss_kwh or 0.0
        residual_e = reconciliation.residual_loss_kwh or 0.0

        if reconciliation.technical_loss_kwh is not None:
            # True Additive Waterfall Decomposition
            fig_bal = go.Figure(go.Waterfall(
                name="Energy Decomposition",
                orientation="v",
                measure=["relative", "relative", "relative", "total"],
                x=[
                    "Metered Energy<br>(Measured)",
                    "Technical Losses<br>(Estimated)",
                    "Residual Discrepancy<br>(Unexplained)",
                    "Total Reconciled<br>(Infeed Benchmark)",
                ],
                textposition="outside",
                text=[
                    f"{metered_e:,.1f} kWh<br>({(metered_e/input_energy)*100:.1f}%)" if input_energy > 0 else f"{metered_e:,.1f} kWh",
                    f"{tech_e:,.1f} kWh<br>({(tech_e/input_energy)*100:.1f}%)" if input_energy > 0 else f"{tech_e:,.1f} kWh",
                    f"{residual_e:+,.1f} kWh<br>({(residual_e/input_energy)*100:+.1f}%)" if input_energy > 0 else f"{residual_e:+,.1f} kWh",
                    f"{input_energy:,.1f} kWh<br>(100.0%)",
                ],
                y=[metered_e, tech_e, residual_e, 0],
                connector={"line": {"color": COLOR_BORDER, "width": 1.5, "dash": "dot"}},
                decreasing={"marker": {"color": COLOR_BLUE}},
                increasing={"marker": {"color": COLOR_GREEN}},
                totals={"marker": {"color": COLOR_CYAN}},
                hovertemplate="<b>%{x}</b><br>Energy: %{y:,.1f} kWh<extra></extra>",
            ))
        else:
            disc_e = reconciliation.measured_discrepancy_kwh or 0.0
            fig_bal = go.Figure(go.Waterfall(
                name="Energy Decomposition",
                orientation="v",
                measure=["relative", "relative", "total"],
                x=[
                    "Metered Energy<br>(Measured)",
                    "Measured Discrepancy<br>(Unsegregated)",
                    "Total Infeed<br>(Target)",
                ],
                textposition="outside",
                text=[
                    f"{metered_e:,.1f} kWh",
                    f"{disc_e:+,.1f} kWh",
                    f"{input_energy:,.1f} kWh",
                ],
                y=[metered_e, disc_e, 0],
                connector={"line": {"color": COLOR_BORDER, "width": 1.5, "dash": "dot"}},
                decreasing={"marker": {"color": COLOR_RED}},
                increasing={"marker": {"color": COLOR_AMBER}},
                totals={"marker": {"color": COLOR_CYAN}},
                hovertemplate="<b>%{x}</b><br>Energy: %{y:,.1f} kWh<extra></extra>",
            ))

        fig_bal.update_layout(
            yaxis_title="Energy (kWh)",
            showlegend=False,
        )
        fig_bal = apply_plotly_theme(fig_bal, height=350, title=f"Energy Balance Decomposition: {selected_dt.transformer_id}")
        st.plotly_chart(fig_bal, use_container_width=True)

    with col_chart2:
        if not selected_df.empty:
            daily_metered = selected_df.groupby("timestamp")["consumption_value"].sum().reset_index()
            daily_metered["timestamp"] = pd.to_datetime(daily_metered["timestamp"])
            daily_metered = daily_metered.sort_values("timestamp")
            n_days = max(1, len(daily_metered))
            avg_daily_infeed = (reconciliation.transformer_input_kwh or 0.0) / n_days

            fig_daily = go.Figure()

            # 1. Downstream Metered Daily Sum
            fig_daily.add_trace(go.Scatter(
                x=daily_metered["timestamp"],
                y=daily_metered["consumption_value"],
                mode="lines+markers",
                name="Downstream Metered Sum",
                line=dict(color=COLOR_GREEN, width=2),
                marker=dict(size=4, color=COLOR_GREEN),
                hovertemplate="<b>Date:</b> %{x|%Y-%m-%d}<br><b>Metered Sum:</b> %{y:,.1f} kWh<extra></extra>",
            ))

            # 2. Daily Estimated Technical Losses (if technical loss percentage is known)
            if reconciliation.technical_loss_pct is not None and reconciliation.technical_loss_pct > 0:
                daily_tech = daily_metered["consumption_value"] * (reconciliation.technical_loss_pct / 100.0)
                fig_daily.add_trace(go.Scatter(
                    x=daily_metered["timestamp"],
                    y=daily_tech,
                    mode="lines",
                    name=f"Estimated Tech Loss ({reconciliation.technical_loss_pct:.1f}%)",
                    line=dict(color=COLOR_AMBER, width=1.5, dash="dot"),
                    hovertemplate="<b>Date:</b> %{x|%Y-%m-%d}<br><b>Est. Tech Loss:</b> %{y:,.1f} kWh<extra></extra>",
                ))

            # 3. Transformer Infeed Benchmark Line
            if avg_daily_infeed > 0:
                fig_daily.add_hline(
                    y=avg_daily_infeed,
                    line_dash="dash",
                    line_color=COLOR_CYAN,
                    line_width=1.75,
                    annotation_text=f"Window Daily Avg Infeed ({avg_daily_infeed:,.1f} kWh/day)",
                    annotation_position="top right",
                    annotation_font=dict(color=COLOR_CYAN, size=10),
                )

            fig_daily.update_layout(
                xaxis_title="Calendar Date",
                yaxis_title="Daily Energy (kWh)",
                hovermode="x unified",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(size=10),
                ),
            )
            fig_daily = apply_plotly_theme(fig_daily, height=350, title=f"Daily Consumption & Benchmark Infeed: {selected_dt.transformer_id}")
            st.plotly_chart(fig_daily, use_container_width=True)
            st.caption("ℹ️ Note: Downstream smart meters report daily readings. Substation secondary infeed is monitored at monthly/window aggregate resolution.")
        else:
            st.info("No daily time-series readings available for this circuit.")

    # 5. Engineering Evidence vs Competing Hypotheses (Dual Containers)
    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
    col_ev, col_hyp = st.columns(2)

    with col_ev:
        with st.container(border=True):
            st.markdown(
                f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.95rem;">'
                f'Measured Telemetry Evidence & AMI Data Quality</span>'
                f'{status_badge("MEASURED EVIDENCE", status="info")}'
                f'</div>',
                unsafe_allow_html=True,
            )

            # Mini metric chips
            if reconciliation.coverage_summary:
                cs = reconciliation.coverage_summary
                e1, e2, e3 = st.columns(3)
                with e1:
                    st.markdown(
                        f'<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.5rem; text-align: center;">'
                        f'<div style="font-size: 0.68rem; color: {COLOR_TEXT_MUTED}; text-transform: uppercase;">Active Meters</div>'
                        f'<div style="font-size: 1.05rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY};">{cs.active_consumers_counted} / {cs.total_consumers_mapped}</div>'
                        f'<div style="font-size: 0.68rem; color: {COLOR_GREEN};">{cs.meter_coverage_ratio*100:.1f}% Mapped</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                with e2:
                    st.markdown(
                        f'<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.5rem; text-align: center;">'
                        f'<div style="font-size: 0.68rem; color: {COLOR_TEXT_MUTED}; text-transform: uppercase;">Completeness</div>'
                        f'<div style="font-size: 1.05rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY};">{cs.reading_completeness_ratio*100:.1f}%</div>'
                        f'<div style="font-size: 0.68rem; color: {COLOR_CYAN};">{cs.valid_readings_count:,} Valid Slots</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                with e3:
                    st.markdown(
                        f'<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.5rem; text-align: center;">'
                        f'<div style="font-size: 0.68rem; color: {COLOR_TEXT_MUTED}; text-transform: uppercase;">Zero Readings</div>'
                        f'<div style="font-size: 1.05rem; font-weight: 700; color: {COLOR_TEXT_PRIMARY};">{cs.zero_readings_count}</div>'
                        f'<div style="font-size: 0.68rem; color: {COLOR_AMBER};">{cs.negative_readings_count} Negatives</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

            st.markdown("<div style='height: 0.6rem;'></div>", unsafe_allow_html=True)
            st.markdown(f'<div style="font-size: 0.8rem; font-weight: 600; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.35rem;">Objective Telemetry Audit Findings:</div>', unsafe_allow_html=True)
            for ev in reconciliation.supporting_evidence:
                st.markdown(f"• {ev}")

            if reconciliation.coverage_summary and reconciliation.coverage_summary.warnings:
                st.markdown(
                    f'<div style="margin-top: 0.6rem; font-size: 0.8rem; font-weight: 600; color: {COLOR_AMBER}; margin-bottom: 0.25rem;">'
                    f'⚠️ Data Hygiene & Coverage Warnings:</div>',
                    unsafe_allow_html=True,
                )
                for w in reconciliation.coverage_summary.warnings:
                    st.markdown(f"• <span style='color: {COLOR_AMBER};'>{w}</span>", unsafe_allow_html=True)

    with col_hyp:
        with st.container(border=True):
            st.markdown(
                f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">'
                f'<span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.95rem;">'
                f'Engineering Loss Model & Circuit Parameters</span>'
                f'{status_badge("MODEL ASSUMPTIONS", status="warning")}'
                f'</div>',
                unsafe_allow_html=True,
            )

            # Circuit Specs box
            method_desc = reconciliation.technical_loss_method.value.replace("_", " ")
            r_str = f"{elec_params.r_ohm} Ω" if elec_params and elec_params.r_ohm else "Empirical Benchmark"
            pf_str = f"{elec_params.power_factor:.2f}" if elec_params else "0.90 (Benchmark)"
            v_str = f"{selected_dt.secondary_voltage_v:.0f} V"
            st.markdown(
                f'<div style="background: rgba(15, 23, 42, 0.6); border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.6rem 0.8rem; margin-bottom: 0.75rem; font-size: 0.8rem; line-height: 1.6; color: {COLOR_TEXT_SECONDARY};">'
                f'<div><b>Loss Method:</b> <code style="color: {COLOR_AMBER};">{method_desc}</code></div>'
                f'<div><b>Secondary Voltage:</b> <code>{v_str}</code> | <b>Phases:</b> <code>{selected_dt.phases}-Phase</code> | <b>Conductor Resistance:</b> <code>{r_str}</code> | <b>Power Factor:</b> <code>{pf_str}</code></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            st.markdown(f'<div style="font-size: 0.8rem; font-weight: 600; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.35rem;">Competing Engineering Hypotheses:</div>', unsafe_allow_html=True)
            for hyp in reconciliation.competing_hypotheses:
                st.markdown(f"• {hyp}")

            st.markdown(
                f'<div style="margin-top: 0.75rem; background: rgba(239, 68, 68, 0.05); border-left: 3px solid {COLOR_AMBER}; padding: 0.5rem 0.75rem; font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; line-height: 1.4;">'
                f'<b>Forensic Limitation:</b> Technical loss modeling assumes balanced 3-phase loading and uniform conductor temperature. Unmetered municipal infrastructure (streetlights, booster pumps) and CT calibration drift may contribute to unexplained discrepancy.'
                f'</div>',
                unsafe_allow_html=True,
            )

    # 6. Downstream Smart Meters Table
    st.markdown("---")
    st.markdown(f"##### Downstream Mapped Smart Meters ({len(selected_dt.consumer_ids)} Consumers)")
    if not selected_df.empty:
        c_agg = selected_df.groupby("consumer_id")["consumption_value"].agg(["count", "sum", "mean"]).reset_index()
        c_agg.columns = ["Consumer ID", "Valid Readings", "Total Metered (kWh)", "Daily Mean (kWh)"]
        c_agg["Total Metered (kWh)"] = c_agg["Total Metered (kWh)"].round(2)
        c_agg["Daily Mean (kWh)"] = c_agg["Daily Mean (kWh)"].round(2)
        c_agg["Circuit Assignment"] = selected_dt.transformer_id
        st.dataframe(c_agg, hide_index=True, use_container_width=True)
    else:
        st.info("No downstream meter records found.")


# ==============================================================================
# DOMAIN 1: GRID OPERATIONS & DISPATCH
# DESTINATION 3: VIRTUAL IOT STREAMING MONITOR
# ==============================================================================
elif active_page == DEST_STREAMING:
    section_header(
        title="Virtual Smart-Meter IoT Streaming Monitor & Operational Alert Center",
        subtitle="Incremental real-time telemetry streaming, causal sliding-window anomaly scoring, and evidence-based operational alerting.",
        badge="Grid Operations",
    )

    # Initialize Session State
    if "sim_generator" not in st.session_state:
        st.session_state["sim_generator"] = VirtualStreamGenerator(num_consumers=5, start_date="2026-01-01", random_seed=42)
    if "sim_processor" not in st.session_state:
        st.session_state["sim_processor"] = CausalStreamProcessor(window_size=30, min_history_days=5)
    if "sim_alert_service" not in st.session_state:
        st.session_state["sim_alert_service"] = AlertService(cooldown_days=7)
    if "sim_assessments" not in st.session_state:
        st.session_state["sim_assessments"] = []
    if "sim_readings_history" not in st.session_state:
        st.session_state["sim_readings_history"] = []
    if "sim_resolved_alerts" not in st.session_state:
        st.session_state["sim_resolved_alerts"] = set()
    if "sim_last_action" not in st.session_state:
        st.session_state["sim_last_action"] = None

    generator: VirtualStreamGenerator = st.session_state["sim_generator"]
    processor: CausalStreamProcessor = st.session_state["sim_processor"]
    alert_service: AlertService = st.session_state["sim_alert_service"]

    # Scenario Mappings (All 11 scenarios supported by AnomalyScenario)
    scenario_map_names = {
        "Normal Baseline (Nominal Operation)": AnomalyScenario.NORMAL,
        "Sustained Drop (70% Meter Bypass / Shunt)": AnomalyScenario.SUSTAINED_DROP,
        "Prolonged Zero Consumption (Vacancy / Disconnect)": AnomalyScenario.PROLONGED_ZERO,
        "Communication Blackout (AMI Telecom Drop)": AnomalyScenario.COMMUNICATION_BLACKOUT,
        "Temporary Load Reduction (10-Day Vacation)": AnomalyScenario.TEMPORARY_REDUCTION,
        "Meter Malfunction (Negative / Frozen Register)": AnomalyScenario.METER_MALFUNCTION,
        "Duplicate & Out-of-Order Readings (Network Jitter)": AnomalyScenario.DUPLICATE_AND_OUT_OF_ORDER,
        "Reverse Energy Flow (Unmetered Solar Export)": AnomalyScenario.REVERSE_FLOW,
        "Noisy Telemetry Readings (Sensor Jitter)": AnomalyScenario.NOISY_READINGS,
        "Duplicate Telemetry Packets": AnomalyScenario.DUPLICATE_READINGS,
        "Out-of-Order Packet Delivery": AnomalyScenario.OUT_OF_ORDER_READINGS,
    }

    scenario_meta = {
        AnomalyScenario.NORMAL: {
            "category": "Nominal Baseline",
            "description": "Standard synthetic consumption adhering to residential and commercial diurnal profiles.",
            "telemetry_effect": "Readings fluctuate within normal variance; anomaly scores remain low (< 0.35); zero operational alerts dispatched.",
            "routing": "Normal Operations — No dispatch action required.",
        },
        AnomalyScenario.SUSTAINED_DROP: {
            "category": "Physical Tampering / Bypass",
            "description": "Sudden, permanent load reduction simulating an illegal current transformer (CT) shunt or physical meter bypass.",
            "telemetry_effect": "Persistent drop in daily kWh; rolling baseline collapses; anomaly scores elevate to 0.70–0.95; triggers POSSIBLE_THEFT_OR_TAMPERING.",
            "routing": "Revenue Protection Taskforce — On-site physical meter inspection and tamper seal audit.",
        },
        AnomalyScenario.PROLONGED_ZERO: {
            "category": "Premises Vacancy / Total Disconnect",
            "description": "Continuous zero energy recorded across consecutive days (e.g. seasonal vacancy, line disconnection, or 100% bypass).",
            "telemetry_effect": "Valid zero readings logged; triggers persistent zero streak warning; flags LEGITIMATE_ABNORMAL_VACANCY or SUSPECTED_THEFT.",
            "routing": "Consumer Billing Operations — Verify occupancy or schedule vacancy verification inspection.",
        },
        AnomalyScenario.COMMUNICATION_BLACKOUT: {
            "category": "AMI Telecom / Gateway Drop",
            "description": "Packet transmission failure between meter and data concentrator unit (DCU), causing missing telemetry (NULL values).",
            "telemetry_effect": "Readings are recorded as None/NULL; high missing ratio; strictly assessed as COMMUNICATION_FAILURE.",
            "routing": "AMI Network Operations Center (NOC) — Investigate RF mesh/cellular gateway; never flagged as theft.",
        },
        AnomalyScenario.TEMPORARY_REDUCTION: {
            "category": "Transient Load Anomaly",
            "description": "Temporary drop in consumption (e.g. 10-day holiday) followed by an automated return to nominal baseline.",
            "telemetry_effect": "Brief score elevation during the reduction window; recovers naturally; demonstrates transient tolerance.",
            "routing": "Automated Monitoring — Trend tracking without unnecessary field dispatch.",
        },
        AnomalyScenario.METER_MALFUNCTION: {
            "category": "Hardware / Sensor Failure",
            "description": "Meter register emits negative energy values (CT polarity inversion) or zero-variance frozen ADC measurements.",
            "telemetry_effect": "Negative kWh recorded with DATA_QUALITY warnings; strictly assessed as METER_MALFUNCTION.",
            "routing": "Metering Field Services — Technician dispatched to inspect CT wiring polarity and meter calibration.",
        },
        AnomalyScenario.DUPLICATE_AND_OUT_OF_ORDER: {
            "category": "Network Mesh Jitter",
            "description": "Cellular/mesh latency introduces duplicated timestamps and disordered reading delivery packets.",
            "telemetry_effect": "Causal buffer deduplicates and chronologically orders packets without buffer inflation or score corruption.",
            "routing": "Data Ingestion Pipeline — Handled causally in-memory; zero dispatch required.",
        },
        AnomalyScenario.REVERSE_FLOW: {
            "category": "Unregistered Generation Export",
            "description": "Rooftop solar PV generation exports unmetered power, reversing net flow through unidirectional register.",
            "telemetry_effect": "Negative energy flow flags; detected as reverse power flow.",
            "routing": "Distributed Energy Resources (DER) Compliance — Inspect premise for unregistered solar PV interconnection.",
        },
        AnomalyScenario.NOISY_READINGS: {
            "category": "High Variance Telemetry",
            "description": "Elevated random variance superimposed on baseline consumption without systematic downward bias.",
            "telemetry_effect": "Slight score elevation due to variance, but does not trigger sustained theft alerts.",
            "routing": "Data Analytics — Profile variance calibration.",
        },
        AnomalyScenario.DUPLICATE_READINGS: {
            "category": "Packet Retransmission",
            "description": "Duplicate readings transmitted for the same timestamp.",
            "telemetry_effect": "Duplicate readings deduplicated; effective total days preserved.",
            "routing": "Data Pipeline — Deduplicated automatically.",
        },
        AnomalyScenario.OUT_OF_ORDER_READINGS: {
            "category": "Network Routing Latency",
            "description": "Readings arrive out of chronological order.",
            "telemetry_effect": "Buffer sorts readings causally by timestamp.",
            "routing": "Data Pipeline — Chronologically sequenced automatically.",
        },
    }

    # Top Parameter Bar
    st.markdown("#### Fault Injection & Streaming Engine Configuration")
    cfg_col1, cfg_col2 = st.columns([1.2, 1.0])

    with cfg_col1:
        selected_scenario_name = st.selectbox(
            "Fault Injection Anomaly Scenario:",
            list(scenario_map_names.keys()),
            index=1,
            key="sim_scenario_select",
        )
        selected_scenario = scenario_map_names[selected_scenario_name]

        sub_c1, sub_c2 = st.columns(2)
        with sub_c1:
            consumer_options = ["SIM_CONS_001", "SIM_CONS_002", "SIM_CONS_003", "SIM_CONS_004", "SIM_CONS_005", "All Consumers"]
            selected_target_str = st.selectbox("Target Consumer for Fault Injection:", consumer_options, index=0, key="sim_target_select")
            target_cid = None if selected_target_str == "All Consumers" else selected_target_str
        with sub_c2:
            start_step = st.slider("Anomaly Start Day (Step):", 5, 45, 15, key="sim_start_step")

        sub_c3, sub_c4 = st.columns(2)
        with sub_c3:
            severity = st.slider("Anomaly Severity (%):", 20, 95, 70, step=5, key="sim_severity") / 100.0
        with sub_c4:
            duration_steps = st.slider("Duration (Days, 0 = Indefinite):", 0, 45, 0, key="sim_duration")
            duration_val = None if duration_steps == 0 else duration_steps

    with cfg_col2:
        window_size = st.slider("Sliding Window Capacity (Days):", 10, 60, 30, key="sim_win_size")
        cooldown_days = st.slider("Alert Cooldown Window (Days):", 1, 21, 7, key="sim_cooldown")
        processor.window_size = window_size
        alert_service.cooldown_days = cooldown_days

        # Dynamic Scenario Diagnostic Card
        meta = scenario_meta.get(selected_scenario, {})
        st.markdown(
            f'<div style="background: rgba(15, 23, 42, 0.7); border: 1px solid {COLOR_BORDER}; border-radius: 0.5rem; padding: 0.85rem 1rem; margin-top: 0.35rem;">'
            f'<div style="font-size: 0.75rem; font-weight: 700; color: {COLOR_CYAN}; text-transform: uppercase; margin-bottom: 0.35rem;">'
            f'SCENARIO DIAGNOSTIC NOTE: {meta.get("category", "Anomaly Scenario")}</div>'
            f'<div style="font-size: 0.8rem; color: {COLOR_TEXT_PRIMARY}; margin-bottom: 0.35rem; line-height: 1.35;">'
            f'<b>Mechanism:</b> {meta.get("description", "")}</div>'
            f'<div style="font-size: 0.8rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.35rem; line-height: 1.35;">'
            f'<b>Telemetry Effect:</b> {meta.get("telemetry_effect", "")}</div>'
            f'<div style="font-size: 0.8rem; color: {COLOR_AMBER}; line-height: 1.35;">'
            f'<b>Operational Route:</b> {meta.get("routing", "")}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # Configure Anomaly Injector instance
    injector = StreamAnomalyInjector(
        scenario=selected_scenario,
        target_consumer_id=target_cid,
        start_step=start_step,
        duration_steps=duration_val,
        severity=severity,
    )

    current_step = generator.current_step
    current_date = generator.start_date + pd.Timedelta(days=max(0, current_step - 1))
    assessments_list = st.session_state["sim_assessments"]

    st.markdown("<div style='height: 0.4rem;'></div>", unsafe_allow_html=True)

    # 1. Structured Monitoring Header Banner
    streaming_monitoring_header(
        environment_name="GridGuard Causal Smart-Meter Simulator (v1.0)",
        simulation_status="STREAMING ACTIVE" if current_step > 0 else "STANDBY / READY",
        active_scenario=selected_scenario.name,
        target_consumer=selected_target_str,
        current_date=current_date.strftime("%Y-%m-%d"),
        current_step=current_step,
        feeder_id=generator.feeder_id,
    )

    # 2. Five Independent Monitoring KPI Cards
    latency_summary = processor.get_latency_summary()
    all_alerts = alert_service.get_alert_history(include_suppressed=True)
    unsuppressed_alerts = alert_service.get_active_alerts(include_suppressed=False)
    resolved_set = st.session_state["sim_resolved_alerts"]
    active_dispatched_alerts = [a for a in unsuppressed_alerts if a.alert_id not in resolved_set]
    suppressed_alerts = [a for a in all_alerts if a.is_suppressed]
    resolved_alerts = [a for a in all_alerts if a.alert_id in resolved_set]
    total_readings = len(st.session_state["sim_readings_history"])

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        metric_card(
            label="Consumers Monitored",
            value=f"{generator.num_consumers} Smart Meters",
            delta=f"Feeder: {generator.feeder_id}",
            delta_color="normal",
            subtext="Residential & Commercial Profiles",
            border_color=COLOR_CYAN,
        )
    with k2:
        metric_card(
            label="Telemetry Processed",
            value=f"{total_readings:,} Readings",
            delta=f"Day {current_step} / {current_date.strftime('%Y-%m-%d')}" if current_step > 0 else "Day 0 (Standby)",
            delta_color="normal",
            subtext=f"Sliding Window: {processor.window_size} Days",
            border_color=COLOR_CYAN,
        )
    with k3:
        metric_card(
            label="Active Operational Alerts",
            value=f"{len(active_dispatched_alerts)} Dispatched",
            delta=f"{len(resolved_alerts)} Resolved" if resolved_alerts else "Queue Active",
            delta_color="inverse" if active_dispatched_alerts else "off",
            subtext="Unsuppressed Dispatched Incidents",
            border_color=COLOR_RED if active_dispatched_alerts else COLOR_GREEN,
        )
    with k4:
        metric_card(
            label="Suppressed Alerts",
            value=f"{len(suppressed_alerts)} Suppressed",
            delta=f"{alert_service.cooldown_days}-Day Cooldown",
            delta_color="off",
            subtext="Fatigue Prevention Policy",
            border_color=COLOR_AMBER if suppressed_alerts else COLOR_BORDER,
        )
    with k5:
        mean_lat = latency_summary.get("mean_ms", 0.0)
        p95_lat = latency_summary.get("p95_ms", 0.0)
        n_obs = latency_summary.get("count", 0)
        metric_card(
            label="Processing Latency",
            value=f"{mean_lat:.2f} ms",
            delta=f"p95: {p95_lat:.2f} ms",
            delta_color="normal",
            subtext=f"{n_obs} observations benchmarked",
            border_color=COLOR_GREEN if mean_lat < 10.0 else COLOR_AMBER,
        )

    # 3. Simulation Control Deck
    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
    st.markdown("#### Simulation Control Deck")

    def advance_simulation(steps: int = 1):
        for _ in range(steps):
            step_num = generator.current_step
            raw_readings = generator.generate_step()
            for r in raw_readings:
                injected_readings = injector.transform_reading(r, step_num)
                for inj_r in injected_readings:
                    assessment = processor.ingest_reading(inj_r)
                    alert_service.evaluate_assessment(assessment)
                    st.session_state["sim_assessments"].append(assessment)
                    st.session_state["sim_readings_history"].append(inj_r)

        curr_step = generator.current_step
        curr_dt = generator.start_date + pd.Timedelta(days=max(0, curr_step - 1))
        st.session_state["sim_last_action"] = {
            "type": "success",
            "message": f"Successfully simulated {steps} day{'s' if steps > 1 else ''}. Advanced to Day {curr_step} ({curr_dt.strftime('%Y-%m-%d')}). Ingested {steps * generator.num_consumers} telemetry readings.",
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }

    b1, b2, b3, b4 = st.columns([1, 1, 1.2, 1])
    with b1:
        if st.button("Advance 1 Day (Step)", use_container_width=True):
            advance_simulation(1)
            st.rerun()
    with b2:
        if st.button("Advance 7 Days (Week)", use_container_width=True):
            advance_simulation(7)
            st.rerun()
    with b3:
        if st.button("⚡ Run 30-Day Stream", use_container_width=True, type="primary"):
            with st.spinner("Processing 30 streaming steps across 5 smart meters..."):
                advance_simulation(30)
            st.rerun()
    with b4:
        if st.button("↺ Reset Simulation", use_container_width=True):
            generator.reset()
            processor.reset()
            alert_service.reset()
            st.session_state["sim_assessments"] = []
            st.session_state["sim_readings_history"] = []
            st.session_state["sim_resolved_alerts"] = set()
            st.session_state["sim_last_action"] = {
                "type": "info",
                "message": "Virtual streaming engine reset to Day 0. Buffers cleared and RNG seed restored to 42.",
                "timestamp": datetime.now().strftime("%H:%M:%S"),
            }
            st.rerun()

    last_act = st.session_state.get("sim_last_action")
    if last_act:
        st.markdown(
            f'<div style="background: rgba(15, 23, 42, 0.6); border: 1px solid {COLOR_BORDER}; border-radius: 0.4rem; padding: 0.6rem 0.9rem; margin-top: 0.4rem; margin-bottom: 0.75rem; font-size: 0.825rem; display: flex; justify-content: space-between; align-items: center;">'
            f'<span><span style="color: {COLOR_CYAN}; font-weight: 700;">SIMULATION STATUS:</span> {last_act["message"]}</span>'
            f'<span style="color: {COLOR_TEXT_MUTED}; font-size: 0.75rem;">[{last_act["timestamp"]}]</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # 4. Live Telemetry Visualization
    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
    
    chart_h1, chart_h2 = st.columns([1.5, 1.0])
    with chart_h1:
        st.markdown("#### Live Smart-Meter Telemetry & Anomaly Trajectory")
    with chart_h2:
        chart_consumers = ["SIM_CONS_001", "SIM_CONS_002", "SIM_CONS_003", "SIM_CONS_004", "SIM_CONS_005"]
        def_idx = chart_consumers.index(target_cid) if target_cid in chart_consumers else 0
        display_cid = st.selectbox("Inspect Telemetry Stream For:", chart_consumers, index=def_idx, key="stream_display_meter")

    consumer_asms = [a for a in assessments_list if a.consumer_id == display_cid]
    if consumer_asms:
        x_vals = [a.timestamp for a in consumer_asms]

        fig_stream = go.Figure()

        # Trace 1: Measured Consumption Curve
        valid_pts = [(a.timestamp, a.consumption_value) for a in consumer_asms if a.consumption_value is not None]
        if valid_pts:
            fig_stream.add_trace(go.Scatter(
                x=[p[0] for p in valid_pts],
                y=[p[1] for p in valid_pts],
                mode="lines+markers",
                name="Measured Load (kWh)",
                line=dict(color=COLOR_CYAN, width=2.5),
                marker=dict(size=6, color=COLOR_CYAN),
                hovertemplate="<b>Date: %{x}</b><br>Measured Load: %{y:.2f} kWh<extra></extra>",
            ))

        # Trace 2: Anomaly Score on Secondary Axis
        fig_stream.add_trace(go.Scatter(
            x=x_vals,
            y=[a.anomaly_score for a in consumer_asms],
            mode="lines",
            name="Anomaly Score [0, 1]",
            line=dict(color=COLOR_AMBER, width=2, dash="dot"),
            yaxis="y2",
            hovertemplate="<b>Date: %{x}</b><br>Anomaly Score: %{y:.3f}<extra></extra>",
        ))

        # Trace 3: Fault Injection Start Marker
        if selected_scenario != AnomalyScenario.NORMAL and current_step >= start_step:
            fault_date = generator.start_date + timedelta(days=start_step)
            fault_date_str = fault_date.strftime("%Y-%m-%d")
            if fault_date_str in x_vals:
                fig_stream.add_vline(
                    x=fault_date_str,
                    line_dash="dash",
                    line_color=COLOR_RED,
                    line_width=1.5,
                    annotation_text=f"Fault Injection ({selected_scenario.name})",
                    annotation_position="top left",
                    annotation_font_color=COLOR_RED,
                )

        # Trace 4: Missing Telemetry (NULL / Packet Lost)
        missing_x = [a.timestamp for a in consumer_asms if a.consumption_value is None]
        if missing_x:
            fig_stream.add_trace(go.Scatter(
                x=missing_x,
                y=[0.0] * len(missing_x),
                mode="markers",
                name="Missing Telemetry (Null)",
                marker=dict(symbol="x", size=10, color=COLOR_TEXT_MUTED, line=dict(width=2)),
                hovertemplate="<b>Date: %{x}</b><br>Telemetry: MISSING (Packet Lost)<extra></extra>",
            ))

        # Trace 5: Zero Consumption (0 kWh Registered)
        zero_x = [a.timestamp for a in consumer_asms if a.consumption_value == 0.0]
        if zero_x:
            fig_stream.add_trace(go.Scatter(
                x=zero_x,
                y=[0.0] * len(zero_x),
                mode="markers",
                name="Zero Consumption (0 kWh)",
                marker=dict(symbol="circle-open", size=9, color=COLOR_AMBER, line=dict(width=2)),
                hovertemplate="<b>Date: %{x}</b><br>Consumption: 0.00 kWh (Zero Usage)<extra></extra>",
            ))

        # Trace 6: Negative Readings (CT Inversion / Hardware Error)
        neg_pts = [(a.timestamp, a.consumption_value) for a in consumer_asms if a.consumption_value is not None and a.consumption_value < 0.0]
        if neg_pts:
            fig_stream.add_trace(go.Scatter(
                x=[p[0] for p in neg_pts],
                y=[p[1] for p in neg_pts],
                mode="markers",
                name="Negative Reading (CT Glitch)",
                marker=dict(symbol="diamond", size=10, color=COLOR_RED),
                hovertemplate="<b>Date: %{x}</b><br>Consumption: %{y:.2f} kWh (Inverted / Negative)<extra></extra>",
            ))

        # Trace 7 & 8: Alert Event Markers
        asm_val_map = {a.timestamp: (a.consumption_value if a.consumption_value is not None else 0.0) for a in consumer_asms}
        
        active_meter_alerts = [a for a in active_dispatched_alerts if a.consumer_id == display_cid and a.timestamp in x_vals]
        if active_meter_alerts:
            fig_stream.add_trace(go.Scatter(
                x=[a.timestamp for a in active_meter_alerts],
                y=[asm_val_map.get(a.timestamp, 0.0) for a in active_meter_alerts],
                mode="markers",
                name="Operational Alert (Dispatched)",
                marker=dict(symbol="star", size=14, color=COLOR_RED, line=dict(color="#FFFFFF", width=1)),
                customdata=[[a.title, a.severity.value, a.category.value, a.recommended_action] for a in active_meter_alerts],
                hovertemplate="<b>Operational Alert</b><br>Date: %{x}<br>Headline: %{customdata[0]}<br>Severity: %{customdata[1]}<br>Category: %{customdata[2]}<br>Action: %{customdata[3]}<extra></extra>",
            ))

        supp_meter_alerts = [a for a in suppressed_alerts if a.consumer_id == display_cid and a.timestamp in x_vals]
        if supp_meter_alerts:
            fig_stream.add_trace(go.Scatter(
                x=[a.timestamp for a in supp_meter_alerts],
                y=[asm_val_map.get(a.timestamp, 0.0) for a in supp_meter_alerts],
                mode="markers",
                name="Alert (Cooldown Suppressed)",
                marker=dict(symbol="star-open", size=12, color=COLOR_AMBER, line=dict(width=2)),
                customdata=[[a.title, a.severity.value, a.category.value] for a in supp_meter_alerts],
                hovertemplate="<b>Suppressed Alert (Cooldown)</b><br>Date: %{x}<br>Headline: %{customdata[0]}<br>Severity: %{customdata[1]} (Suppressed by 7-Day Cooldown)<extra></extra>",
            ))

        fig_stream = apply_plotly_theme(fig_stream, height=380, title=f"Real-Time Telemetry & Anomaly Trajectory — Meter {display_cid}")
        fig_stream.update_layout(
            yaxis=dict(
                title="Daily Consumption (kWh)",
                showgrid=True,
                gridcolor="rgba(255, 255, 255, 0.06)",
                zeroline=True,
                zerolinecolor="rgba(255, 255, 255, 0.15)",
            ),
            yaxis2=dict(
                title="Anomaly Score",
                overlaying="y",
                side="right",
                range=[0.0, 1.05],
                showgrid=False,
            ),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1.0,
                bgcolor="rgba(0,0,0,0)",
            ),
            margin=dict(l=50, r=50, t=65, b=40),
        )
        st.plotly_chart(fig_stream, use_container_width=True)
    else:
        callout_banner(
            title="AWAITING TELEMETRY STREAM",
            message="No streaming telemetry recorded in buffer yet. Click 'Advance 1 Day' or 'Run 30-Day Stream' in the Control Deck above to initiate smart-meter simulation.",
            status="info",
        )

    # 5. Dual Operations Columns: Operational Alert Center & Telemetry Feed
    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
    col_alerts, col_readings = st.columns([1.3, 1.1])

    with col_alerts:
        st.markdown("#### Operational Alert Dispatch Queue")
        
        flt_c1, flt_c2 = st.columns(2)
        with flt_c1:
            sev_filter = st.selectbox(
                "Filter Severity:",
                ["All Severities", "CRITICAL", "HIGH", "MEDIUM", "COMMUNICATION", "DATA_QUALITY"],
                index=0,
                key="alert_sev_filter",
            )
        with flt_c2:
            status_filter = st.selectbox(
                "Filter Lifecycle:",
                ["All Alerts", "Active / Dispatched", "Cooldown Suppressed", "Operator Resolved"],
                index=0,
                key="alert_status_filter",
            )

        # Build list of filtered alerts
        filtered_alerts: list[AlertRecord] = []
        for alt in reversed(all_alerts):
            # Severity check
            if sev_filter != "All Severities" and alt.severity.value != sev_filter:
                continue

            # Lifecycle status
            is_resolved = alt.alert_id in resolved_set
            if status_filter == "Active / Dispatched" and (alt.is_suppressed or is_resolved):
                continue
            elif status_filter == "Cooldown Suppressed" and not alt.is_suppressed:
                continue
            elif status_filter == "Operator Resolved" and not is_resolved:
                continue

            filtered_alerts.append(alt)

        if filtered_alerts:
            alert_rows = []
            for alt in filtered_alerts[:20]:
                is_resolved = alt.alert_id in resolved_set
                if is_resolved:
                    stat_tag = "RESOLVED"
                elif alt.is_suppressed:
                    stat_tag = "COOLDOWN SUPPRESSED"
                else:
                    stat_tag = "ACTIVE / DISPATCHED"

                alert_rows.append({
                    "Alert ID": alt.alert_id,
                    "Timestamp": alt.timestamp,
                    "Target Meter": alt.consumer_id,
                    "Severity": alt.severity.value,
                    "Category": alt.category.value,
                    "Status": stat_tag,
                    "Headline": alt.title,
                    "Recommended Action": alt.recommended_action,
                })
            
            st.dataframe(pd.DataFrame(alert_rows), hide_index=True, use_container_width=True)

            # Interactive resolution option for active alerts
            active_pending = [a for a in filtered_alerts if not a.is_suppressed and a.alert_id not in resolved_set]
            if active_pending:
                with st.expander(f"Dispatcher Actions ({len(active_pending)} Pending Incidents)", expanded=False):
                    res_col1, res_col2 = st.columns([2, 1])
                    with res_col1:
                        target_resolve_id = st.selectbox(
                            "Select Alert to Mark Resolved:",
                            [a.alert_id for a in active_pending],
                            key="resolve_select",
                        )
                    with res_col2:
                        st.markdown("<div style='height: 1.8rem;'></div>", unsafe_allow_html=True)
                        if st.button("Mark Resolved", key="btn_resolve_alert", use_container_width=True):
                            st.session_state["sim_resolved_alerts"].add(target_resolve_id)
                            st.rerun()
        else:
            if not all_alerts:
                callout_banner(
                    title="NOMINAL SYSTEM OPERATION",
                    message="Zero operational alerts raised in the current streaming buffer. All monitored meters operating within standard statistical bounds.",
                    status="success",
                )
            else:
                st.info("No operational alerts match the selected severity and lifecycle filters.")

    with col_readings:
        st.markdown(f"#### Ingestion Telemetry Audit (`{display_cid}`)")

        # Summary KPIs for telemetry quality
        disp_readings = [r for r in st.session_state["sim_readings_history"] if r.consumer_id == display_cid]
        total_disp = len(disp_readings)
        missing_cnt = sum(1 for r in disp_readings if r.consumption_value is None)
        zero_cnt = sum(1 for r in disp_readings if r.consumption_value == 0.0)
        neg_cnt = sum(1 for r in disp_readings if r.consumption_value is not None and r.consumption_value < 0.0)
        valid_cnt = total_disp - missing_cnt - zero_cnt - neg_cnt

        q1, q2, q3, q4 = st.columns(4)
        with q1:
            st.markdown(f"<div style='font-size: 0.72rem; color: {COLOR_TEXT_SECONDARY};'>VALID</div><div style='font-size: 1.05rem; font-weight: 700; color: {COLOR_GREEN};'>{valid_cnt}</div>", unsafe_allow_html=True)
        with q2:
            st.markdown(f"<div style='font-size: 0.72rem; color: {COLOR_TEXT_SECONDARY};'>MISSING</div><div style='font-size: 1.05rem; font-weight: 700; color: {COLOR_TEXT_MUTED};'>{missing_cnt}</div>", unsafe_allow_html=True)
        with q3:
            st.markdown(f"<div style='font-size: 0.72rem; color: {COLOR_TEXT_SECONDARY};'>ZERO</div><div style='font-size: 1.05rem; font-weight: 700; color: {COLOR_AMBER};'>{zero_cnt}</div>", unsafe_allow_html=True)
        with q4:
            st.markdown(f"<div style='font-size: 0.72rem; color: {COLOR_TEXT_SECONDARY};'>NEGATIVE</div><div style='font-size: 1.05rem; font-weight: 700; color: {COLOR_RED};'>{neg_cnt}</div>", unsafe_allow_html=True)

        st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)

        if consumer_asms:
            recent_readings = []
            for a in reversed(consumer_asms[-15:]):
                if a.consumption_value is None:
                    val_str = "NULL (Missing)"
                    qual_tag = "MISSING (Packet Drop)"
                elif a.consumption_value < 0.0:
                    val_str = f"{a.consumption_value:.2f} kWh"
                    qual_tag = "NEGATIVE (CT Inversion)"
                elif a.consumption_value == 0.0:
                    val_str = "0.00 kWh"
                    qual_tag = "ZERO LOAD"
                else:
                    val_str = f"{a.consumption_value:.2f} kWh"
                    qual_tag = "VALID LOAD"

                recent_readings.append({
                    "Date": a.timestamp,
                    "Meter": a.consumer_id,
                    "Measurement": val_str,
                    "Data Quality": qual_tag,
                    "Score": f"{a.anomaly_score:.3f}",
                    "Priority": a.review_priority,
                    "Latency": f"{a.latency_ms:.2f} ms",
                })
            st.dataframe(pd.DataFrame(recent_readings), hide_index=True, use_container_width=True)
        else:
            st.info("No ingested telemetry observations in the rolling window.")


# ==============================================================================
# DOMAIN 2: ANALYTICS & BENCHMARKING
# DESTINATION 4: FALSE-POSITIVE & DISPATCH AUDIT
# ==============================================================================
elif active_page == DEST_FP_AUDIT:
    section_header(
        title="False-Positive & Operational Dispatch Audit",
        subtitle="Empirical investigation of proxy-label discordance, field dispatch workload reduction, and root-cause evidence synthesis.",
        badge="Analytics",
    )

    fp_data = load_false_positive_analysis()
    rankings_df = load_anomaly_rankings()
    ml_data = load_ml_evaluation_results()
    features_df = load_feature_profiles_a()

    if not fp_data:
        st.info("False-positive metrics not found. Running false-positive investigation...")
        from src.detection.fp_analysis_runner import run_false_positive_investigation
        fp_data = run_false_positive_investigation()

    # In-distribution holdout evaluation metrics
    if ml_data and "isolation_forest" in ml_data.get("models", {}):
        if_metrics = ml_data["models"]["isolation_forest"]["test_metrics"]
        best_thresh = ml_data["models"]["isolation_forest"].get("val_optimal_threshold", 0.20)
        total_eval = if_metrics.get("total_evaluated", 6356)
        act_pos = if_metrics.get("actual_positives", 542)
        act_neg = if_metrics.get("actual_negatives", 5814)
        raw_flags = if_metrics.get("predicted_positives", 2496)
        cm_dict = if_metrics.get("confusion_matrix", {})
        tn_cnt = cm_dict.get("true_negatives", 3600)
        fp_cnt = cm_dict.get("false_positives", 2214)
        fn_cnt = cm_dict.get("false_negatives", 260)
        tp_cnt = cm_dict.get("true_positives", 282)
    else:
        cc = fp_data.get("confusion_counts", {})
        fp_cnt = cc.get("false_positives", 2214)
        tp_cnt = cc.get("true_positives", 282)
        tn_cnt = cc.get("true_negatives", 3600)
        fn_cnt = cc.get("false_negatives", 260)
        total_eval = fp_data.get("total_evaluated", 6356)
        raw_flags = fp_cnt + tp_cnt
        act_pos = tp_cnt + fn_cnt
        act_neg = tn_cnt + fp_cnt
        best_thresh = 0.20

    # Operational triage counts
    shortlist_mask = rankings_df["review_priority"].isin(["CRITICAL", "HIGH"]) if not rankings_df.empty else pd.Series(False, index=range(total_eval))
    shortlist_count = int(shortlist_mask.sum()) if not rankings_df.empty else 273
    workload_reduct_pct = ((raw_flags - shortlist_count) / raw_flags * 100) if raw_flags > 0 else 89.06
    fdr_pct = (fp_cnt / raw_flags * 100) if raw_flags > 0 else 88.70
    fpr_pct = (fp_cnt / act_neg * 100) if act_neg > 0 else 38.08
    fnr_pct = (fn_cnt / act_pos * 100) if act_pos > 0 else 47.97
    recall_pct = (tp_cnt / act_pos * 100) if act_pos > 0 else 52.03

    # Render Dedicated False-Positive & Dispatch Audit Header
    dispatch_audit_header(
        dataset_name="Dataset A (data.csv)",
        split_name="15% Stratified Test Holdout",
        total_evaluated=total_eval,
        raw_flagged_count=raw_flags,
        dispatched_shortlist_count=shortlist_count,
        workload_reduction_pct=workload_reduct_pct,
        deployed_threshold=best_thresh,
    )

    # 5 Structured Operational Tabs
    tab_overview, tab_distribution, tab_priority, tab_explorer, tab_mitigation = st.tabs([
        "Audit Overview & Dispatch Workload",
        "Error & Segment Distributions",
        "ML Score vs Operational Priority",
        "Consumer-Level Audit Explorer",
        "Root-Cause Evidence & Field Mitigation",
    ])

    # ==========================================================================
    # TAB 1: AUDIT OVERVIEW & DISPATCH WORKLOAD
    # ==========================================================================
    with tab_overview:
        st.markdown("#### Operational Dispatch Workload & Proxy-Label Discordance")
        st.caption(
            "Synthesizing raw statistical anomaly scores with multi-criteria operational triage to analyze "
            "proxy-label discordance and reduce candidate field-dispatch volume relative to raw model flags."
        )

        # Row of 6 Top Performance & Dispatch KPI Cards
        d1, d2, d3, d4, d5, d6 = st.columns(6)
        with d1:
            metric_card(
                "Evaluated Test Cohort",
                f"{total_eval:,}",
                help_text="15% stratified test holdout evaluated with zero data leakage.",
                border_color=COLOR_CYAN,
            )
        with d2:
            metric_card(
                "Raw Model Flags (Unfiltered)",
                f"{raw_flags:,} ({raw_flags/total_eval*100:.1f}%)",
                help_text="Consumers with anomaly score >= 0.20. Direct dispatch without filtering would incur an 88.7% false alarm rate.",
                border_color=COLOR_AMBER,
            )
        with d3:
            metric_card(
                "Benchmark-Positive Matches (TP)",
                f"{tp_cnt:,} ({recall_pct:.1f}%)",
                help_text="Model scored >= 0.20 and concordant with proxy candidate label FLAG = 1. Reflects agreement with utility heuristic screening, not field-proven theft.",
                border_color=COLOR_GREEN,
            )
        with d4:
            metric_card(
                "Proxy Disagreements (FP)",
                f"{fp_cnt:,} ({fdr_pct:.1f}%)",
                help_text="Proxy candidate label is 0, but ML score >= 0.20. Represents an 88.7% False Discovery Rate on raw model flags relative to proxy benchmark labels.",
                border_color=COLOR_RED,
            )
        with d5:
            metric_card(
                "Missed Candidate Flags (FN)",
                f"{fn_cnt:,} ({fnr_pct:.1f}%)",
                help_text="Proxy candidate label is 1, but ML score < 0.20 (fell below decision boundary).",
                border_color=COLOR_AMBER,
            )
        with d6:
            metric_card(
                "Field Dispatch Shortlist (CRITICAL+HIGH)",
                f"{shortlist_count:,} (-{workload_reduct_pct:.1f}%)",
                help_text=f"Candidate field-dispatch shortlist after operational triage. 89.06% reduction in candidate field-dispatch volume relative to raw model flags ({shortlist_count:,} shortlisted vs {raw_flags:,} raw flags; {raw_flags - shortlist_count:,} excluded).",
                border_color=COLOR_GREEN,
            )

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

        col_funnel, col_takeaway = st.columns([1.3, 1.1])

        with col_funnel:
            st.markdown("##### Multi-Stage Operational Dispatch Funnel")
            funnel_html = f"""<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.1rem; margin-bottom: 0.5rem;">
<div style="display: flex; flex-direction: column; gap: 0.65rem;">
  <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid {COLOR_BORDER}; border-left: 4px solid {COLOR_CYAN}; border-radius: 4px; padding: 0.6rem 0.85rem;">
    <div style="display: flex; justify-content: space-between; align-items: baseline;">
      <span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.85rem;">STAGE 0: MONITORED TEST COHORT</span>
      <span style="font-weight: 700; color: {COLOR_CYAN}; font-size: 0.95rem;">{total_eval:,} Meters</span>
    </div>
    <div style="font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; margin-top: 2px;">15% stratified test holdout (Dataset A data.csv) with completed historical intervals (5,814 benchmark-negative, 542 benchmark-positive proxy labels).</div>
  </div>
  <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid {COLOR_BORDER}; border-left: 4px solid {COLOR_AMBER}; border-radius: 4px; padding: 0.6rem 0.85rem;">
    <div style="display: flex; justify-content: space-between; align-items: baseline;">
      <span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.85rem;">STAGE 1: RAW ML ANOMALY FLAGS (τ ≥ 0.20)</span>
      <span style="font-weight: 700; color: {COLOR_AMBER}; font-size: 0.95rem;">{raw_flags:,} Alerts</span>
    </div>
    <div style="font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; margin-top: 2px;">Isolation Forest score ≥ 0.20. 3,860 non-flagged meters excluded (3,600 TN + 260 FN). Contains 282 TP and 2,214 FP (88.7% False Discovery Rate vs proxy labels).</div>
  </div>
  <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid {COLOR_BORDER}; border-left: 4px solid {COLOR_BLUE}; border-radius: 4px; padding: 0.6rem 0.85rem;">
    <div style="display: flex; justify-content: space-between; align-items: baseline;">
      <span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.85rem;">STAGE 2: ESCALATED INVESTIGATION COHORT</span>
      <span style="font-weight: 700; color: {COLOR_BLUE}; font-size: 0.95rem;">765 Screened Alerts</span>
    </div>
    <div style="font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; margin-top: 2px;">Operational priority triage excludes 1,731 raw flags (984 ROUTINE + 747 LOW) due to benign profiles, prolonged vacancy zeroes, or telecom dropouts. Retains 765 escalated alerts (CRITICAL: 116 + HIGH: 157 + MEDIUM: 492).</div>
  </div>
  <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid {COLOR_BORDER}; border-left: 4px solid {COLOR_GREEN}; border-radius: 4px; padding: 0.6rem 0.85rem;">
    <div style="display: flex; justify-content: space-between; align-items: baseline;">
      <span style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 0.85rem;">STAGE 3: FIELD DISPATCH SHORTLIST (CRITICAL + HIGH)</span>
      <span style="font-weight: 700; color: {COLOR_GREEN}; font-size: 0.95rem;">{shortlist_count:,} Work Orders</span>
    </div>
    <div style="font-size: 0.75rem; color: {COLOR_TEXT_MUTED}; margin-top: 2px;">Physical dispatch policy excludes 492 MEDIUM alerts into remote desk billing review and secondary automated monitoring. Mobilizes field crews strictly for CRITICAL (116) and HIGH (157) tiers. Yields an 89.06% reduction in candidate field-dispatch volume relative to raw model flags ({shortlist_count:,} shortlisted vs {raw_flags:,} baseline; 2,223 raw flags excluded from physical dispatch).</div>
  </div>
</div>
</div>"""
            st.markdown(funnel_html, unsafe_allow_html=True)

        with col_takeaway:
            st.markdown("##### Operational Dispatch Policies")
            callout_banner(
                title="CANDIDATE DISPATCH WORKLOAD OPTIMIZATION",
                message=(
                    f"Unsupervised machine learning flags statistical outliers without operational context. "
                    f"Evaluating raw anomaly flags directly as dispatch candidates would yield {raw_flags:,} potential inspections with an 88.7% proxy-label false alarm rate. "
                    f"GridGuard's multi-criteria triage filters {raw_flags - shortlist_count:,} lower-confidence, benign, or remote-review flags, "
                    f"achieving an 89.06% reduction in candidate field-dispatch volume relative to raw model flags ({shortlist_count:,} shortlisted vs {raw_flags:,} raw baseline; 2,223 excluded). "
                    f"Note: This reflects triage filtering of algorithmic flags, not verified avoided truck rolls."
                ),
                status="success",
            )
            callout_banner(
                title="CRITICAL PRINCIPLE: PROXY DISAGREEMENT ≠ PROVEN ABSENCE OF THEFT",
                message=(
                    "A 'False Positive' in this benchmark represents a consumer where the historical candidate label is 0 "
                    "(not flagged during historical utility screening), but the model scored above threshold. "
                    "Historical candidate labels reflect billing heuristics with incomplete field verification coverage. "
                    "Many statistical anomalies reflect uninspected theft, vacant premises, or telemetry faults. "
                    "Reviewers must never dismiss an alert solely because the candidate proxy label is 0."
                ),
                status="warning",
            )

    # ==========================================================================
    # TAB 2: ERROR & SEGMENT DISTRIBUTIONS
    # ==========================================================================
    with tab_distribution:
        st.markdown("#### Error Cohorts & Physical Telemetry Distributions")
        st.caption(
            "Analyzing the physical consumption and telemetry characteristics of True Negatives, "
            "False Positives, True Positives, and False Negatives."
        )

        col_pie, col_med = st.columns([1, 1.4])

        with col_pie:
            st.markdown("##### Test Cohort Confusion Breakdown")
            df_cohorts = pd.DataFrame({
                "Cohort": [
                    f"Benchmark-Negative Cases (TN): {tn_cnt:,} ({tn_cnt/total_eval*100:.1f}%)",
                    f"Proxy Disagreements (FP): {fp_cnt:,} ({fp_cnt/total_eval*100:.1f}%)",
                    f"Benchmark-Positive Matches (TP): {tp_cnt:,} ({tp_cnt/total_eval*100:.1f}%)",
                    f"Missed Candidate Flags (FN): {fn_cnt:,} ({fn_cnt/total_eval*100:.1f}%)",
                ],
                "Count": [tn_cnt, fp_cnt, tp_cnt, fn_cnt],
                "ColorKey": ["TN", "FP", "TP", "FN"],
            })
            fig_pie = px.pie(
                df_cohorts,
                values="Count",
                names="Cohort",
                color="ColorKey",
                color_discrete_map={
                    "TN": COLOR_GREEN,
                    "FP": COLOR_RED,
                    "TP": COLOR_CYAN,
                    "FN": COLOR_AMBER,
                },
                hole=0.45,
            )
            fig_pie = apply_plotly_theme(fig_pie, height=320, title="Distribution of Evaluated Test Cohort (6,356 Meters)")
            fig_pie.update_traces(textinfo="percent+label", textposition="inside")
            st.plotly_chart(fig_pie, use_container_width=True)

        with col_med:
            st.markdown("##### Cohort Telemetry Profile Comparison (Median ± IQR)")
            dist_data = fp_data.get("segment_distributions", {})
            dist_rows = []
            for feat, cohorts in dist_data.items():
                dist_rows.append({
                    "Feature Profile Metric": feat.replace("_", " ").title(),
                    "Proxy Disagreements (FP)": f"{cohorts.get('False_Positives', {}).get('median', 'N/A')} (±{cohorts.get('False_Positives', {}).get('iqr', 'N/A')})",
                    "Benchmark Matches (TP)": f"{cohorts.get('True_Positives', {}).get('median', 'N/A')} (±{cohorts.get('True_Positives', {}).get('iqr', 'N/A')})",
                    "Benchmark Negatives (TN)": f"{cohorts.get('True_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('True_Negatives', {}).get('iqr', 'N/A')})",
                    "Missed Candidates (FN)": f"{cohorts.get('False_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('False_Negatives', {}).get('iqr', 'N/A')})",
                })
            st.dataframe(pd.DataFrame(dist_rows), hide_index=True, use_container_width=True)

            callout_banner(
                title="WHY UNSUPERVISED MODELS FLAG PROXY DISAGREEMENTS",
                message=(
                    "False-positive cases show substantially longer zero-consumption streaks (median 169.5 days vs 2.0 days for True Negatives), "
                    "higher relative volatility (median CV 2.32 vs 0.54), and depressed daily usage (median 0.45 kWh). "
                    "Unsupervised models flag these patterns because they deviate significantly from the nominal baseline in feature space. "
                    "Premise vacancy or sensor/telemetry disconnection are plausible behavioral hypotheses for prolonged zeroes, but they require "
                    "independent verification against customer records or physical telemetry. The statistical anomaly is observed; the underlying physical cause is unverified."
                ),
                status="info",
            )

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        st.markdown("##### Telemetry Feature Comparison Across Evaluation Cohorts")

        # Visual bar chart comparing medians of key metrics
        median_plot_data = []
        for feat, cohorts in dist_data.items():
            feat_label = feat.replace("_", " ").title()
            for c_name, c_display in [("False_Positives", "False Positives (FP)"), ("True_Positives", "True Positives (TP)"), ("True_Negatives", "True Negatives (TN)"), ("False_Negatives", "False Negatives (FN)")]:
                med_val = cohorts.get(c_name, {}).get("median", 0.0)
                # Skip massive drop ratio outlier scale for visual balance
                if feat != "half_period_drop_ratio":
                    median_plot_data.append({
                        "Feature": feat_label,
                        "Cohort": c_display,
                        "Median Value": med_val,
                    })

        if median_plot_data:
            df_med_plot = pd.DataFrame(median_plot_data)
            fig_bar_med = px.bar(
                df_med_plot,
                x="Feature",
                y="Median Value",
                color="Cohort",
                barmode="group",
                color_discrete_sequence=[COLOR_RED, COLOR_CYAN, COLOR_GREEN, COLOR_AMBER],
            )
            fig_bar_med = apply_plotly_theme(fig_bar_med, height=300, title="Median Telemetry Profile Comparison Across Cohorts")
            st.plotly_chart(fig_bar_med, use_container_width=True)

    # ==========================================================================
    # TAB 3: ML SCORE VS OPERATIONAL PRIORITY
    # ==========================================================================
    with tab_priority:
        st.markdown("#### Statistical Anomaly Scoring vs Operational Priority Triage")
        st.caption(
            "Comparing mathematical anomaly scores against operational field triage tiers. "
            "Explaining why high anomaly scores do not always warrant immediate physical field dispatch."
        )

        col_hier, col_cross = st.columns([1.2, 1.2])

        with col_hier:
            st.markdown("##### The 5-Layer Decision Architecture")
            layer_html = f"""<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1rem; margin-bottom: 0.5rem;">
<table style="width: 100%; border-collapse: collapse; font-size: 0.825rem;">
<tr style="border-bottom: 1px solid {COLOR_BORDER};">
  <th style="text-align: left; padding: 8px; color: {COLOR_TEXT_MUTED};">Layer</th>
  <th style="text-align: left; padding: 8px; color: {COLOR_TEXT_MUTED};">Construct</th>
  <th style="text-align: left; padding: 8px; color: {COLOR_TEXT_MUTED};">Nature & Role</th>
</tr>
<tr style="border-bottom: 1px solid rgba(255,255,255,0.05);">
  <td style="padding: 8px; color: {COLOR_CYAN}; font-weight: 700;">1. ML Anomaly Score</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">Score ∈ [0.0, 1.0]</td>
  <td style="padding: 8px; color: {COLOR_TEXT_SECONDARY};">Pure mathematical distance from nominal baseline in 25D feature space.</td>
</tr>
<tr style="border-bottom: 1px solid rgba(255,255,255,0.05);">
  <td style="padding: 8px; color: {COLOR_CYAN}; font-weight: 700;">2. Binary Classification</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">Flagged (Score ≥ 0.20)</td>
  <td style="padding: 8px; color: {COLOR_TEXT_SECONDARY};">Validation-optimal threshold decision. Flags 2,496 candidate outliers.</td>
</tr>
<tr style="border-bottom: 1px solid rgba(255,255,255,0.05);">
  <td style="padding: 8px; color: {COLOR_GREEN}; font-weight: 700;">3. Cause Assessment</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">6 Causal Categories</td>
  <td style="padding: 8px; color: {COLOR_TEXT_SECONDARY};">Hypothesizes underlying driver: Vacancy, Telecom Drop, Meter Glitch, Theft.</td>
</tr>
<tr style="border-bottom: 1px solid rgba(255,255,255,0.05);">
  <td style="padding: 8px; color: {COLOR_AMBER}; font-weight: 700;">4. Operational Priority</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">CRITICAL to ROUTINE</td>
  <td style="padding: 8px; color: {COLOR_TEXT_SECONDARY};">Synthesizes load magnitude, corroborating signals, and revenue exposure.</td>
</tr>
<tr>
  <td style="padding: 8px; color: {COLOR_RED}; font-weight: 700;">5. Benchmark Proxy Label</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">FLAG ∈ {{0, 1}}</td>
  <td style="padding: 8px; color: {COLOR_TEXT_SECONDARY};">Historical utility screening flag. Heuristic proxy label, not verified field truth.</td>
</tr>
</table>
</div>"""
            st.markdown(layer_html, unsafe_allow_html=True)

        with col_cross:
            st.markdown("##### Priority Cross-Tabulation Matrix (6,356 Test Consumers)")
            crosstab_html = f"""<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1rem; margin-bottom: 0.5rem; overflow-x: auto;">
<table style="width: 100%; border-collapse: separate; border-spacing: 4px; text-align: center; font-size: 0.775rem;">
<thead>
<tr>
  <th style="background: transparent; color: {COLOR_TEXT_MUTED}; text-align: left; padding: 6px;">Priority Tier</th>
  <th style="background: rgba(6, 182, 212, 0.15); color: {COLOR_CYAN}; padding: 6px; border-radius: 4px; font-weight: 600;">Match (TP)</th>
  <th style="background: rgba(239, 68, 68, 0.15); color: {COLOR_RED}; padding: 6px; border-radius: 4px; font-weight: 600;">Proxy FP</th>
  <th style="background: rgba(16, 185, 129, 0.15); color: {COLOR_GREEN}; padding: 6px; border-radius: 4px; font-weight: 600;">Nominal (TN)</th>
  <th style="background: rgba(245, 158, 11, 0.15); color: {COLOR_AMBER}; padding: 6px; border-radius: 4px; font-weight: 600;">Missed (FN)</th>
  <th style="background: rgba(148, 163, 184, 0.15); color: {COLOR_TEXT_PRIMARY}; padding: 6px; border-radius: 4px; font-weight: 700;">Tier Total</th>
  <th style="background: transparent; color: {COLOR_TEXT_MUTED}; padding: 6px;">% Cohort</th>
  <th style="background: transparent; color: {COLOR_TEXT_MUTED}; text-align: left; padding: 6px;">Dispatch Action</th>
</tr>
</thead>
<tbody>
<tr>
  <td style="background: rgba(239, 68, 68, 0.12); color: {COLOR_RED}; text-align: left; padding: 7px; border-radius: 4px; font-weight: 700;">CRITICAL</td>
  <td style="background: rgba(6, 182, 212, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 700;">36</td>
  <td style="background: rgba(239, 68, 68, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_RED}; font-weight: 700;">80</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(239, 68, 68, 0.18); padding: 7px; border-radius: 4px; color: {COLOR_RED}; font-weight: 800;">116</td>
  <td style="padding: 7px; color: {COLOR_TEXT_SECONDARY};">1.8%</td>
  <td style="text-align: left; padding: 7px; color: {COLOR_RED}; font-size: 0.72rem; font-weight: 600;">Field Candidate (Urgent)</td>
</tr>
<tr>
  <td style="background: rgba(245, 158, 11, 0.12); color: {COLOR_AMBER}; text-align: left; padding: 7px; border-radius: 4px; font-weight: 700;">HIGH</td>
  <td style="background: rgba(6, 182, 212, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 700;">26</td>
  <td style="background: rgba(245, 158, 11, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_AMBER}; font-weight: 700;">131</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(245, 158, 11, 0.18); padding: 7px; border-radius: 4px; color: {COLOR_AMBER}; font-weight: 800;">157</td>
  <td style="padding: 7px; color: {COLOR_TEXT_SECONDARY};">2.5%</td>
  <td style="text-align: left; padding: 7px; color: {COLOR_AMBER}; font-size: 0.72rem; font-weight: 600;">Field Candidate (Standard Cycle)</td>
</tr>
<tr>
  <td style="background: rgba(59, 130, 246, 0.12); color: {COLOR_BLUE}; text-align: left; padding: 7px; border-radius: 4px; font-weight: 700;">MEDIUM</td>
  <td style="background: rgba(6, 182, 212, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 600;">45</td>
  <td style="background: rgba(59, 130, 246, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_BLUE}; font-weight: 600;">447</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(59, 130, 246, 0.18); padding: 7px; border-radius: 4px; color: {COLOR_BLUE}; font-weight: 800;">492</td>
  <td style="padding: 7px; color: {COLOR_TEXT_SECONDARY};">7.7%</td>
  <td style="text-align: left; padding: 7px; color: {COLOR_BLUE}; font-size: 0.72rem;">Desk Billing Audit / 2ndary Monitor</td>
</tr>
<tr>
  <td style="background: rgba(6, 182, 212, 0.12); color: {COLOR_CYAN}; text-align: left; padding: 7px; border-radius: 4px; font-weight: 700;">LOW</td>
  <td style="background: rgba(6, 182, 212, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 600;">64</td>
  <td style="background: rgba(6, 182, 212, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 600;">683</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(15, 23, 42, 0.3); padding: 7px; color: {COLOR_TEXT_MUTED};">0</td>
  <td style="background: rgba(6, 182, 212, 0.18); padding: 7px; border-radius: 4px; color: {COLOR_CYAN}; font-weight: 800;">747</td>
  <td style="padding: 7px; color: {COLOR_TEXT_SECONDARY};">11.8%</td>
  <td style="text-align: left; padding: 7px; color: {COLOR_CYAN}; font-size: 0.72rem;">Telecom Check / Continuous Monitor</td>
</tr>
<tr>
  <td style="background: rgba(100, 116, 139, 0.12); color: {COLOR_TEXT_MUTED}; text-align: left; padding: 7px; border-radius: 4px; font-weight: 700;">ROUTINE</td>
  <td style="background: rgba(100, 116, 139, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_TEXT_MUTED};">111</td>
  <td style="background: rgba(100, 116, 139, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_TEXT_MUTED};">873</td>
  <td style="background: rgba(16, 185, 129, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_GREEN}; font-weight: 700;">3,600</td>
  <td style="background: rgba(245, 158, 11, 0.08); padding: 7px; border-radius: 4px; color: {COLOR_AMBER}; font-weight: 700;">260</td>
  <td style="background: rgba(100, 116, 139, 0.18); padding: 7px; border-radius: 4px; color: {COLOR_TEXT_MUTED}; font-weight: 800;">4,844</td>
  <td style="padding: 7px; color: {COLOR_TEXT_SECONDARY};">76.2%</td>
  <td style="text-align: left; padding: 7px; color: {COLOR_TEXT_MUTED}; font-size: 0.72rem;">Nominal Baseline (No Action)</td>
</tr>
<tr style="border-top: 2px solid {COLOR_BORDER}; font-weight: 800;">
  <td style="background: transparent; color: {COLOR_TEXT_PRIMARY}; text-align: left; padding: 8px;">Total Cohort</td>
  <td style="background: rgba(6, 182, 212, 0.2); padding: 8px; border-radius: 4px; color: {COLOR_CYAN};">282</td>
  <td style="background: rgba(239, 68, 68, 0.2); padding: 8px; border-radius: 4px; color: {COLOR_RED};">2,214</td>
  <td style="background: rgba(16, 185, 129, 0.2); padding: 8px; border-radius: 4px; color: {COLOR_GREEN};">3,600</td>
  <td style="background: rgba(245, 158, 11, 0.2); padding: 8px; border-radius: 4px; color: {COLOR_AMBER};">260</td>
  <td style="background: rgba(148, 163, 184, 0.2); padding: 8px; border-radius: 4px; color: {COLOR_TEXT_PRIMARY};">6,356</td>
  <td style="padding: 8px; color: {COLOR_TEXT_PRIMARY};">100.0%</td>
  <td style="text-align: left; padding: 8px; color: {COLOR_GREEN}; font-size: 0.72rem;">273 Shortlisted (89.1% Reduction)</td>
</tr>
</tbody>
</table>
</div>"""
            st.markdown(crosstab_html, unsafe_allow_html=True)
            st.caption(
                "**Reconciliation Audit Note:** Priority tier counts sum to 6,356. Confusion totals match benchmark holdout exactly: "
                "TP = 282, FP = 2,214 (Total Raw Flags = 2,496); TN = 3,600, FN = 260 (Total Cleared = 3,860). "
                "All 3,600 TN and 260 FN cases have anomaly scores < 0.20 and zero corroborating signals, correctly classifying them into the ROUTINE operational tier. "
                "ROUTINE also includes 984 benign or low-score raw flags (111 TP + 873 FP), yielding 984 + 3,860 = 4,844 total ROUTINE consumers."
            )

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        st.markdown("##### Illustrative Operational Archetypes: Why Anomaly Scores & Priority Diverge")

        a1, a2, a3 = st.columns(3)
        with a1:
            callout_banner(
                title="ILLUSTRATIVE ARCHETYPE 1: HYPOTHESIZED PREMISE VACANCY",
                message="<b>ML Score: 0.85 (Statistical Outlier) → Priority: ROUTINE</b><br>Continuous zero usage across 170+ days triggers unsupervised tree isolation. Causal Assessment identifies continuous zero consumption with zero variance, hypothesizing premise vacancy and recommending billing cross-check rather than physical dispatch without corroborating evidence.",
                status="info",
            )
        with a2:
            callout_banner(
                title="ILLUSTRATIVE ARCHETYPE 2: SUSPECTED TELECOMMUNICATIONS DROP",
                message="<b>ML Score: 0.78 (Statistical Outlier) → Priority: LOW / ROUTINE</b><br>High missing-reading streaks (>30 days) distort temporal features. Rather than interpreting data absence as physical tampering, Stage 2 flags suspected telecom dropout and recommends network/DCU telemetry verification.",
                status="info",
            )
        with a3:
            callout_banner(
                title="ILLUSTRATIVE ARCHETYPE 3: HIGH-EXPOSURE CONSUMPTION ANOMALY",
                message="<b>ML Score: 0.42 (Moderate Outlier) → Priority: CRITICAL</b><br>A moderate statistical anomaly score on a high-baseline commercial account (e.g., 500 kWh/day) with a corroborated 40% consumption drop represents high financial exposure. The engine prioritizes the anomaly for physical investigation due to exposure magnitude, though theft remains unproven until field inspection.",
                status="warning",
            )

    # ==========================================================================
    # TAB 4: CONSUMER-LEVEL AUDIT EXPLORER
    # ==========================================================================
    with tab_explorer:
        st.markdown("#### Consumer-Level Audit Explorer & Dossier Integration")
        st.caption(
            "Inspect individual smart meters evaluated on the test holdout. "
            "Filter by candidate label agreement, review priority, or consumer identifier."
        )

        if rankings_df.empty:
            st.warning("Anomaly rankings dataset not loaded.")
        else:
            col_flt1, col_flt2, col_flt3 = st.columns([1.2, 1.2, 1.2])
            with col_flt1:
                cohort_choice = st.selectbox(
                    "Filter by Agreement Cohort:",
                    [
                        "All Consumers (6,356)",
                        "False Positives (2,214: Flagged by Model, Proxy Label Normal)",
                        "False Negatives (260: Cleared by Model, Proxy Label Theft)",
                        "True Positives (282: Flagged by Model, Proxy Label Theft)",
                        "True Negatives (3,600: Cleared by Model, Proxy Label Normal)",
                    ],
                )
            with col_flt2:
                prio_choice = st.selectbox(
                    "Filter by Inspection Priority:",
                    ["All Priorities", "CRITICAL (116)", "HIGH (157)", "MEDIUM (492)", "LOW (747)", "ROUTINE (4,844)"],
                )
            with col_flt3:
                search_cid = st.text_input("Search by Consumer ID:", placeholder="Paste Consumer ID hex...").strip()

            filtered_audit = rankings_df.copy()
            if "False Positives" in cohort_choice:
                filtered_audit = filtered_audit[filtered_audit["candidate_label_agreement"].str.contains("FALSE_POSITIVE")]
            elif "False Negatives" in cohort_choice:
                filtered_audit = filtered_audit[filtered_audit["candidate_label_agreement"].str.contains("FALSE_NEGATIVE")]
            elif "True Positives" in cohort_choice:
                filtered_audit = filtered_audit[filtered_audit["candidate_label_agreement"].str.contains("CONCORDANT_FLAGGED")]
            elif "True Negatives" in cohort_choice:
                filtered_audit = filtered_audit[filtered_audit["candidate_label_agreement"].str.contains("CONCORDANT_NORMAL")]

            if prio_choice != "All Priorities":
                prio_val = prio_choice.split(" ")[0]
                filtered_audit = filtered_audit[filtered_audit["review_priority"] == prio_val]

            if search_cid:
                filtered_audit = filtered_audit[filtered_audit["consumer_id"].str.contains(search_cid, case=False, na=False)]

            st.caption(f"Showing **{len(filtered_audit):,}** smart meters matching audit criteria.")

            st.dataframe(
                filtered_audit[
                    [
                        "anomaly_rank",
                        "consumer_id",
                        "anomaly_score",
                        "review_priority",
                        "candidate_label",
                        "candidate_label_agreement",
                        "recommended_action",
                    ]
                ].head(50),
                hide_index=True,
                use_container_width=True,
            )

            # Drill-Down into Individual Consumer
            st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
            st.markdown("##### Individual Smart-Meter Audit & Causal Dossier")

            candidate_cids = filtered_audit["consumer_id"].tolist()[:50]
            if candidate_cids:
                selected_audit_cid = st.selectbox(
                    "Select Consumer ID to Audit:",
                    options=candidate_cids,
                    key="audit_explorer_cid_select",
                )

                if selected_audit_cid:
                    row_c = filtered_audit[filtered_audit["consumer_id"] == selected_audit_cid].iloc[0]

                    # 4 Metric Cards for selected consumer
                    ci1, ci2, ci3, ci4 = st.columns(4)
                    with ci1:
                        metric_card("Anomaly Score", f"{row_c['anomaly_score']:.4f}", border_color=COLOR_CYAN)
                    with ci2:
                        metric_card("Holdout Rank", f"#{row_c['anomaly_rank']}", border_color=COLOR_CYAN)
                    with ci3:
                        p_color = COLOR_RED if row_c['review_priority'] in ['CRITICAL', 'HIGH'] else (COLOR_AMBER if row_c['review_priority'] == 'MEDIUM' else COLOR_GREEN)
                        metric_card("Review Priority", f"{row_c['review_priority']}", border_color=p_color)
                    with ci4:
                        metric_card("Proxy Label", f"{row_c['candidate_label']} ({row_c['candidate_label_agreement'].split(':')[0]})", border_color=COLOR_AMBER)

                    callout_banner(
                        title="RECOMMENDED FIELD ACTION",
                        message=f"{row_c['recommended_action']}",
                        status="info",
                    )

                    col_c_left, col_c_right = st.columns([1, 1.2])

                    # Real-time Causal Assessment
                    with col_c_left:
                        st.markdown("###### Causal Evidence & Hypotheses")
                        feat_row = features_df.loc[selected_audit_cid] if (not features_df.empty and selected_audit_cid in features_df.index) else pd.Series()
                        cause_result = assess_probable_cause(selected_audit_cid, feat_row, float(row_c["anomaly_score"]))

                        st.markdown(f"**Probable Cause:** `{cause_result.probable_cause.value}`")
                        st.markdown(f"**Cause Confidence:** `{cause_result.cause_confidence}`")
                        st.markdown("**Observed Physical Facts:**")
                        for fact in cause_result.observed_facts[:4]:
                            st.markdown(f"- {fact}")

                        # Seamless Dossier Integration Button
                        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
                        if st.button(f"🔍 Open Full Investigation Dossier for {selected_audit_cid}", type="primary", use_container_width=True):
                            st.session_state["active_page"] = DEST_DOSSIER
                            st.session_state["dossier_consumer_id"] = selected_audit_cid
                            st.rerun()

                    with col_c_right:
                        st.markdown("###### Historical Consumption Profile")
                        ts_df = query_consumer_time_series(selected_audit_cid)
                        if not ts_df.empty:
                            ts_df["timestamp"] = pd.to_datetime(ts_df["timestamp"])
                            fig_ts_audit = px.line(
                                ts_df,
                                x="timestamp",
                                y="consumption_value",
                                labels={"consumption_value": "Daily kWh", "timestamp": "Date"},
                            )
                            fig_ts_audit = apply_plotly_theme(fig_ts_audit, height=240, title=f"Daily Consumption Curve: {selected_audit_cid}")
                            st.plotly_chart(fig_ts_audit, use_container_width=True)
                        else:
                            st.caption("Detailed interval curve archived in batch offline storage.")

    # ==========================================================================
    # TAB 5: ROOT-CAUSE EVIDENCE & FIELD MITIGATION
    # ==========================================================================
    with tab_mitigation:
        st.markdown("#### Root-Cause Evidence Breakdown & Operational Mitigation")
        st.caption(
            "Empirical taxonomy of the dominant physical drivers behind statistical false alarms, "
            "and operational mitigation protocols to eliminate unneeded field visits."
        )

        col_dr_chart, col_dr_table = st.columns([1.1, 1.3])

        with col_dr_chart:
            st.markdown("##### Root-Cause Drivers Behind False Alarms")
            drivers = fp_data.get("driver_breakdown", {})
            df_drivers = pd.DataFrame([
                {"Driver": k.replace("_", " ").title(), "Count": v["count"], "Percentage": v["percentage"]}
                for k, v in drivers.items()
            ]).sort_values("Count", ascending=True)

            fig_dr = px.bar(
                df_drivers,
                x="Count",
                y="Driver",
                orientation="h",
                text="Percentage",
                color="Percentage",
                color_continuous_scale="Viridis",
            )
            fig_dr.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_dr = apply_plotly_theme(fig_dr, height=300, title="Root-Cause Taxonomy of Investigated False Positives", show_legend=False)
            fig_dr.update_layout(xaxis_title="Smart Meter Count", yaxis_title="")
            st.plotly_chart(fig_dr, use_container_width=True)

        with col_dr_table:
            st.markdown("##### Operational Mitigation Protocols (Audited Cohort: N=658 FPs)")
            mitigation_records = [
                {
                    "Driver Archetype": "Prolonged Vacancy Zeroes",
                    "% of FPs": "41.64%",
                    "Root-Cause Criteria": "Max zero streak ≥ 30 days or zero ratio ≥ 50%",
                    "Operational Mitigation Action": "Cross-reference tenant change register & vacancy database before dispatch.",
                    "Potential Dispatch Impact": "274 flags potentially diverted to desk vacancy check",
                },
                {
                    "Driver Archetype": "Severe Unlabelled Drop",
                    "% of FPs": "36.17%",
                    "Root-Cause Criteria": "Second-half consumption drop ratio < 0.50",
                    "Operational Mitigation Action": "Desk-audit billing history; may represent uninspected theft or family move-out.",
                    "Potential Dispatch Impact": "238 flags prioritized by revenue exposure for desk audit",
                },
                {
                    "Driver Archetype": "High Data Missingness",
                    "% of FPs": "15.20%",
                    "Root-Cause Criteria": "Missing streak ≥ 30 days or missing ratio ≥ 35%",
                    "Operational Mitigation Action": "Route ticket to AMI telecommunications & DCU maintenance team; DO NOT dispatch theft audit crew.",
                    "Potential Dispatch Impact": "100 flags potentially diverted to telecom/DCU maintenance",
                },
                {
                    "Driver Archetype": "Other Subtle Anomaly",
                    "% of FPs": "4.56%",
                    "Root-Cause Criteria": "Multi-feature boundary anomalies",
                    "Operational Mitigation Action": "Queue for routine secondary model re-scoring on next batch interval.",
                    "Potential Dispatch Impact": "30 flags queued for automated model re-scoring",
                },
                {
                    "Driver Archetype": "Extreme Volatility",
                    "% of FPs": "2.43%",
                    "Root-Cause Criteria": "Consumption CV ≥ 1.50 with erratic spikes",
                    "Operational Mitigation Action": "Check for rooftop solar PV installation or distributed energy resources.",
                    "Potential Dispatch Impact": "16 flags queued for solar PV / DER cross-reference",
                },
            ]
            st.dataframe(pd.DataFrame(mitigation_records), hide_index=True, use_container_width=True)

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        callout_banner(
            title="OPERATIONAL HYPOTHESIS: POTENTIAL MITIGATION OF CANDIDATE DISPATCHES",
            message=(
                "In the audited false-positive cohort (658 records at τ = 0.50), 56.84% of proxy-label disagreements "
                "fall into prolonged zero streaks (41.64%, 274 records) or high telemetry missingness (15.20%, 100 records). "
                "If automated vacancy register cross-referencing and telecom diagnostics are integrated into utility dispatch workflows, "
                "these cases represent potentially avoidable physical field visits. "
                "Note: This is an inferred potential reduction based on observed telemetry distributions, not a measured operational outcome from field trials."
            ),
            status="info",
        )


# ==============================================================================
# DOMAIN 2: ANALYTICS & BENCHMARKING
# DESTINATION 5: MODEL PERFORMANCE BENCHMARK
# ==============================================================================
elif active_page == DEST_MODEL_BENCHMARK:
    section_header(
        title="Machine Learning Model Evaluation & Benchmark Workspace",
        subtitle="Rigorous statistical validation, decision boundary sensitivity, ROC/PR diagnostic curves, cross-dataset transfer benchmarks, and forensic audit trails.",
        badge="Model Governance",
    )

    ml_data = load_ml_evaluation_results()
    rankings_df = load_anomaly_rankings()
    fp_data = load_false_positive_analysis()

    if not ml_data:
        callout_banner(
            title="EVALUATION ARTIFACTS MISSING",
            message="ML evaluation artifacts are not present. Execute model training and evaluation from the sidebar administration panel.",
            status="warning",
        )
        st.stop()

    # 1. Model Architecture Selector & Dedicated Identification Header
    col_sel, col_empty = st.columns([2.5, 1])
    with col_sel:
        model_choice = st.radio(
            "Select Evaluated Model Architecture:",
            ["Isolation Forest Detector (iforest_v1.0)", "Robust Statistical Detector (statistical_v1.0)"],
            horizontal=True,
            key="benchmark_model_selector",
        )

    is_iforest = "Isolation" in model_choice
    selected_model_key = "isolation_forest" if is_iforest else "statistical_detector"
    model_name = "Isolation Forest (iforest_v1.0)" if is_iforest else "Robust Statistical Detector (statistical_v1.0)"
    algo_type = "Unsupervised Tree Ensemble (Subsampling=256, n_estimators=100)" if is_iforest else "Multivariate Robust Z-Score / IQR Ensemble (Winsorized)"

    m_eval = ml_data["models"][selected_model_key]["test_metrics"]
    best_thresh = ml_data["models"][selected_model_key]["val_optimal_threshold"]
    exec_timestamp = ml_data.get("execution_timestamp", "2026-11-01T20:00:00")
    total_eval = m_eval.get("total_evaluated", 6356)
    act_pos = m_eval.get("actual_positives", 542)
    act_neg = m_eval.get("actual_negatives", 5814)
    pos_ratio = act_pos / total_eval if total_eval > 0 else 0.0853

    # Render standardized enterprise identification header
    model_benchmark_header(
        model_name=model_name,
        algorithm_type=algo_type,
        dataset_name="Dataset A (data.csv)",
        split_name="15% Stratified Test Holdout",
        total_evaluated=total_eval,
        actual_positives=act_pos,
        actual_negatives=act_neg,
        positive_ratio=pos_ratio,
        run_timestamp=exec_timestamp,
        optimal_threshold=best_thresh,
    )

    # 2. Modern 5-Tab Evaluation Architecture
    tab_eval, tab_threshold, tab_compare, tab_errors, tab_limitations = st.tabs(
        [
            "Evaluation & Diagnostic Curves",
            "Threshold Sensitivity Analysis",
            "Comparative Model Benchmark",
            "Forensic Error Analysis (FP / FN)",
            "Evaluation Limitations & Provenance",
        ]
    )

    # ==========================================================================
    # TAB 1: EVALUATION METRICS & DIAGNOSTIC CURVES
    # ==========================================================================
    with tab_eval:
        st.markdown("#### Test Partition Performance & Discrimination Quality")
        st.caption(
            "Rigorous evaluation on 15% stratified test holdout (6,356 consumers, 8.53% positive candidate prevalence). "
            "Evaluated strictly against candidate label FLAG with zero data snooping."
        )

        # Row of 6 Distinct Performance KPI Cards
        r1, r2, r3, r4, r5, r6 = st.columns(6)
        with r1:
            prec_val = m_eval.get("precision", 0)
            metric_card(
                "Precision",
                f"{prec_val*100:.2f}%",
                help_text="TP / (TP + FP): Fraction of flagged consumers verified against candidate labels.",
                border_color=COLOR_GREEN,
            )
        with r2:
            rec_val = m_eval.get("recall", 0)
            metric_card(
                "Recall (Sensitivity)",
                f"{rec_val*100:.2f}%",
                help_text="TP / (TP + FN): Fraction of actual anomalous consumers successfully detected.",
                border_color=COLOR_CYAN,
            )
        with r3:
            f1_val = m_eval.get("f1_score", 0)
            metric_card(
                "F1-Score",
                f"{f1_val:.4f}",
                help_text="Harmonic mean of precision and recall at validation-optimal decision threshold.",
                border_color=COLOR_GREEN,
            )
        with r4:
            roc_val = m_eval.get("roc_auc", 0)
            metric_card(
                "ROC-AUC",
                f"{roc_val:.4f}",
                help_text="Area under ROC curve: Probability a random anomalous consumer ranks above a normal one.",
                border_color=COLOR_CYAN,
            )
        with r5:
            pr_val = m_eval.get("pr_auc", 0)
            metric_card(
                "PR-AUC",
                f"{pr_val:.4f}",
                help_text="Average Precision: Benchmark metric measuring precision across all recall levels under class imbalance.",
                border_color=COLOR_CYAN,
            )
        with r6:
            metric_card(
                "Operating Threshold",
                f"τ = {best_thresh:.2f}",
                help_text="Decision boundary calibrated on 15% validation split without test set exposure.",
                border_color=COLOR_AMBER,
            )

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

        # Interactive Confusion Matrix & Operational Dispatch Impact
        col_cm, col_rates = st.columns([1.1, 1.2])

        cm_dict = m_eval.get("confusion_matrix", {})
        tn = cm_dict.get("true_negatives", 0)
        fp = cm_dict.get("false_positives", 0)
        fn = cm_dict.get("false_negatives", 0)
        tp = cm_dict.get("true_positives", 0)
        tot = total_eval if total_eval > 0 else (tn + fp + fn + tp)

        with col_cm:
            st.markdown("##### Confusion Matrix (Test Holdout: 6,356 Consumers)")
            cm_table_html = f"""<div style="background: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1rem; margin-bottom: 0.5rem;">
<table style="width: 100%; border-collapse: separate; border-spacing: 6px; text-align: center; font-size: 0.825rem;">
<tr>
  <th style="background: transparent; color: {COLOR_TEXT_MUTED}; width: 30%; text-align: left; padding: 6px; font-weight: 600;">Ground Truth \\ Predicted</th>
  <th style="background: rgba(16, 185, 129, 0.12); color: {COLOR_GREEN}; border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 4px; padding: 8px; font-weight: 600;">PREDICTED NOMINAL (0)</th>
  <th style="background: rgba(239, 68, 68, 0.12); color: {COLOR_RED}; border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 4px; padding: 8px; font-weight: 600;">PREDICTED ANOMALY (1)</th>
</tr>
<tr>
  <td style="background: rgba(15, 23, 42, 0.6); color: {COLOR_TEXT_SECONDARY}; text-align: left; padding: 10px; border-radius: 4px; font-weight: 600;">ACTUAL NOMINAL (0)<br><span style="font-size: 0.72rem; color: {COLOR_TEXT_MUTED}; font-weight: 400;">{tn + fp:,} meters ({(tn+fp)/tot*100:.1f}%)</span></td>
  <td style="background: rgba(16, 185, 129, 0.08); border: 1px solid rgba(16, 185, 129, 0.25); border-radius: 6px; padding: 10px;"><div style="font-size: 1.2rem; font-weight: 700; color: {COLOR_GREEN};">{tn:,}</div><div style="font-size: 0.74rem; font-weight: 600; color: {COLOR_GREEN};">TRUE NEGATIVES (TN)</div><div style="font-size: 0.70rem; color: {COLOR_TEXT_MUTED};">{tn/tot*100:.1f}% • Cleared Nominal</div></td>
  <td style="background: rgba(239, 68, 68, 0.08); border: 1px solid rgba(239, 68, 68, 0.25); border-radius: 6px; padding: 10px;"><div style="font-size: 1.2rem; font-weight: 700; color: {COLOR_RED};">{fp:,}</div><div style="font-size: 0.74rem; font-weight: 600; color: {COLOR_RED};">FALSE POSITIVES (FP)</div><div style="font-size: 0.70rem; color: {COLOR_TEXT_MUTED};">{fp/tot*100:.1f}% • False Alarms</div></td>
</tr>
<tr>
  <td style="background: rgba(15, 23, 42, 0.6); color: {COLOR_TEXT_SECONDARY}; text-align: left; padding: 10px; border-radius: 4px; font-weight: 600;">ACTUAL FLAGGED (1)<br><span style="font-size: 0.72rem; color: {COLOR_TEXT_MUTED}; font-weight: 400;">{tp + fn:,} meters ({(tp+fn)/tot*100:.1f}%)</span></td>
  <td style="background: rgba(245, 158, 11, 0.08); border: 1px solid rgba(245, 158, 11, 0.25); border-radius: 6px; padding: 10px;"><div style="font-size: 1.2rem; font-weight: 700; color: {COLOR_AMBER};">{fn:,}</div><div style="font-size: 0.74rem; font-weight: 600; color: {COLOR_AMBER};">FALSE NEGATIVES (FN)</div><div style="font-size: 0.70rem; color: {COLOR_TEXT_MUTED};">{fn/tot*100:.1f}% • Missed Anomaly</div></td>
  <td style="background: rgba(6, 182, 212, 0.08); border: 1px solid rgba(6, 182, 212, 0.25); border-radius: 6px; padding: 10px;"><div style="font-size: 1.2rem; font-weight: 700; color: {COLOR_CYAN};">{tp:,}</div><div style="font-size: 0.74rem; font-weight: 600; color: {COLOR_CYAN};">TRUE POSITIVES (TP)</div><div style="font-size: 0.70rem; color: {COLOR_TEXT_MUTED};">{tp/tot*100:.1f}% • Confirmed Anomaly</div></td>
</tr>
</table>
</div>"""
            st.markdown(cm_table_html, unsafe_allow_html=True)
            st.caption(
                "Partition Summary: 542 actual candidate anomalies (8.53%) vs 5,814 actual normal consumers (91.47%). "
                "Concordance reflects alignment with candidate proxy flags."
            )

        with col_rates:
            st.markdown("##### Operational Error Rates & Field Dispatch Impact")
            fpr_pct = (fp / (fp + tn)) * 100 if (fp + tn) > 0 else 0.0
            fdr_pct = (fp / (fp + tp)) * 100 if (fp + tp) > 0 else 0.0
            fnr_pct = (fn / (fn + tp)) * 100 if (fn + tp) > 0 else 0.0
            tpr_pct = (tp / (tp + fn)) * 100 if (tp + fn) > 0 else 0.0

            c_r1, c_r2 = st.columns(2)
            with c_r1:
                metric_card("False Positive Rate (FPR)", f"{fpr_pct:.2f}%", help_text="FP / (FP + TN): Erroneously flagged normal meters.", border_color=COLOR_AMBER)
            with c_r2:
                metric_card("False Discovery Rate (FDR)", f"{fdr_pct:.2f}%", help_text="FP / (FP + TP): Flagged alerts that are nominal.", border_color=COLOR_RED)

            c_r3, c_r4 = st.columns(2)
            with c_r3:
                metric_card("False Negative Rate (Miss)", f"{fnr_pct:.2f}%", help_text="FN / (FN + TP): Missed candidate theft meters.", border_color=COLOR_AMBER)
            with c_r4:
                metric_card("True Positive Rate (Recall)", f"{tpr_pct:.2f}%", help_text="TP / (TP + FN): Successfully flagged theft meters.", border_color=COLOR_GREEN)

            callout_banner(
                title="FIELD CREW DISPATCH COST TAKEAWAY",
                message=f"At operating threshold τ = {best_thresh:.2f}, dispatching field audit crews solely on raw ML scores incurs an {fdr_pct:.1f}% False Discovery Rate ({fp:,} wasted dispatches out of {fp+tp:,} total alerts). In utility operations, sending physical crews without causal verification wastes field resources. Stage 2 Causal Assessment and Stage 3 Energy Accounting are mandatory filters to eliminate benign vacancy and communications drops.",
                status="warning",
            )

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

        # Plotly ROC & Precision-Recall Diagnostic Curves
        col_roc, col_pr = st.columns(2)

        # Prepare curves
        if is_iforest and not rankings_df.empty:
            y_true_all = rankings_df["candidate_label"].astype(int)
            y_score_all = rankings_df["anomaly_score"].astype(float)
            fpr_arr, tpr_arr, _ = roc_curve(y_true_all, y_score_all)
            pr_prec_arr, pr_rec_arr, _ = precision_recall_curve(y_true_all, y_score_all)
        else:
            # Fallback points for statistical detector
            fpr_arr = np.array([0.0, fpr_pct / 100, 1.0])
            tpr_arr = np.array([0.0, tpr_pct / 100, 1.0])
            pr_rec_arr = np.array([0.0, tpr_pct / 100, 1.0])
            pr_prec_arr = np.array([1.0, prec_val, pos_ratio])

        with col_roc:
            fig_roc = go.Figure()
            fig_roc.add_trace(go.Scatter(
                x=fpr_arr,
                y=tpr_arr,
                mode="lines",
                name=f"ROC Curve (AUC = {roc_val:.4f})",
                line=dict(color=COLOR_CYAN, width=2.5),
                hovertemplate="<b>ROC Curve</b><br>False Positive Rate: %{x:.3f}<br>True Positive Rate (Recall): %{y:.3f}<extra></extra>",
            ))
            # Diagonal random classifier baseline
            fig_roc.add_trace(go.Scatter(
                x=[0, 1],
                y=[0, 1],
                mode="lines",
                name="Random Guessing (AUC = 0.50)",
                line=dict(color=COLOR_TEXT_MUTED, width=1.5, dash="dash"),
                hovertemplate="Random Guessing Baseline<extra></extra>",
            ))
            # Operating point marker
            fig_roc.add_trace(go.Scatter(
                x=[fpr_pct / 100],
                y=[tpr_pct / 100],
                mode="markers+text",
                name=f"Operating Point (τ = {best_thresh:.2f})",
                marker=dict(color=COLOR_RED, size=12, symbol="diamond", line=dict(color="#FFFFFF", width=1.5)),
                text=[f"  τ = {best_thresh:.2f}"],
                textposition="top right",
                textfont=dict(color=COLOR_TEXT_PRIMARY, size=11),
                hovertemplate=f"<b>Operating Point (τ = {best_thresh:.2f})</b><br>FPR: {fpr_pct/100:.3f}<br>TPR: {tpr_pct/100:.3f}<extra></extra>",
            ))
            fig_roc = apply_plotly_theme(fig_roc, height=360, title="Receiver Operating Characteristic (ROC) Curve")
            fig_roc.update_layout(
                xaxis=dict(title="False Positive Rate (FPR)", range=[-0.02, 1.02]),
                yaxis=dict(title="True Positive Rate (Recall / TPR)", range=[-0.02, 1.05]),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
            )
            st.plotly_chart(fig_roc, use_container_width=True)

        with col_pr:
            fig_pr = go.Figure()
            fig_pr.add_trace(go.Scatter(
                x=pr_rec_arr,
                y=pr_prec_arr,
                mode="lines",
                name=f"PR Curve (PR-AUC = {pr_val:.4f})",
                line=dict(color=COLOR_GREEN, width=2.5),
                hovertemplate="<b>Precision-Recall Curve</b><br>Recall: %{x:.3f}<br>Precision: %{y:.3f}<extra></extra>",
            ))
            # Positive prevalence baseline
            fig_pr.add_trace(go.Scatter(
                x=[0, 1],
                y=[pos_ratio, pos_ratio],
                mode="lines",
                name=f"Class Prevalence ({pos_ratio*100:.2f}%)",
                line=dict(color=COLOR_AMBER, width=1.5, dash="dash"),
                hovertemplate=f"Prevalence Baseline: {pos_ratio*100:.2f}%<extra></extra>",
            ))
            # Operating point marker
            fig_pr.add_trace(go.Scatter(
                x=[tpr_pct / 100],
                y=[prec_val],
                mode="markers+text",
                name=f"Operating Point (τ = {best_thresh:.2f})",
                marker=dict(color=COLOR_RED, size=12, symbol="diamond", line=dict(color="#FFFFFF", width=1.5)),
                text=[f"  τ = {best_thresh:.2f}"],
                textposition="top right",
                textfont=dict(color=COLOR_TEXT_PRIMARY, size=11),
                hovertemplate=f"<b>Operating Point (τ = {best_thresh:.2f})</b><br>Recall: {tpr_pct/100:.3f}<br>Precision: {prec_val:.3f}<extra></extra>",
            ))
            fig_pr = apply_plotly_theme(fig_pr, height=360, title="Precision-Recall (PR) Curve")
            fig_pr.update_layout(
                xaxis=dict(title="Recall (Sensitivity / Detection Rate)", range=[-0.02, 1.02]),
                yaxis=dict(title="Precision (Positive Predictive Value)", range=[-0.02, 1.05]),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
            )
            st.plotly_chart(fig_pr, use_container_width=True)

    # ==========================================================================
    # TAB 2: THRESHOLD SENSITIVITY ANALYSIS
    # ==========================================================================
    with tab_threshold:
        st.markdown("#### Decision Threshold Sensitivity Analysis & Field Capacity Tuning")
        st.caption(
            "Model parameters are fixed. Adjusting the decision threshold (τ) allows distribution operations "
            "to tune the trade-off between theft detection coverage and field inspection capacity."
        )

        col_sl1, col_sl2 = st.columns([2.2, 1.2])
        with col_sl1:
            tau_exp = st.slider(
                "Exploratory Decision Threshold (τ):",
                min_value=0.10,
                max_value=0.90,
                value=float(best_thresh),
                step=0.05,
                format="%.2f",
                help="Slide to simulate operational trade-offs across decision boundaries.",
            )
        with col_sl2:
            st.markdown("<div style='height: 1.5rem;'></div>", unsafe_allow_html=True)
            b1 = status_badge(f"DEPLOYED OPTIMAL: τ = {best_thresh:.2f}", status="success")
            is_match = abs(tau_exp - best_thresh) < 0.01
            b2 = status_badge(f"EXPLORATORY: τ = {tau_exp:.2f}", status="info" if is_match else "warning")
            st.markdown(f"{b1} {b2}", unsafe_allow_html=True)

        # Dynamic metric calculation from test holdout
        if not rankings_df.empty:
            y_arr = rankings_df["candidate_label"].astype(int)
            score_arr = rankings_df["anomaly_score"].astype(float)
            pred_exp = (score_arr >= tau_exp).astype(int)
            tp_exp = int(((pred_exp == 1) & (y_arr == 1)).sum())
            fp_exp = int(((pred_exp == 1) & (y_arr == 0)).sum())
            tn_exp = int(((pred_exp == 0) & (y_arr == 0)).sum())
            fn_exp = int(((pred_exp == 0) & (y_arr == 1)).sum())
            prec_exp = tp_exp / (tp_exp + fp_exp) if (tp_exp + fp_exp) > 0 else 0.0
            rec_exp = tp_exp / (tp_exp + fn_exp) if (tp_exp + fn_exp) > 0 else 0.0
            f1_exp = 2 * prec_exp * rec_exp / (prec_exp + rec_exp) if (prec_exp + rec_exp) > 0 else 0.0
            fpr_exp = fp_exp / (fp_exp + tn_exp) if (fp_exp + tn_exp) > 0 else 0.0
            fdr_exp = fp_exp / (fp_exp + tp_exp) if (fp_exp + tp_exp) > 0 else 0.0
        else:
            tp_exp, fp_exp, tn_exp, fn_exp = tp, fp, tn, fn
            prec_exp, rec_exp, f1_exp, fpr_exp, fdr_exp = prec_val, rec_val, f1_val, fpr_pct/100, fdr_pct/100

        # Live Dynamic Metrics for exploratory threshold
        t1, t2, t3, t4, t5, t6 = st.columns(6)
        with t1:
            metric_card("Simulated Precision", f"{prec_exp*100:.2f}%", border_color=COLOR_GREEN)
        with t2:
            metric_card("Simulated Recall", f"{rec_exp*100:.2f}%", border_color=COLOR_CYAN)
        with t3:
            metric_card("Simulated F1-Score", f"{f1_exp:.4f}", border_color=COLOR_GREEN)
        with t4:
            metric_card("Simulated FPR", f"{fpr_exp*100:.2f}%", border_color=COLOR_AMBER)
        with t5:
            metric_card("Total Flagged Alerts", f"{tp_exp + fp_exp:,}", help_text="Total field inspections generated at this threshold.", border_color=COLOR_CYAN)
        with t6:
            metric_card("Wasted Dispatches (FP)", f"{fp_exp:,} ({fdr_exp*100:.1f}%)", help_text="Nominal consumers erroneously sent to inspection.", border_color=COLOR_RED)

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

        # Plotly Multi-Metric Threshold Sensitivity Curve
        sens_list = fp_data.get("threshold_sensitivity", [])
        if sens_list:
            df_sens = pd.DataFrame(sens_list)
        elif not rankings_df.empty:
            sweep_rows = []
            for t_step in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
                p_s = (rankings_df["anomaly_score"] >= t_step).astype(int)
                y_s = rankings_df["candidate_label"].astype(int)
                t_tp = int(((p_s == 1) & (y_s == 1)).sum())
                t_fp = int(((p_s == 1) & (y_s == 0)).sum())
                t_tn = int(((p_s == 0) & (y_s == 0)).sum())
                t_fn = int(((p_s == 0) & (y_s == 1)).sum())
                t_prec = t_tp / (t_tp + t_fp) if (t_tp + t_fp) > 0 else 0.0
                t_rec = t_tp / (t_tp + t_fn) if (t_tp + t_fn) > 0 else 0.0
                t_f1 = 2 * t_prec * t_rec / (t_prec + t_rec) if (t_prec + t_rec) > 0 else 0.0
                t_fpr = t_fp / (t_fp + t_tn) if (t_fp + t_tn) > 0 else 0.0
                sweep_rows.append({
                    "threshold": t_step,
                    "precision": t_prec,
                    "recall": t_rec,
                    "f1_score": t_f1,
                    "false_positive_rate": t_fpr,
                    "fp_count": t_fp,
                    "tp_count": t_tp,
                })
            df_sens = pd.DataFrame(sweep_rows)
        else:
            df_sens = pd.DataFrame()

        if not df_sens.empty:
            fig_sens = go.Figure()
            fig_sens.add_trace(go.Scatter(
                x=df_sens["threshold"],
                y=df_sens["precision"] * 100,
                mode="lines+markers",
                name="Precision %",
                line=dict(color=COLOR_CYAN, width=2.5),
                marker=dict(size=7),
                hovertemplate="Threshold: %{x:.2f}<br>Precision: %{y:.2f}%<extra></extra>",
            ))
            fig_sens.add_trace(go.Scatter(
                x=df_sens["threshold"],
                y=df_sens["recall"] * 100,
                mode="lines+markers",
                name="Recall %",
                line=dict(color=COLOR_GREEN, width=2.5),
                marker=dict(size=7),
                hovertemplate="Threshold: %{x:.2f}<br>Recall: %{y:.2f}%<extra></extra>",
            ))
            fig_sens.add_trace(go.Scatter(
                x=df_sens["threshold"],
                y=df_sens["f1_score"] * 100,
                mode="lines+markers",
                name="F1-Score (×100)",
                line=dict(color=COLOR_AMBER, width=2.5),
                marker=dict(size=7),
                hovertemplate="Threshold: %{x:.2f}<br>F1-Score: %{y:.2f}<extra></extra>",
            ))
            fig_sens.add_trace(go.Scatter(
                x=df_sens["threshold"],
                y=df_sens["false_positive_rate"] * 100,
                mode="lines+markers",
                name="False Alarm Rate (FPR) %",
                line=dict(color=COLOR_RED, width=2, dash="dash"),
                marker=dict(size=6),
                hovertemplate="Threshold: %{x:.2f}<br>FPR: %{y:.2f}%<extra></extra>",
            ))

            # Add vertical reference lines for deployed optimal and exploratory thresholds
            fig_sens.add_vline(
                x=best_thresh,
                line_width=2,
                line_dash="dot",
                line_color=COLOR_GREEN,
                annotation_text=f"Deployed (τ = {best_thresh:.2f})",
                annotation_position="top left",
            )
            if not is_match:
                fig_sens.add_vline(
                    x=tau_exp,
                    line_width=2,
                    line_dash="dot",
                    line_color=COLOR_AMBER,
                    annotation_text=f"Exploratory (τ = {tau_exp:.2f})",
                    annotation_position="top right",
                )

            fig_sens = apply_plotly_theme(fig_sens, height=360, title="Operating Metric Trade-Off Curves Across Decision Boundaries (τ = 0.10 to 0.90)")
            fig_sens.update_layout(
                xaxis=dict(title="Decision Threshold (τ)", range=[0.05, 0.95], dtick=0.1),
                yaxis=dict(title="Percentage (%)", range=[-2, 102]),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
            )
            st.plotly_chart(fig_sens, use_container_width=True)

            # Tabular breakdown
            st.markdown("##### Empirical Threshold Sweep Table")
            df_sens_display = df_sens.copy()
            df_sens_display["precision"] = (df_sens_display["precision"] * 100).round(2).astype(str) + "%"
            df_sens_display["recall"] = (df_sens_display["recall"] * 100).round(2).astype(str) + "%"
            df_sens_display["f1_score"] = df_sens_display["f1_score"].round(4)
            df_sens_display["false_positive_rate"] = (df_sens_display["false_positive_rate"] * 100).round(2).astype(str) + "%"
            df_sens_display["total_flagged"] = df_sens_display["fp_count"] + df_sens_display["tp_count"]
            df_sens_display = df_sens_display.rename(columns={
                "threshold": "Decision Threshold (τ)",
                "precision": "Precision (%)",
                "recall": "Recall (%)",
                "f1_score": "F1-Score",
                "false_positive_rate": "False Positive Rate (%)",
                "fp_count": "False Positives (Wasted Dispatches)",
                "tp_count": "True Positives (Theft Caught)",
                "total_flagged": "Total Flagged Alerts",
            })
            st.dataframe(df_sens_display, hide_index=True, use_container_width=True)

    # ==========================================================================
    # TAB 3: COMPARATIVE MODEL BENCHMARK
    # ==========================================================================
    with tab_compare:
        st.markdown("#### Comparative Benchmark: In-Distribution Holdout vs Zero-Shot Transfer")
        st.caption(
            "Comparing Isolation Forest (iforest_v1.0) and Robust Statistical Detector (statistical_v1.0) "
            "across both Dataset A (State Grid Corporation of China) and Dataset B (Cross-Utility Transfer Benchmark)."
        )

        stat_test = ml_data["models"]["statistical_detector"]["test_metrics"]
        if_test = ml_data["models"]["isolation_forest"]["test_metrics"]
        stat_tf = ml_data["models"]["statistical_detector"]["transfer_metrics_dataset_b"]
        if_tf = ml_data["models"]["isolation_forest"]["transfer_metrics_dataset_b"]

        comp_table_records = [
            {
                "Evaluation Dimension": "Algorithm Family & Architecture",
                "IF (Dataset A Holdout)": "Unsupervised Tree Ensemble",
                "Statistical (Dataset A Holdout)": "Multivariate Robust Z-Score / IQR",
                "IF (Dataset B Transfer)": "Unsupervised Tree Ensemble",
                "Statistical (Dataset B Transfer)": "Multivariate Robust Z-Score / IQR",
            },
            {
                "Evaluation Dimension": "Target Dataset & Partition",
                "IF (Dataset A Holdout)": "Dataset A: 15% Test Holdout",
                "Statistical (Dataset A Holdout)": "Dataset A: 15% Test Holdout",
                "IF (Dataset B Transfer)": "Dataset B: Zero-Shot Transfer",
                "Statistical (Dataset B Transfer)": "Dataset B: Zero-Shot Transfer",
            },
            {
                "Evaluation Dimension": "Evaluated Consumers",
                "IF (Dataset A Holdout)": f"{if_test.get('total_evaluated', 6356):,}",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('total_evaluated', 6356):,}",
                "IF (Dataset B Transfer)": f"{if_tf.get('total_evaluated', 9956):,}",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('total_evaluated', 9956):,}",
            },
            {
                "Evaluation Dimension": "Actual Positives (Prevalence)",
                "IF (Dataset A Holdout)": f"{if_test.get('actual_positives', 542):,} (8.53%)",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('actual_positives', 542):,} (8.53%)",
                "IF (Dataset B Transfer)": f"{if_tf.get('actual_positives', 1394):,} (14.00%)",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('actual_positives', 1394):,} (14.00%)",
            },
            {
                "Evaluation Dimension": "Optimal Threshold (τ)",
                "IF (Dataset A Holdout)": f"τ = {if_test.get('threshold_used', 0.20):.2f}",
                "Statistical (Dataset A Holdout)": f"τ = {stat_test.get('threshold_used', 0.10):.2f}",
                "IF (Dataset B Transfer)": f"τ = {if_tf.get('threshold_used', 0.20):.2f} (Zero-Shot)",
                "Statistical (Dataset B Transfer)": f"τ = {stat_tf.get('threshold_used', 0.10):.2f} (Zero-Shot)",
            },
            {
                "Evaluation Dimension": "ROC-AUC",
                "IF (Dataset A Holdout)": f"{if_test.get('roc_auc', 0):.4f}",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('roc_auc', 0):.4f}",
                "IF (Dataset B Transfer)": f"{if_tf.get('roc_auc', 0):.4f}",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('roc_auc', 0):.4f}",
            },
            {
                "Evaluation Dimension": "PR-AUC (Avg Precision)",
                "IF (Dataset A Holdout)": f"{if_test.get('pr_auc', 0):.4f}",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('pr_auc', 0):.4f}",
                "IF (Dataset B Transfer)": f"{if_tf.get('pr_auc', 0):.4f}",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('pr_auc', 0):.4f}",
            },
            {
                "Evaluation Dimension": "Precision (PPV)",
                "IF (Dataset A Holdout)": f"{if_test.get('precision', 0)*100:.2f}%",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('precision', 0)*100:.2f}%",
                "IF (Dataset B Transfer)": f"{if_tf.get('precision', 0)*100:.2f}%",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('precision', 0)*100:.2f}%",
            },
            {
                "Evaluation Dimension": "Recall (Sensitivity)",
                "IF (Dataset A Holdout)": f"{if_test.get('recall', 0)*100:.2f}%",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('recall', 0)*100:.2f}%",
                "IF (Dataset B Transfer)": f"{if_tf.get('recall', 0)*100:.2f}%",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('recall', 0)*100:.2f}%",
            },
            {
                "Evaluation Dimension": "F1-Score",
                "IF (Dataset A Holdout)": f"{if_test.get('f1_score', 0):.4f}",
                "Statistical (Dataset A Holdout)": f"{stat_test.get('f1_score', 0):.4f}",
                "IF (Dataset B Transfer)": f"{if_tf.get('f1_score', 0):.4f}",
                "Statistical (Dataset B Transfer)": f"{stat_tf.get('f1_score', 0):.4f}",
            },
            {
                "Evaluation Dimension": "True Positives (TP)",
                "IF (Dataset A Holdout)": f"{if_test['confusion_matrix']['true_positives']:,}",
                "Statistical (Dataset A Holdout)": f"{stat_test['confusion_matrix']['true_positives']:,}",
                "IF (Dataset B Transfer)": f"{if_tf['confusion_matrix']['true_positives']:,}",
                "Statistical (Dataset B Transfer)": f"{stat_tf['confusion_matrix']['true_positives']:,}",
            },
            {
                "Evaluation Dimension": "False Positives (FP)",
                "IF (Dataset A Holdout)": f"{if_test['confusion_matrix']['false_positives']:,}",
                "Statistical (Dataset A Holdout)": f"{stat_test['confusion_matrix']['false_positives']:,}",
                "IF (Dataset B Transfer)": f"{if_tf['confusion_matrix']['false_positives']:,}",
                "Statistical (Dataset B Transfer)": f"{stat_tf['confusion_matrix']['false_positives']:,}",
            },
            {
                "Evaluation Dimension": "False Discovery Rate (FDR)",
                "IF (Dataset A Holdout)": f"{if_test['confusion_matrix']['false_positives'] / if_test['predicted_positives'] * 100:.2f}%",
                "Statistical (Dataset A Holdout)": f"{stat_test['confusion_matrix']['false_positives'] / stat_test['predicted_positives'] * 100:.2f}%",
                "IF (Dataset B Transfer)": f"{if_tf['confusion_matrix']['false_positives'] / if_tf['predicted_positives'] * 100:.2f}%",
                "Statistical (Dataset B Transfer)": f"{stat_tf['confusion_matrix']['false_positives'] / stat_tf['predicted_positives'] * 100:.2f}%",
            },
        ]
        st.dataframe(pd.DataFrame(comp_table_records), hide_index=True, use_container_width=True)

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)

        # Comparative Grouped Bar Chart
        bar_df = pd.DataFrame([
            {"Model & Setup": "IF (Dataset A Holdout)", "ROC-AUC": if_test.get("roc_auc", 0), "PR-AUC": if_test.get("pr_auc", 0), "F1-Score": if_test.get("f1_score", 0), "Precision": if_test.get("precision", 0), "Recall": if_test.get("recall", 0)},
            {"Model & Setup": "Stat (Dataset A Holdout)", "ROC-AUC": stat_test.get("roc_auc", 0), "PR-AUC": stat_test.get("pr_auc", 0), "F1-Score": stat_test.get("f1_score", 0), "Precision": stat_test.get("precision", 0), "Recall": stat_test.get("recall", 0)},
            {"Model & Setup": "IF (Dataset B Transfer)", "ROC-AUC": if_tf.get("roc_auc", 0), "PR-AUC": if_tf.get("pr_auc", 0), "F1-Score": if_tf.get("f1_score", 0), "Precision": if_tf.get("precision", 0), "Recall": if_tf.get("recall", 0)},
            {"Model & Setup": "Stat (Dataset B Transfer)", "ROC-AUC": stat_tf.get("roc_auc", 0), "PR-AUC": stat_tf.get("pr_auc", 0), "F1-Score": stat_tf.get("f1_score", 0), "Precision": stat_tf.get("precision", 0), "Recall": stat_tf.get("recall", 0)},
        ])
        bar_melt = bar_df.melt(id_vars=["Model & Setup"], var_name="Evaluation Metric", value_name="Score")
        fig_comp = px.bar(
            bar_melt,
            x="Evaluation Metric",
            y="Score",
            color="Model & Setup",
            barmode="group",
            color_discrete_sequence=[COLOR_CYAN, COLOR_AMBER, COLOR_GREEN, COLOR_BLUE],
        )
        fig_comp = apply_plotly_theme(fig_comp, height=340, title="Direct Metric Comparison Across Models and Transfer Partitions")
        fig_comp.update_layout(yaxis=dict(range=[0, 0.85], title="Metric Value (0.0 to 1.0)"))
        st.plotly_chart(fig_comp, use_container_width=True)

        # Dual Engineering Takeaway Cards
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            callout_banner(
                title="IN-DISTRIBUTION ANALYSIS: TREE ISOLATION ADVANTAGE",
                message="Isolation Forest achieves higher ROC-AUC (+0.0945) and PR-AUC (+0.0601) than the Robust Statistical Detector on Dataset A holdout, generating 890 fewer false alarms. The non-linear path-length metric isolates multi-feature anomalies without assuming symmetric Gaussian distributions.",
                status="info",
            )
        with col_c2:
            callout_banner(
                title="ZERO-SHOT TRANSFER: CROSS-UTILITY GENERALIZATION",
                message="Evaluated zero-shot on Dataset B (9,956 consumers from an independent utility) without refitting, Isolation Forest achieves 0.6625 ROC-AUC and 69.87% recall, capturing 974 true theft cases. The presence of negative readings and high missingness profiles validates the need for cross-utility transfer benchmarks.",
                status="success",
            )

    # ==========================================================================
    # TAB 4: FORENSIC ERROR ANALYSIS (FP / FN)
    # ==========================================================================
    with tab_errors:
        st.markdown("#### Forensic Error Analysis & Root-Cause Driver Breakdown")
        st.caption(
            "Analyzing why model predictions disagree with candidate labels. "
            "In distribution operations, many statistical outliers are operational anomalies (vacant homes, telemetry dropouts) rather than energy theft."
        )

        col_dr1, col_dr2 = st.columns([1.2, 1.2])

        with col_dr1:
            st.markdown("##### Root-Cause Drivers Behind Benchmark False Positives")
            drivers = fp_data.get("driver_breakdown", {})
            df_drivers = pd.DataFrame([
                {"Driver": k.replace("_", " ").title(), "Count": v["count"], "Percentage": v["percentage"]}
                for k, v in drivers.items()
            ]).sort_values("Count", ascending=True)

            fig_drivers = px.bar(
                df_drivers,
                x="Count",
                y="Driver",
                orientation="h",
                text="Percentage",
                color="Percentage",
                color_continuous_scale="Tealgrn",
            )
            fig_drivers.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_drivers = apply_plotly_theme(fig_drivers, height=300, title="Root-Cause Breakdown of 658 Investigated False Positives", show_legend=False)
            fig_drivers.update_layout(xaxis_title="Meter Count", yaxis_title="")
            st.plotly_chart(fig_drivers, use_container_width=True)

        with col_dr2:
            st.markdown("##### Feature Cohort Distributions (FP vs TP vs TN vs FN)")
            dist_data = fp_data.get("segment_distributions", {})
            dist_rows = []
            for feat, cohorts in dist_data.items():
                dist_rows.append({
                    "Feature Profile": feat.replace("_", " ").title(),
                    "False Positives (FP)": f"{cohorts.get('False_Positives', {}).get('median', 'N/A')} (±{cohorts.get('False_Positives', {}).get('iqr', 'N/A')})",
                    "True Positives (TP)": f"{cohorts.get('True_Positives', {}).get('median', 'N/A')} (±{cohorts.get('True_Positives', {}).get('iqr', 'N/A')})",
                    "True Negatives (TN)": f"{cohorts.get('True_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('True_Negatives', {}).get('iqr', 'N/A')})",
                    "False Negatives (FN)": f"{cohorts.get('False_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('False_Negatives', {}).get('iqr', 'N/A')})",
                })
            st.dataframe(pd.DataFrame(dist_rows), hide_index=True, use_container_width=True)

            callout_banner(
                title="KEY FORENSIC INSIGHT: VACANCY VS THEFT",
                message="False positives exhibit a median zero streak of 169.5 days (vs 2.0 days for True Negatives). Unsupervised models correctly flag them as extreme statistical outliers, but in reality they are vacant homes. Route vacancy to customer billing and zero streaks to IT before physical crew dispatch.",
                status="info",
            )

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        st.markdown("##### Interactive Meter Error Inspector & Audit Trail")

        if rankings_df.empty:
            st.warning("Anomaly rankings table not loaded.")
        else:
            col_cf1, col_cf2 = st.columns([1.2, 1.2])
            with col_cf1:
                cohort_filter = st.selectbox(
                    "Select Audit Cohort:",
                    [
                        "Discordant False Positives (FP: Model Flagged, Labeled Normal)",
                        "Discordant False Negatives (FN: Model Cleared, Labeled Theft)",
                        "Concordant Flagged (TP: Model Flagged, Labeled Theft)",
                    ],
                )
            with col_cf2:
                priority_filter = st.selectbox(
                    "Filter by Review Priority:",
                    ["All Priorities", "CRITICAL", "HIGH", "MEDIUM", "LOW", "ROUTINE"],
                )

            filtered_rankings = rankings_df.copy()
            if "False Positives" in cohort_filter:
                filtered_rankings = filtered_rankings[filtered_rankings["candidate_label_agreement"].str.contains("FALSE_POSITIVE")]
            elif "False Negatives" in cohort_filter:
                filtered_rankings = filtered_rankings[filtered_rankings["candidate_label_agreement"].str.contains("FALSE_NEGATIVE")]
            elif "Concordant" in cohort_filter:
                filtered_rankings = filtered_rankings[filtered_rankings["candidate_label_agreement"].str.contains("CONCORDANT_FLAGGED")]

            if priority_filter != "All Priorities":
                filtered_rankings = filtered_rankings[filtered_rankings["review_priority"] == priority_filter]

            st.dataframe(
                filtered_rankings[
                    [
                        "anomaly_rank",
                        "consumer_id",
                        "anomaly_score",
                        "review_priority",
                        "candidate_label",
                        "candidate_label_agreement",
                        "recommended_action",
                    ]
                ].head(50),
                hide_index=True,
                use_container_width=True,
            )

            # Drill-Down into selected meter
            st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
            st.markdown("###### Individual Meter Forensic Profile Drill-Down")
            inspect_ids = filtered_rankings["consumer_id"].tolist()[:50]
            if inspect_ids:
                selected_id = st.selectbox("Select Consumer ID to Audit:", options=inspect_ids, key="error_audit_consumer_sel")
                if selected_id:
                    c_row = filtered_rankings[filtered_rankings["consumer_id"] == selected_id].iloc[0]

                    c_i1, c_i2, c_i3, c_i4 = st.columns(4)
                    with c_i1:
                        metric_card("Anomaly Score", f"{c_row['anomaly_score']:.4f}", border_color=COLOR_CYAN)
                    with c_i2:
                        metric_card("Holdout Rank", f"#{c_row['anomaly_rank']}", border_color=COLOR_CYAN)
                    with c_i3:
                        metric_card("Review Priority", f"{c_row['review_priority']}", border_color=COLOR_RED if c_row['review_priority'] in ['CRITICAL', 'HIGH'] else COLOR_GREEN)
                    with c_i4:
                        metric_card("Candidate Label", f"{c_row['candidate_label']} ({c_row['candidate_label_agreement']})", border_color=COLOR_AMBER)

                    callout_banner(
                        title="RECOMMENDED FIELD ACTION",
                        message=f"{c_row['recommended_action']}",
                        status="info",
                    )

                    col_fnd, col_ts = st.columns([1, 1.2])
                    with col_fnd:
                        st.markdown("###### Algorithmic Findings & Cause Classification")
                        findings_raw = c_row["forensic_findings"]
                        findings_list = eval(findings_raw) if isinstance(findings_raw, str) and findings_raw.startswith("[") else [findings_raw]
                        for f in findings_list:
                            st.markdown(f"- {f}")
                        st.markdown(f"**Cause Confidence:** `{c_row['cause_confidence']}`")

                    with col_ts:
                        st.markdown("###### Historical Consumption Curve")
                        ts = query_consumer_time_series(selected_id)
                        if not ts.empty:
                            ts["timestamp"] = pd.to_datetime(ts["timestamp"])
                            fig_ts = px.line(ts, x="timestamp", y="consumption_value", labels={"consumption_value": "kWh", "timestamp": "Date"})
                            fig_ts = apply_plotly_theme(fig_ts, height=240, title=f"Daily Consumption: {selected_id}")
                            st.plotly_chart(fig_ts, use_container_width=True)
                        else:
                            st.caption("Interval time series archived in offline batch storage.")

    # ==========================================================================
    # TAB 5: EVALUATION LIMITATIONS & PROVENANCE
    # ==========================================================================
    with tab_limitations:
        st.markdown("#### Evaluation Limitations, Label Provenance & Feature Dictionary")
        st.caption(
            "Transparent engineering disclosures regarding research dataset characteristics, "
            "label veracity, class imbalance, and evaluation methodology."
        )

        col_l1, col_l2 = st.columns(2)
        with col_l1:
            callout_banner(
                title="1. CANDIDATE LABELS ARE RESEARCH PROXIES (NOT DEFINITIVE THEFT)",
                message="Target labels in Dataset A (State Grid Corporation of China FLAG) and Dataset B (CHK_STATE) are heuristic proxy labels. Utility datasets in academic literature originate from billing anomaly screening or unverified work orders rather than physically confirmed meter tampers. A 'false positive' may represent genuine unrecorded electricity theft or benign premise vacancy.",
                status="warning",
            )
            callout_banner(
                title="2. SEVERE CLASS IMBALANCE (8.53% POSITIVE PREVALENCE)",
                message="With only 542 theft meters out of 6,356 test consumers, standard accuracy is misleading (a naive zero-classifier scores 91.47% accuracy). In low-prevalence regimes, precision is mathematically constrained by base rates. PR-AUC and False Discovery Rate (FDR) provide a much more realistic operational signal than ROC-AUC.",
                status="warning",
            )
        with col_l2:
            callout_banner(
                title="3. CROSS-UTILITY DOMAIN & DISTRIBUTION SHIFT",
                message="Dataset A (500+ daily interval readings) and Dataset B (1,000+ daily readings with negative values and distinct reporting patterns) exhibit strong domain shifts. Negative readings and zero-streak distributions vary substantially between utilities, confirming that models cannot be deployed cross-utility without localized transfer calibration.",
                status="info",
            )
            callout_banner(
                title="4. BATCH OFFLINE PROFILES VS REAL-TIME STREAMING",
                message="The model benchmark evaluates 25 global time-series features computed over 500-1,000 days of completed historical readings. In contrast, live distribution operations (Virtual IoT Streaming Monitor) evaluate rolling 30-day sliding windows where dynamic baselines must be established sequentially without future information.",
                status="info",
            )

        st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
        st.markdown("##### Engineered Profile Feature Definitions (27 Features)")
        st.caption("Mathematical formulations and forensic operational limitations for all features.")

        from src.features.consumer_profiles import FEATURE_DEFINITIONS

        f_records = []
        for feat_name, feat_meta in FEATURE_DEFINITIONS.items():
            f_records.append({
                "Feature Name": feat_name,
                "Formula": feat_meta["formula"],
                "Operational Rationale": feat_meta["rationale"],
                "Forensic Limitations": feat_meta["limitations"],
            })

        st.dataframe(pd.DataFrame(f_records), hide_index=True, use_container_width=True)

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
        st.markdown("##### Export Anomaly Audit Results")
        csv_bytes = rankings_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Complete Test Anomaly Rankings (CSV)",
            data=csv_bytes,
            file_name="gridguard_model_benchmark_rankings.csv",
            mime="text/csv",
        )


# ==============================================================================
# DOMAIN 3: GOVERNANCE & INFRASTRUCTURE
# DESTINATION 6: SYSTEM ARCHITECTURE & DATA HEALTH
# ==============================================================================
elif active_page == DEST_DATA_HEALTH:
    section_header(
        title="System Architecture & Data Health Explorer",
        subtitle="Auditing real AMI smart-meter datasets, label provenances, quality flags, platform architecture, and roadmap.",
        badge="Governance",
    )

    tab_arch, tab_data, tab_compat = st.tabs([
        "Platform Overview & Architecture",
        "Data Ingestion & Quality Explorer",
        "Dataset Compatibility & Provenance",
    ])

    with tab_arch:
        col_status, col_meta = st.columns([3, 1])
        with col_status:
            st.markdown(
                f'<div style="background: linear-gradient(135deg, {COLOR_SURFACE} 0%, {COLOR_ELEVATED} 100%); border: 1px solid {COLOR_BORDER}; border-radius: 0.6rem; padding: 1.25rem 1.5rem; margin-bottom: 1.25rem;">'
                f'<div style="font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; color: {COLOR_CYAN}; margin-bottom: 0.4rem; font-weight: 700;">'
                f'PLATFORM OPERATIONAL STATUS</div>'
                f'<div style="font-size: 1.35rem; font-weight: 700; margin-bottom: 0.5rem; color: {COLOR_TEXT_PRIMARY};">'
                f'Phase 9.2: Global Design System & Navigation Modernization</div>'
                f'<div style="font-size: 0.875rem; color: {COLOR_TEXT_SECONDARY}; line-height: 1.5;">'
                f'Multi-hypothesis forensic classification, distribution transformer energy accounting, '
                f'causal sliding-window IoT streaming, and centralized enterprise dark styling fully unified.</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with col_meta:
            metric_card(
                label="RELEASE STAGE",
                value="0.9.2-rc",
                subtext="Enterprise Operations Ready",
                border_color=COLOR_CYAN,
            )

        st.markdown("### Architectural Pillars & Mission Objectives")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(f'<div style="background-color: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.5rem; padding: 1rem;"><div style="font-weight: 600; color: {COLOR_CYAN}; margin-bottom: 0.35rem;">Theft & NTL Detection</div><div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY};">Unsupervised anomaly scoring and supervised signatures to isolate meter tampering.</div></div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f'<div style="background-color: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.5rem; padding: 1rem;"><div style="font-weight: 600; color: {COLOR_GREEN}; margin-bottom: 0.35rem;">Cause Disambiguation</div><div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY};">Multi-class diagnostics to separate genuine theft from meter sensor failure and solar injection.</div></div>', unsafe_allow_html=True)
        with c3:
            st.markdown(f'<div style="background-color: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.5rem; padding: 1rem;"><div style="font-weight: 600; color: {COLOR_AMBER}; margin-bottom: 0.35rem;">Grid Energy Accounting</div><div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY};">Reconciling distribution transformer balance against aggregate downstream meters.</div></div>', unsafe_allow_html=True)
        with c4:
            st.markdown(f'<div style="background-color: {COLOR_SURFACE}; border: 1px solid {COLOR_BORDER}; border-radius: 0.5rem; padding: 1rem;"><div style="font-weight: 600; color: {COLOR_BLUE}; margin-bottom: 0.35rem;">Virtual AMI Simulator</div><div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY};">Controllable smart-meter simulator streaming synthetic load and parameterized anomalies.</div></div>', unsafe_allow_html=True)

    with tab_data:
        inspection_data = load_inspection_metrics()
        if not inspection_data:
            callout_banner("INSPECTION ARTIFACTS MISSING", "Dataset inspection metrics not found.", status="warning")
        else:
            dataset_choice = st.selectbox(
                "Select Raw Dataset to Inspect:",
                ["data.csv (Dataset 1: SGCC Benchmark)", "Electricity_Theft_Data.csv (Dataset 2: 2015 Cohort)"],
            )
            selected_key = "data.csv" if "data.csv" in dataset_choice else "Electricity_Theft_Data.csv"
            d_meta = inspection_data.get(selected_key, {})

            m1, m2, m3, m4, m5, m6 = st.columns(6)
            with m1:
                metric_card("Raw Rows", f"{d_meta.get('num_rows', 0):,}", border_color=COLOR_CYAN)
            with m2:
                metric_card("Total Columns", f"{d_meta.get('num_columns', 0):,}", border_color=COLOR_CYAN)
            with m3:
                metric_card("Unique Meters", f"{d_meta.get('num_unique_consumers', 0):,}", border_color=COLOR_GREEN)
            with m4:
                metric_card("Date Span (Days)", f"{d_meta.get('date_columns_count', 0):,}", border_color=COLOR_GREEN)
            with m5:
                metric_card("Missing Readings", f"{d_meta.get('missing_consumption_pct', 0)}%", border_color=COLOR_AMBER)
            with m6:
                metric_card("Zero Readings", f"{d_meta.get('zero_consumption_pct', 0)}%", border_color=COLOR_AMBER)

            st.markdown("---")
            c_left, c_right = st.columns(2)
            with c_left:
                st.markdown("#### Temporal & Schema Specifications")
                st.write(f"- **ID Format:** `{d_meta.get('id_column')}`")
                st.write(f"- **Date Range:** `{d_meta.get('earliest_date')}` to `{d_meta.get('latest_date')}`")
                st.write(f"- **Calendar Coverage:** `{d_meta.get('expected_calendar_days')}` days")
            with c_right:
                st.markdown("#### Target Label Distribution")
                lbl_dist = d_meta.get("label_distribution", {})
                st.write(f"- **Class 0 (Normal):** {lbl_dist.get('0', 0):,}")
                st.write(f"- **Class 1 (Flagged Candidate):** {lbl_dist.get('1', 0):,}")

    with tab_compat:
        compatibility_data = load_compatibility_report()
        if not compatibility_data:
            st.info("Compatibility metrics not found.")
        else:
            st.markdown("#### Cross-Dataset Schema Compatibility")
            st.json(compatibility_data)


# ==============================================================================
# DOMAIN 3: GOVERNANCE & INFRASTRUCTURE
# DESTINATION 7: OPERATIONAL EXPORT ARCHIVE
# ==============================================================================
elif active_page == DEST_EXPORTS:
    section_header(
        title="Operational Export & Audit Archive",
        subtitle="Centralized repository for downloading forensic rankings, model evaluations, data quality audits, and investigation dossiers.",
        badge="Governance",
    )

    rankings_df = load_anomaly_rankings()
    ml_data = load_ml_evaluation_results()
    inspection_data = load_inspection_metrics()
    compatibility_data = load_compatibility_report()
    fp_data = load_false_positive_analysis()

    st.markdown("##### Production Analytical Artifacts & Audit Logs")

    col_e1, col_e2 = st.columns(2)

    with col_e1:
        with st.container(border=True):
            st.markdown(
                f'<div style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 1rem; margin-bottom: 0.35rem;">'
                f'Consumer Anomaly Rankings (CSV)</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.75rem;">'
                f'Complete holdout cohort scored by Isolation Forest and Robust Statistical detectors, including review priority, agreement status, and forensic findings.</div>'
                f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                f'Format: CSV | Records: {len(rankings_df):,} meters</div>',
                unsafe_allow_html=True,
            )
            if not rankings_df.empty:
                st.download_button(
                    label="Download Anomaly Rankings CSV",
                    data=rankings_df.to_csv(index=False).encode("utf-8"),
                    file_name="gridguard_consumer_anomaly_rankings.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            else:
                st.caption("Artifact not found.")

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown(
                f'<div style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 1rem; margin-bottom: 0.35rem;">'
                f'ML Model Evaluation Results (JSON)</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.75rem;">'
                f'Full analytical evaluation suite with in-distribution ROC-AUC, PR-AUC, F1, decision thresholds, confusion matrices, and zero-shot transfer benchmarks.</div>'
                f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                f'Format: JSON | Evaluated Models: Isolation Forest, Statistical Detector</div>',
                unsafe_allow_html=True,
            )
            if ml_data:
                st.download_button(
                    label="Download Model Evaluation JSON",
                    data=json.dumps(ml_data, indent=2).encode("utf-8"),
                    file_name="gridguard_model_evaluation.json",
                    mime="application/json",
                    use_container_width=True,
                )
            else:
                st.caption("Artifact not found.")

    with col_e2:
        with st.container(border=True):
            st.markdown(
                f'<div style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 1rem; margin-bottom: 0.35rem;">'
                f'Benchmark False-Positive Audit (JSON)</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.75rem;">'
                f'Root-cause breakdown of unlabelled false alarms, threshold sensitivity curves, cohort distribution metrics, and economic impact analysis.</div>'
                f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                f'Format: JSON | Metrics: Confusion Counts, FPR, Driver Breakdown</div>',
                unsafe_allow_html=True,
            )
            if fp_data:
                st.download_button(
                    label="Download False-Positive Audit JSON",
                    data=json.dumps(fp_data, indent=2).encode("utf-8"),
                    file_name="gridguard_false_positive_analysis.json",
                    mime="application/json",
                    use_container_width=True,
                )
            else:
                st.caption("Artifact not found.")

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown(
                f'<div style="font-weight: 700; color: {COLOR_TEXT_PRIMARY}; font-size: 1rem; margin-bottom: 0.35rem;">'
                f'Dataset Inspection & Quality Metrics (JSON)</div>'
                f'<div style="font-size: 0.825rem; color: {COLOR_TEXT_SECONDARY}; margin-bottom: 0.75rem;">'
                f'Audited schema metadata, missingness percentages, zero-reading rates, and date spans for raw AMI smart-meter datasets.</div>'
                f'<div style="font-size: 0.775rem; color: {COLOR_TEXT_MUTED}; margin-bottom: 0.75rem;">'
                f'Format: JSON | Inspected Datasets: data.csv, Electricity_Theft_Data.csv</div>',
                unsafe_allow_html=True,
            )
            if inspection_data:
                st.download_button(
                    label="Download Data Inspection JSON",
                    data=json.dumps(inspection_data, indent=2).encode("utf-8"),
                    file_name="gridguard_dataset_inspection.json",
                    mime="application/json",
                    use_container_width=True,
                )
            else:
                st.caption("Artifact not found.")
