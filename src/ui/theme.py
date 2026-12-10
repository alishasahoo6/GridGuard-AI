"""GridGuard AI — Centralized Design System & Theme Engine.

Phase 9.2: Enterprise Dark Design Tokens, CSS Injections, and Plotly Styling.
Provides centralized color tokens, typography hierarchy, global CSS rules,
and unified Plotly dark theme templates.
"""

from typing import Any, Dict, Optional
import plotly.graph_objects as go

# ==============================================================================
# 1. ENTERPRISE DARK DESIGN TOKENS
# ==============================================================================

# Canvas & Background Surfaces
COLOR_CANVAS = "#0B0F17"
COLOR_SURFACE = "#111827"
COLOR_ELEVATED = "#1E293B"
COLOR_BORDER = "#1E293B"
COLOR_BORDER_LIGHT = "#334155"

# Typography Tokens
COLOR_TEXT_PRIMARY = "#F8FAFC"
COLOR_TEXT_SECONDARY = "#94A3B8"
COLOR_TEXT_MUTED = "#64748B"

# Semantic Accent Tokens
COLOR_CYAN = "#06B6D4"
COLOR_GREEN = "#10B981"
COLOR_AMBER = "#F59E0B"
COLOR_RED = "#EF4444"
COLOR_BLUE = "#3B82F6"

# Font Stacks
FONT_FAMILY_PRIMARY = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
FONT_FAMILY_MONO = "'JetBrains Mono', 'Fira Code', Menlo, Monaco, Consolas, monospace"

# Token Dictionary
THEME_TOKENS: Dict[str, str] = {
    "canvas": COLOR_CANVAS,
    "surface": COLOR_SURFACE,
    "elevated": COLOR_ELEVATED,
    "border": COLOR_BORDER,
    "border_light": COLOR_BORDER_LIGHT,
    "text_primary": COLOR_TEXT_PRIMARY,
    "text_secondary": COLOR_TEXT_SECONDARY,
    "text_muted": COLOR_TEXT_MUTED,
    "cyan": COLOR_CYAN,
    "green": COLOR_GREEN,
    "amber": COLOR_AMBER,
    "red": COLOR_RED,
    "blue": COLOR_BLUE,
}


# ==============================================================================
# 2. GLOBAL ENTERPRISE DARK CSS
# ==============================================================================

