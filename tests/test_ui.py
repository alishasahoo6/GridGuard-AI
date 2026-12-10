"""Unit tests for GridGuard AI UI theme tokens, components, and Plotly styling.

Phase 9.2: Presentation Layer Test Suite.
"""

import unittest
import plotly.graph_objects as go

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
    THEME_TOKENS,
    apply_plotly_theme,
    callout_banner,
    consumer_identification_header,
    get_global_css,
    get_plotly_layout_dict,
    metric_card,
    section_header,
    status_badge,
)


class TestUIThemeAndTokens(unittest.TestCase):
    """Verify color tokens and design system constants."""

    def test_theme_tokens_presence_and_format(self):
        """Ensure all approved color tokens are defined as valid uppercase hex colors."""
        expected_keys = [
            "canvas",
            "surface",
            "elevated",
            "border",
            "text_primary",
            "text_secondary",
            "text_muted",
            "cyan",
            "green",
            "amber",
            "red",
            "blue",
        ]
        for key in expected_keys:
            self.assertIn(key, THEME_TOKENS)
            val = THEME_TOKENS[key]
            self.assertTrue(val.startswith("#"), f"Token {key} ({val}) must be a valid hex color.")
            self.assertIn(len(val), [4, 7], f"Token {key} ({val}) length must be 4 or 7 chars.")

    def test_specific_token_values(self):
        """Verify the exact values approved in the design specification."""
        self.assertEqual(COLOR_CANVAS, "#0B0F17")
        self.assertEqual(COLOR_SURFACE, "#111827")
        self.assertEqual(COLOR_ELEVATED, "#1E293B")
        self.assertEqual(COLOR_BORDER, "#1E293B")
        self.assertEqual(COLOR_TEXT_PRIMARY, "#F8FAFC")
        self.assertEqual(COLOR_TEXT_SECONDARY, "#94A3B8")
        self.assertEqual(COLOR_TEXT_MUTED, "#64748B")
        self.assertEqual(COLOR_CYAN, "#06B6D4")
        self.assertEqual(COLOR_GREEN, "#10B981")
        self.assertEqual(COLOR_AMBER, "#F59E0B")
        self.assertEqual(COLOR_RED, "#EF4444")
        self.assertEqual(COLOR_BLUE, "#3B82F6")

    def test_global_css_generation(self):
        """Ensure get_global_css generates valid CSS rules with the approved palette."""
        css = get_global_css()
        self.assertIsInstance(css, str)
        self.assertIn("<style>", css)
        self.assertIn("</style>", css)
        self.assertIn(COLOR_CANVAS, css)
        self.assertIn(COLOR_SURFACE, css)
        self.assertIn("div[data-testid=\"stMetric\"]", css)
        self.assertIn("GRID OPERATIONS & DISPATCH", css)
        self.assertIn("ANALYTICS & BENCHMARKING", css)
        self.assertIn("GOVERNANCE & INFRASTRUCTURE", css)


class TestPlotlyTheme(unittest.TestCase):
    """Verify Plotly figure dark theme styling."""

    def test_apply_plotly_theme_preserves_traces(self):
        """Ensure apply_plotly_theme updates backgrounds and fonts while preserving traces."""
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[1, 2, 3], y=[10, 20, 30], mode="lines", name="Telemetry"))
        
        updated = apply_plotly_theme(fig, height=350, title="Test Energy Balance", show_legend=True)
        
        self.assertEqual(len(updated.data), 1)
        self.assertEqual(list(updated.data[0].x), [1, 2, 3])
        self.assertEqual(updated.layout.paper_bgcolor, COLOR_CANVAS)
        self.assertEqual(updated.layout.plot_bgcolor, COLOR_SURFACE)
        self.assertEqual(updated.layout.height, 350)
        self.assertEqual(updated.layout.title.text, "Test Energy Balance")
        self.assertEqual(updated.layout.title.font.color, COLOR_TEXT_PRIMARY)
        self.assertEqual(updated.layout.xaxis.gridcolor, COLOR_BORDER)
        self.assertEqual(updated.layout.yaxis.gridcolor, COLOR_BORDER)


class TestPresentationComponents(unittest.TestCase):
    """Verify reusable presentation helpers."""

    def test_status_badge_variants(self):
        """Ensure status_badge produces appropriate HTML colors for various statuses."""
        crit_badge = status_badge("CRITICAL", status="critical")
        self.assertIn(COLOR_RED, crit_badge)
        self.assertIn("CRITICAL", crit_badge)

        warn_badge = status_badge("WARNING", status="warning")
        self.assertIn(COLOR_AMBER, warn_badge)

        success_badge = status_badge("BALANCED", status="balanced")
        self.assertIn(COLOR_GREEN, success_badge)

        info_badge = status_badge("INFO", status="info")
        self.assertIn(COLOR_CYAN, info_badge)

    def test_callout_banner_rendering(self):
        """Ensure callout_banner generates properly tagged HTML structures."""
        # Using a dummy mock container to capture calls
        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        callout_banner(
            title="SYSTEM ADVISORY",
            message="Transformer technical losses computed.",
            status="warning",
            action_label="Recommended Action",
            action_text="Dispatch thermal probe",
            container=mock,
        )
        self.assertIn("SYSTEM ADVISORY", mock.html)
        self.assertIn("Transformer technical losses computed.", mock.html)
        self.assertIn("Recommended Action:", mock.html)
        self.assertIn("Dispatch thermal probe", mock.html)
        self.assertIn("callout-box-warning", mock.html)

        # Ensure no line is indented with >= 4 spaces (preventing markdown code block interpretation)
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        # Ensure balanced HTML tags
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_metric_card_rendering(self):
        """Ensure metric_card generates expected dark styling and accent borders."""
        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        metric_card(
            label="Anomaly Score",
            value="0.9421",
            delta="CRITICAL",
            delta_color="inverse",
            subtext="Threshold: 0.50",
            border_color=COLOR_RED,
            container=mock,
        )
        self.assertIn("Anomaly Score", mock.html)
        self.assertIn("0.9421", mock.html)
        self.assertIn("CRITICAL", mock.html)
        self.assertIn(COLOR_RED, mock.html)

        # Ensure no line is indented with >= 4 spaces (preventing markdown code block interpretation)
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        # Ensure balanced HTML tags
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_section_header_rendering(self):
        """Ensure section_header produces title, subtitle, and badge."""
        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        section_header(
            title="Grid Energy Accounting",
            subtitle="Macroscopic feeder balance reconciliation",
            badge="Grid Operations",
            container=mock,
        )
        self.assertIn("Grid Energy Accounting", mock.html)
        self.assertIn("Macroscopic feeder balance reconciliation", mock.html)
        self.assertIn("Grid Operations", mock.html)

    def test_consumer_identification_header_rendering(self):
        """Ensure consumer_identification_header renders meter ID, badges, and case details."""
        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        consumer_identification_header(
            consumer_id="CONS_TEST_931",
            priority="CRITICAL",
            dataset="data.csv",
            case_id="GG-INV-999",
            observation_window="2014-2016",
            candidate_label=1.0,
            container=mock,
        )
        self.assertIn("CONS_TEST_931", mock.html)
        self.assertIn("CRITICAL PRIORITY", mock.html)
        self.assertIn("SOURCE: data.csv", mock.html)
        self.assertIn("CASE: GG-INV-999", mock.html)
        self.assertIn("WINDOW: 2014-2016", mock.html)
        self.assertIn("BENCHMARK POSITIVE (1.0)", mock.html)

        # Check markdown code block prevention and tag balance
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_streaming_monitoring_header_rendering(self):
        """Ensure streaming_monitoring_header renders virtual IoT badges, status, and target."""
        from src.ui import streaming_monitoring_header

        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        streaming_monitoring_header(
            environment_name="Virtual IoT Telemetry Sandbox",
            simulation_status="STREAMING ACTIVE",
            active_scenario="SUSTAINED_DROP",
            target_consumer="SIM_CONS_001",
            current_date="2026-01-15",
            current_step=15,
            feeder_id="FEEDER_NORTH_01",
            container=mock,
        )
        self.assertIn("SIM_CONS_001", mock.html)
        self.assertIn("STATUS: STREAMING ACTIVE", mock.html)
        self.assertIn("SCENARIO: SUSTAINED_DROP", mock.html)
        self.assertIn("FEEDER: FEEDER_NORTH_01", mock.html)
        self.assertIn("SIMULATED TELEMETRY: SYNTHETIC DATA", mock.html)
        self.assertIn("Day 15 • Date: 2026-01-15", mock.html)
        self.assertIn("Virtual IoT Telemetry Sandbox", mock.html)

        # Check markdown code block prevention and tag balance
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_transformer_identification_header_rendering(self):
        """Ensure transformer_identification_header renders transformer ID, badges, and specs."""
        from src.ui import transformer_identification_header

        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        transformer_identification_header(
            transformer_id="DT_TEST_932",
            feeder_id="FEEDER_NORTH_01",
            status="BALANCED",
            observation_window="2015-01-01 to 2015-01-30",
            data_provenance="AMI Sample + Bulk Secondary",
            is_synthetic=True,
            rated_kva=250.0,
            phases=3,
            description="Suburban Residential Circuit — Normal balanced technical operation.",
            container=mock,
        )
        self.assertIn("DT_TEST_932", mock.html)
        self.assertIn("FEEDER: FEEDER_NORTH_01", mock.html)
        self.assertIn("BALANCED", mock.html)
        self.assertIn("DEMO: SYNTHETIC TOPOLOGY", mock.html)
        self.assertIn("250 kVA", mock.html)
        self.assertIn("3-Phase", mock.html)
        self.assertIn("WINDOW: 2015-01-01 to 2015-01-30", mock.html)
        self.assertIn("Suburban Residential Circuit", mock.html)

        # Check markdown code block prevention and tag balance
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_model_benchmark_header_rendering(self):
        """Ensure model_benchmark_header renders model metadata, badges, and class distribution."""
        from src.ui import model_benchmark_header

        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        model_benchmark_header(
            model_name="Isolation Forest (iforest_v1.0)",
            algorithm_type="Unsupervised Isolation Forest Ensemble",
            dataset_name="Dataset A (data.csv)",
            split_name="15% Stratified Test Holdout",
            total_evaluated=6356,
            actual_positives=542,
            actual_negatives=5814,
            positive_ratio=0.0853,
            run_timestamp="2026-10-28T16:12:29",
            optimal_threshold=0.20,
            container=mock,
        )
        self.assertIn("Isolation Forest (iforest_v1.0)", mock.html)
        self.assertIn("Unsupervised Isolation Forest Ensemble", mock.html)
        self.assertIn("RESEARCH PROXY LABELS", mock.html)
        self.assertIn("SPLIT: 15% Stratified Test Holdout", mock.html)
        self.assertIn("DATASET: Dataset A (data.csv)", mock.html)
        self.assertIn("6,356 Consumers", mock.html)
        self.assertIn("Positives: 542 (8.53%)", mock.html)
        self.assertIn("Negatives: 5,814", mock.html)
        self.assertIn("DEPLOYED THRESHOLD: 0.20", mock.html)

        # Check markdown code block prevention and tag balance
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))

    def test_dispatch_audit_header_rendering(self):
        """Ensure dispatch_audit_header renders audit metadata, badges, and workload reduction."""
        from src.ui import dispatch_audit_header

        class MockContainer:
            def __init__(self):
                self.html = ""
            def markdown(self, body, unsafe_allow_html=False):
                self.html += body

        mock = MockContainer()
        dispatch_audit_header(
            dataset_name="Dataset A (data.csv)",
            split_name="15% Stratified Test Holdout",
            total_evaluated=6356,
            raw_flagged_count=2496,
            dispatched_shortlist_count=273,
            workload_reduction_pct=89.06,
            deployed_threshold=0.20,
            container=mock,
        )
        self.assertIn("FALSE-POSITIVE AUDIT & OPERATIONAL DISPATCH WORKSPACE", mock.html)
        self.assertIn("BENCHMARK PROXY LABELS", mock.html)
        self.assertIn("SPLIT: 15% Stratified Test Holdout", mock.html)
        self.assertIn("DATASET: Dataset A (data.csv)", mock.html)
        self.assertIn("RAW THRESHOLD: τ = 0.20", mock.html)
        self.assertIn("WORKLOAD REDUCTION: -89.1%", mock.html)
        self.assertIn("6,356 Consumers", mock.html)
        self.assertIn("2,496", mock.html)
        self.assertIn("273", mock.html)

        # Check markdown code block prevention and tag balance
        for line in mock.html.splitlines():
            if line.strip():
                self.assertFalse(line.startswith("    "), "HTML lines must not have >= 4 leading spaces.")
        self.assertEqual(mock.html.count("<div"), mock.html.count("</div>"))