def get_global_css() -> str:
    """Generate global CSS rules to enforce the GridGuard Enterprise Dark theme.
    
    Eliminates high-contrast white card artifacts, harmonizes form controls,
    injects domain navigation headers into the sidebar radio, and enforces
    monospace telemetry styling.
    """
    return f"""
    <style>
        /* Import Inter font if supported */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');

        /* Root App Canvas */
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {{
            background-color: {COLOR_CANVAS} !important;
            color: {COLOR_TEXT_PRIMARY} !important;
            font-family: {FONT_FAMILY_PRIMARY} !important;
        }}

        [data-testid="stHeader"] {{
            background-color: rgba(11, 15, 23, 0.90) !important;
            border-bottom: 1px solid {COLOR_BORDER} !important;
        }}

        /* Typography */
        h1, h2, h3, h4, h5, h6 {{
            color: {COLOR_TEXT_PRIMARY} !important;
            font-family: {FONT_FAMILY_PRIMARY} !important;
            font-weight: 600 !important;
            letter-spacing: -0.015em !important;
        }}
        
        p, span, label, li {{
            font-family: {FONT_FAMILY_PRIMARY} !important;
        }}

        .stMarkdown p {{
            color: {COLOR_TEXT_SECONDARY};
            font-size: 0.925rem;
            line-height: 1.5;
        }}

        /* Sidebar Styling */
        [data-testid="stSidebar"], [data-testid="stSidebarContent"] {{
            background-color: {COLOR_SURFACE} !important;
            border-right: 1px solid {COLOR_BORDER} !important;
        }}

        /* Sidebar Brand */
        .sidebar-brand-container {{
            padding: 0.5rem 0 1rem 0;
            border-bottom: 1px solid {COLOR_BORDER};
            margin-bottom: 1rem;
        }}
        .sidebar-brand-title {{
            font-size: 1.25rem;
            font-weight: 700;
            color: {COLOR_TEXT_PRIMARY};
            display: flex;
            align-items: center;
            gap: 0.5rem;
            letter-spacing: -0.02em;
        }}
        .sidebar-brand-title span.accent {{
            color: {COLOR_CYAN};
        }}
        .sidebar-brand-subtitle {{
            font-size: 0.775rem;
            color: {COLOR_TEXT_MUTED};
            margin-top: 0.25rem;
            line-height: 1.3;
        }}

        /* Grouped Sidebar Navigation (Domain Headers & Buttons) */
        /* Domain 1: GRID OPERATIONS & DISPATCH */
        /* Domain 2: ANALYTICS & BENCHMARKING */
        /* Domain 3: GOVERNANCE & INFRASTRUCTURE */
        .nav-domain-header {{
            font-size: 0.72rem !important;
            font-weight: 700 !important;
            color: {COLOR_CYAN} !important;
            letter-spacing: 0.08em !important;
            text-transform: uppercase !important;
            margin-top: 1.15rem !important;
            margin-bottom: 0.45rem !important;
            padding-bottom: 0.25rem !important;
            border-bottom: 1px solid {COLOR_BORDER} !important;
        }}
        .nav-domain-header:first-of-type {{
            margin-top: 0.2rem !important;
        }}

        /* Sidebar Navigation Buttons */
        [data-testid="stSidebar"] div.stButton > button {{
            text-align: left !important;
            justify-content: flex-start !important;
            padding: 0.45rem 0.75rem !important;
            font-size: 0.825rem !important;
            font-weight: 500 !important;
            border-radius: 0.375rem !important;
            width: 100% !important;
            transition: all 0.15s ease !important;
            white-space: normal !important;
            line-height: 1.3 !important;
            min-height: 2.25rem !important;
        }}
        [data-testid="stSidebar"] div.stButton > button[kind="secondary"],
        [data-testid="stSidebar"] div.stButton > button[data-testid="baseButton-secondary"] {{
            background-color: transparent !important;
            color: {COLOR_TEXT_SECONDARY} !important;
            border: 1px solid transparent !important;
        }}
        [data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover,
        [data-testid="stSidebar"] div.stButton > button[data-testid="baseButton-secondary"]:hover {{
            background-color: {COLOR_ELEVATED} !important;
            color: {COLOR_TEXT_PRIMARY} !important;
            border-color: {COLOR_BORDER_LIGHT} !important;
        }}
        [data-testid="stSidebar"] div.stButton > button[kind="primary"],
        [data-testid="stSidebar"] div.stButton > button[data-testid="baseButton-primary"] {{
            background-color: {COLOR_ELEVATED} !important;
            color: {COLOR_TEXT_PRIMARY} !important;
            border: 1px solid {COLOR_CYAN} !important;
            border-left: 4px solid {COLOR_CYAN} !important;
            font-weight: 600 !important;
            box-shadow: 0 0 10px rgba(6, 182, 212, 0.2) !important;
        }}

        /* Unified Dark Metric Cards */
        div[data-testid="stMetric"], .stMetric, .gridguard-metric-card, .priority-metric-card {{
            background-color: {COLOR_SURFACE} !important;
            border: 1px solid {COLOR_BORDER} !important;
            border-radius: 0.5rem !important;
            padding: 0.85rem 1rem !important;
            height: 100% !important;
            min-height: 118px !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: space-between !important;
            box-sizing: border-box !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.4) !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
        }}
        div[data-testid="stMetric"]:hover, .gridguard-metric-card:hover {{
            border-color: {COLOR_BORDER_LIGHT} !important;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5) !important;
        }}

        div[data-testid="stMetric"] div[data-testid="stMetricLabel"],
        div[data-testid="stMetric"] div[data-testid="stMetricLabel"] *,
        div[data-testid="stMetric"] label,
        div[data-testid="stMetric"] label * {{
            color: {COLOR_TEXT_SECONDARY} !important;
            font-weight: 600 !important;
            font-size: 0.75rem !important;
            line-height: 1.25 !important;
            text-transform: uppercase !important;
            letter-spacing: 0.04em !important;
        }}

        div[data-testid="stMetric"] div[data-testid="stMetricValue"],
        div[data-testid="stMetric"] div[data-testid="stMetricValue"] *,
        div[data-testid="stMetric"] [data-testid="stMetricValue"] div {{
            color: {COLOR_TEXT_PRIMARY} !important;
            font-weight: 700 !important;
            font-size: clamp(1rem, 1.15vw, 1.3rem) !important;
            line-height: 1.25 !important;
            word-break: break-word !important;
            font-family: {FONT_FAMILY_PRIMARY} !important;
        }}

        div[data-testid="stMetric"] div[data-testid="stMetricDelta"],
        div[data-testid="stMetric"] div[data-testid="stMetricDelta"] * {{
            color: {COLOR_TEXT_MUTED} !important;
            background-color: transparent !important;
            font-weight: 500 !important;
            font-size: 0.775rem !important;
            line-height: 1.25 !important;
        }}

        /* Native Border Containers (for Dossier Facts/Hypotheses, Energy Accounting, Exports) */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            border-radius: 0.5rem !important;
            border: 1px solid {COLOR_BORDER} !important;
            background-color: {COLOR_SURFACE} !important;
            padding: 0.25rem !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] > div {{
            background-color: {COLOR_SURFACE} !important;
            border-radius: 0.5rem !important;
        }}

        /* Custom Priority Metric Card */
        .priority-metric-card {{
            display: flex;
            flex-direction: column;
            justify-content: flex-start;
        }}
        .priority-metric-card .metric-card-label {{
            color: {COLOR_TEXT_SECONDARY} !important;
            font-weight: 600 !important;
            font-size: 0.775rem !important;
            margin-bottom: 0.25rem !important;
            line-height: 1.25 !important;
            text-transform: uppercase !important;
            letter-spacing: 0.04em !important;
        }}
        .priority-metric-card .metric-card-value {{
            font-size: 1.3rem !important;
            font-weight: 700 !important;
            line-height: 1.3 !important;
            margin-bottom: 0.25rem !important;
        }}
        .priority-metric-card .metric-card-sub {{
            font-size: 0.775rem !important;
            font-weight: 500 !important;
            color: {COLOR_TEXT_MUTED} !important;
            line-height: 1.25 !important;
        }}

        /* Tabs Styling */
        div[data-testid="stTabs"] [data-baseweb="tab-list"] {{
            background-color: {COLOR_CANVAS} !important;
            border-bottom: 1px solid {COLOR_BORDER} !important;
            gap: 0.5rem !important;
        }}
        div[data-testid="stTabs"] [data-baseweb="tab"] {{
            color: {COLOR_TEXT_SECONDARY} !important;
            font-weight: 600 !important;
            font-size: 0.875rem !important;
            border-radius: 0.375rem 0.375rem 0 0 !important;
            padding: 0.5rem 1rem !important;
            background-color: transparent !important;
            border: none !important;
        }}
        div[data-testid="stTabs"] [aria-selected="true"] {{
            color: {COLOR_CYAN} !important;
            border-bottom: 2px solid {COLOR_CYAN} !important;
            background-color: rgba(6, 182, 212, 0.08) !important;
        }}

        /* Form Controls & Inputs */
        div[data-baseweb="select"] > div,
        div[data-testid="stTextInput"] input,
        div[data-testid="stNumberInput"] input {{
            background-color: {COLOR_SURFACE} !important;
            border: 1px solid {COLOR_BORDER} !important;
            color: {COLOR_TEXT_PRIMARY} !important;
            border-radius: 0.375rem !important;
            font-size: 0.875rem !important;
        }}
        
        div[data-baseweb="select"] > div:focus-within,
        div[data-testid="stTextInput"] input:focus,
        div[data-testid="stNumberInput"] input:focus {{
            border-color: {COLOR_CYAN} !important;
            box-shadow: 0 0 0 1px {COLOR_CYAN} !important;
            outline: none !important;
        }}

        /* Buttons & Actions */
        div.stButton > button {{
            background-color: {COLOR_ELEVATED} !important;
            border: 1px solid {COLOR_BORDER_LIGHT} !important;
            color: {COLOR_TEXT_PRIMARY} !important;
            border-radius: 0.375rem !important;
            font-weight: 600 !important;
            font-size: 0.85rem !important;
            padding: 0.45rem 1rem !important;
            transition: all 0.15s ease !important;
        }}
        div.stButton > button:hover {{
            background-color: {COLOR_BORDER_LIGHT} !important;
            border-color: {COLOR_CYAN} !important;
            color: #FFFFFF !important;
        }}
        div.stButton > button:disabled {{
            opacity: 0.45 !important;
            cursor: not-allowed !important;
        }}

        /* Download Controls */
        div.stDownloadButton > button {{
            background-color: rgba(6, 182, 212, 0.10) !important;
            border: 1px solid {COLOR_CYAN} !important;
            color: #38BDF8 !important;
            border-radius: 0.375rem !important;
            font-weight: 600 !important;
            font-size: 0.85rem !important;
            transition: all 0.15s ease !important;
        }}
        div.stDownloadButton > button:hover {{
            background-color: rgba(6, 182, 212, 0.22) !important;
            color: #FFFFFF !important;
        }}

        /* Expanders */
        div[data-testid="stExpander"] {{
            background-color: {COLOR_SURFACE} !important;
            border: 1px solid {COLOR_BORDER} !important;
            border-radius: 0.5rem !important;
        }}
        div[data-testid="stExpander"] summary {{
            color: {COLOR_TEXT_PRIMARY} !important;
        }}
        div[data-testid="stExpander"] summary span {{
            color: {COLOR_TEXT_PRIMARY} !important;
        }}

        /* Tables & Dataframes */
        div[data-testid="stDataFrame"], div[data-testid="stTable"] {{
            border: 1px solid {COLOR_BORDER} !important;
            border-radius: 0.5rem !important;
            overflow: hidden !important;
        }}

        /* Operational Header & Subtitle Styles */
        .page-header-container {{
            margin-bottom: 1.25rem;
            padding-bottom: 0.75rem;
            border-bottom: 1px solid {COLOR_BORDER};
        }}
        .page-header-title {{
            font-size: 1.85rem;
            font-weight: 700;
            color: {COLOR_TEXT_PRIMARY};
            display: flex;
            align-items: center;
            gap: 0.6rem;
            letter-spacing: -0.02em;
            margin-bottom: 0.25rem;
        }}
        .page-header-subtitle {{
            font-size: 0.9rem;
            color: {COLOR_TEXT_SECONDARY};
            line-height: 1.45;
        }}
        .page-header-badge {{
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 700;
            padding: 0.15rem 0.55rem;
            border-radius: 9999px;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            background-color: rgba(6, 182, 212, 0.12);
            color: {COLOR_CYAN};
            border: 1px solid rgba(6, 182, 212, 0.3);
            margin-left: 0.5rem;
        }}

        /* Callout Box Helpers */
        .callout-box {{
            border-radius: 0.5rem;
            padding: 0.9rem 1.15rem;
            margin: 1rem 0;
            box-sizing: border-box;
        }}
        .callout-box-warning {{
            background-color: rgba(245, 158, 11, 0.08);
            border: 1px solid rgba(245, 158, 11, 0.3);
            border-left: 4px solid {COLOR_AMBER};
        }}
        .callout-box-critical {{
            background-color: rgba(239, 68, 68, 0.08);
            border: 1px solid rgba(239, 68, 68, 0.3);
            border-left: 4px solid {COLOR_RED};
        }}
        .callout-box-success {{
            background-color: rgba(16, 185, 129, 0.08);
            border: 1px solid rgba(16, 185, 129, 0.3);
            border-left: 4px solid {COLOR_GREEN};
        }}
        .callout-box-info {{
            background-color: rgba(6, 182, 212, 0.08);
            border: 1px solid rgba(6, 182, 212, 0.3);
            border-left: 4px solid {COLOR_CYAN};
        }}
        .callout-box-neutral {{
            background-color: {COLOR_SURFACE};
            border: 1px solid {COLOR_BORDER};
            border-left: 4px solid {COLOR_BORDER_LIGHT};
        }}

        .callout-title {{
            font-weight: 700;
            font-size: 0.85rem;
            letter-spacing: 0.03em;
            text-transform: uppercase;
            margin-bottom: 0.35rem;
        }}
        .callout-desc {{
            font-size: 0.875rem;
            color: {COLOR_TEXT_PRIMARY};
            line-height: 1.5;
        }}
        .callout-action {{
            font-size: 0.85rem;
            color: {COLOR_TEXT_SECONDARY};
            margin-top: 0.35rem;
        }}
        .callout-action b {{
            color: {COLOR_TEXT_PRIMARY};
        }}
    </style>
    """