class TestNavigationArchitecture(unittest.TestCase):
    """Verify that app.py navigation architecture meets Phase 9.2 specifications."""

    def test_navigation_destinations_and_domains(self):
        """Verify that all seven destinations exist and map cleanly across the 3 operational domains."""
        from src.ui import (
            DEST_DOSSIER,
            DEST_ENERGY_ACCOUNTING,
            DEST_STREAMING,
            DEST_FP_AUDIT,
            DEST_MODEL_BENCHMARK,
            DEST_DATA_HEALTH,
            DEST_EXPORTS,
            NAVIGATION_DESTINATIONS,
            DOMAIN_OPERATIONS,
            DOMAIN_ANALYTICS,
            DOMAIN_GOVERNANCE,
            DOMAIN_MAPPINGS,
            DESTINATION_TO_DOMAIN,
        )

        expected_destinations = [
            "Consumer Investigation Dossier",
            "Grid Energy Accounting",
            "Virtual IoT Streaming Monitor",
            "False-Positive & Dispatch Audit",
            "Model Performance Benchmark",
            "System Architecture & Data Health",
            "Operational Export Archive",
        ]

        self.assertEqual(len(NAVIGATION_DESTINATIONS), 7)
        self.assertEqual(NAVIGATION_DESTINATIONS, expected_destinations)

        # Confirm exact constant bindings
        self.assertEqual(DEST_DOSSIER, "Consumer Investigation Dossier")
        self.assertEqual(DEST_ENERGY_ACCOUNTING, "Grid Energy Accounting")
        self.assertEqual(DEST_STREAMING, "Virtual IoT Streaming Monitor")
        self.assertEqual(DEST_FP_AUDIT, "False-Positive & Dispatch Audit")
        self.assertEqual(DEST_MODEL_BENCHMARK, "Model Performance Benchmark")
        self.assertEqual(DEST_DATA_HEALTH, "System Architecture & Data Health")
        self.assertEqual(DEST_EXPORTS, "Operational Export Archive")

        # Confirm domain mappings
        self.assertEqual(DOMAIN_MAPPINGS[DOMAIN_OPERATIONS], [DEST_DOSSIER, DEST_ENERGY_ACCOUNTING, DEST_STREAMING])
        self.assertEqual(DOMAIN_MAPPINGS[DOMAIN_ANALYTICS], [DEST_FP_AUDIT, DEST_MODEL_BENCHMARK])
        self.assertEqual(DOMAIN_MAPPINGS[DOMAIN_GOVERNANCE], [DEST_DATA_HEALTH, DEST_EXPORTS])

        # Confirm emoji-free compact labels
        for dest in NAVIGATION_DESTINATIONS:
            self.assertFalse(any(ord(char) > 127 for char in dest), f"Destination '{dest}' should not contain emojis.")


if __name__ == "__main__":
    unittest.main()