# ==============================================================================
# 3. PLOTLY ENTERPRISE DARK THEME ENGINE
# ==============================================================================

def get_plotly_layout_dict(
    title: Optional[str] = None,
    height: Optional[int] = None,
    show_legend: bool = True,
) -> Dict[str, Any]:
    """Return dictionary of Plotly layout overrides for the enterprise dark theme."""
    layout: Dict[str, Any] = {
        "paper_bgcolor": COLOR_CANVAS,
        "plot_bgcolor": COLOR_SURFACE,
        "font": dict(
            family=FONT_FAMILY_PRIMARY,
            color=COLOR_TEXT_SECONDARY,
            size=12,
        ),
        "xaxis": dict(
            gridcolor=COLOR_BORDER,
            linecolor=COLOR_BORDER,
            tickcolor=COLOR_BORDER,
            tickfont=dict(color=COLOR_TEXT_MUTED, size=11, family=FONT_FAMILY_PRIMARY),
            title=dict(font=dict(color=COLOR_TEXT_SECONDARY, size=12, family=FONT_FAMILY_PRIMARY)),
            zerolinecolor=COLOR_BORDER,
        ),
        "yaxis": dict(
            gridcolor=COLOR_BORDER,
            linecolor=COLOR_BORDER,
            tickcolor=COLOR_BORDER,
            tickfont=dict(color=COLOR_TEXT_MUTED, size=11, family=FONT_FAMILY_PRIMARY),
            title=dict(font=dict(color=COLOR_TEXT_SECONDARY, size=12, family=FONT_FAMILY_PRIMARY)),
            zerolinecolor=COLOR_BORDER,
        ),
        "hoverlabel": dict(
            bgcolor=COLOR_ELEVATED,
            bordercolor=COLOR_BORDER_LIGHT,
            font=dict(color=COLOR_TEXT_PRIMARY, family=FONT_FAMILY_PRIMARY, size=12),
        ),
        "legend": dict(
            bgcolor="rgba(17, 24, 39, 0.85)",
            bordercolor=COLOR_BORDER,
            borderwidth=1,
            font=dict(color=COLOR_TEXT_SECONDARY, size=11, family=FONT_FAMILY_PRIMARY),
        ) if show_legend else dict(visible=False),
        "margin": dict(
            l=40,
            r=20,
            t=45 if title else 25,
            b=35,
        ),
    }

    if title:
        layout["title"] = dict(
            text=title,
            font=dict(color=COLOR_TEXT_PRIMARY, size=14, family=FONT_FAMILY_PRIMARY),
            x=0.01,
            xanchor="left",
        )

    if height is not None:
        layout["height"] = height

    return layout


def apply_plotly_theme(
    fig: go.Figure,
    height: Optional[int] = None,
    title: Optional[str] = None,
    show_legend: bool = True,
) -> go.Figure:
    """Apply the GridGuard Enterprise Dark theme to an existing Plotly Figure.
    
    Preserves all data traces, annotations, colorbars, and secondary axes
    while standardizing backgrounds, gridlines, fonts, tooltips, and margins.
    """
    chart_title = title if title is not None else (fig.layout.title.text if fig.layout.title else None)
    overrides = get_plotly_layout_dict(title=chart_title, height=height, show_legend=show_legend)
    
    fig.update_layout(**overrides)

    # Maintain secondary y-axis if configured
    if hasattr(fig.layout, "yaxis2") and fig.layout.yaxis2 is not None:
        fig.update_layout(
            yaxis2=dict(
                gridcolor=COLOR_BORDER,
                linecolor=COLOR_BORDER,
                tickcolor=COLOR_BORDER,
                tickfont=dict(color=COLOR_TEXT_MUTED, size=11, family=FONT_FAMILY_PRIMARY),
                title=dict(font=dict(color=COLOR_TEXT_SECONDARY, size=12, family=FONT_FAMILY_PRIMARY)),
                zerolinecolor=COLOR_BORDER,
            )
        )

    return fig
