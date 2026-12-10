"""Deterministic unit and regression tests for GridGuard AI energy accounting.

Verifies transformer/feeder energy reconciliation, technical loss calculations,
meter coverage auditing, data hygiene handling, and operational status rules
using hand-calculated verifiable test fixtures.
"""

from datetime import datetime
import unittest
import numpy as np
import pandas as pd

from src.energy_accounting.loss_calculator import (
    aggregate_downstream_readings,
    calculate_technical_losses,
)
from src.energy_accounting.reconciliation import (
    generate_synthetic_feeder_topology,
    reconcile_energy,
)
from src.energy_accounting.schemas import (
    DownstreamAggregationSummary,
    ElectricalParameters,
    EnergyReconciliationResult,
    ReconciliationStatus,
    TechnicalLossMethod,
    TransformerMetadata,
)


class TestEnergyAccounting(unittest.TestCase):
    """Test suite for distribution feeder and transformer energy accounting."""

    def setUp(self) -> None:
        """Create standard test fixtures."""
        self.dt_meta = TransformerMetadata(
            transformer_id="DT_TEST_01",
            feeder_id="FEEDER_TEST_A",
            rated_kva=200.0,
            primary_voltage_v=10000.0,
            secondary_voltage_v=400.0,
            phases=3,
            consumer_ids=["C1", "C2", "C3"],
            is_synthetic_demonstration=True,
            description="Test fixture transformer serving 3 consumers.",
        )

    def test_normal_energy_balance(self) -> None:
        """Verify normal energy balance where discrepancy is within allowable technical limits."""
        # 3 consumers over 2 days (2015-01-01 and 2015-01-02)
        # C1: 20 kWh, C2: 40 kWh, C3: 30 kWh -> Total metered = 90.0 kWh
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 10.0},
            {"consumer_id": "C1", "timestamp": "2015-01-02", "consumption_value": 10.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 20.0},
            {"consumer_id": "C2", "timestamp": "2015-01-02", "consumption_value": 20.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 15.0},
            {"consumer_id": "C3", "timestamp": "2015-01-02", "consumption_value": 15.0},
        ]
        df = pd.DataFrame(data)

        # Transformer input: 100.0 kWh
        # Measured discrepancy: 100.0 - 90.0 = 10.0 kWh (10.0%)
        # Empirical technical loss factor: 5.0% -> 5.0 kWh
        # Residual loss: 10.0 - 5.0 = 5.0 kWh (5.0%) -> Within 5.0% threshold
        params = ElectricalParameters(
            method=TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR,
            loss_factor_percent=5.0,
        )

        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=100.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-02",
            electrical_params=params,
            threshold_residual_pct=5.0,
        )

        self.assertEqual(res.status, ReconciliationStatus.BALANCED)
        self.assertEqual(res.downstream_metered_kwh, 90.0)
        self.assertEqual(res.measured_discrepancy_kwh, 10.0)
        self.assertEqual(res.measured_discrepancy_pct, 10.0)
        self.assertEqual(res.technical_loss_kwh, 5.0)
        self.assertEqual(res.residual_loss_kwh, 5.0)
        self.assertEqual(res.residual_loss_pct, 5.0)
        self.assertEqual(res.coverage_summary.meter_coverage_ratio, 1.0)
        self.assertIn("acceptable operational tolerances", res.status_rationale)

    def test_discrepancy_above_threshold_suspected_theft(self) -> None:
        """Verify elevated residual discrepancy triggers SUSPECTED_NON_TECHNICAL_LOSS."""
        # Total metered = 70.0 kWh
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 20.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 30.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 20.0},
        ]
        df = pd.DataFrame(data)

        # Input = 100.0 kWh -> Discrepancy = 30.0 kWh (30.0%)
        # Tech loss = 5.0 kWh -> Residual = 25.0 kWh (25.0% > 5.0%)
        params = ElectricalParameters(
            method=TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR,
            loss_factor_percent=5.0,
        )

        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=100.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
            electrical_params=params,
            threshold_residual_pct=5.0,
        )

        self.assertEqual(res.status, ReconciliationStatus.SUSPECTED_NON_TECHNICAL_LOSS)
        self.assertEqual(res.downstream_metered_kwh, 70.0)
        self.assertEqual(res.measured_discrepancy_kwh, 30.0)
        self.assertEqual(res.technical_loss_kwh, 5.0)
        self.assertEqual(res.residual_loss_kwh, 25.0)
        self.assertEqual(res.residual_loss_pct, 25.0)
        # Verify forensic principle: never claims theft alone as proven fact
        self.assertIn("Unmetered secondary bypass", str(res.competing_hypotheses))
        self.assertIn("Unmetered utility auxiliary loads", str(res.competing_hypotheses))

    def test_excess_discrepancy_without_electrical_parameters(self) -> None:
        """Verify behavior when electrical parameters are unavailable: flags EXCESS_MEASURED_DISCREPANCY."""
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 30.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 30.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 20.0},
        ]
        df = pd.DataFrame(data)

        # Metered = 80.0, Input = 100.0 -> Discrepancy = 20.0 (20.0% > 10.0%)
        # No electrical params
        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=100.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
            electrical_params=None,
            threshold_discrepancy_pct=10.0,
        )

        self.assertEqual(res.status, ReconciliationStatus.EXCESS_MEASURED_DISCREPANCY)
        self.assertIsNone(res.technical_loss_kwh)
        self.assertIsNone(res.residual_loss_kwh)
        self.assertEqual(res.technical_loss_method, TechnicalLossMethod.UNAVAILABLE)
        self.assertEqual(res.measured_discrepancy_pct, 20.0)

    def test_missing_transformer_input(self) -> None:
        """Verify that missing transformer input returns INSUFFICIENT_DATA."""
        df = pd.DataFrame([
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 10.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 15.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 20.0},
        ])

        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=None,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
        )

        self.assertEqual(res.status, ReconciliationStatus.INSUFFICIENT_DATA)
        self.assertIsNone(res.transformer_input_kwh)
        self.assertIsNone(res.measured_discrepancy_kwh)
        self.assertIn("unavailable", res.status_rationale.lower())

    def test_incomplete_meter_coverage(self) -> None:
        """Verify that low downstream consumer coverage (< 85%) returns INSUFFICIENT_DATA."""
        # Only C1 has readings out of 3 mapped consumers (coverage = 1/3 = 33.3% < 85%)
        df = pd.DataFrame([
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 10.0},
        ])

        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=100.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
            min_coverage_ratio=0.85,
        )

        self.assertEqual(res.status, ReconciliationStatus.INSUFFICIENT_DATA)
        self.assertAlmostEqual(res.coverage_summary.meter_coverage_ratio, 0.3333, places=3)
        self.assertIn("Insufficient meter coverage", res.status_rationale)

    def test_invalid_and_negative_readings(self) -> None:
        """Verify negative readings are quarantined from the energy sum and generate warnings."""
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 25.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": -15.0},  # Negative reading
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 20.0},
        ]
        df = pd.DataFrame(data)

        summary = aggregate_downstream_readings(
            readings_df=df,
            mapped_consumer_ids=["C1", "C2", "C3"],
            window_start="2015-01-01",
            window_end="2015-01-01",
        )

        # Negative reading excluded: 25.0 + 20.0 = 45.0 kWh
        self.assertEqual(summary.total_metered_kwh, 45.0)
        self.assertEqual(summary.negative_readings_count, 1)
        self.assertTrue(any("negative reading" in w.lower() for w in summary.warnings))

    def test_duplicate_readings_deduplication(self) -> None:
        """Verify duplicate consumer-day readings are deduplicated cleanly."""
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 10.0},
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 12.0},  # Duplicate C1
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 20.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 30.0},
        ]
        df = pd.DataFrame(data)

        summary = aggregate_downstream_readings(
            readings_df=df,
            mapped_consumer_ids=["C1", "C2", "C3"],
            window_start="2015-01-01",
            window_end="2015-01-01",
        )

        self.assertEqual(summary.duplicate_readings_count, 1)
        # Latest reading 12.0 + 20.0 + 30.0 = 62.0
        self.assertEqual(summary.total_metered_kwh, 62.0)

    def test_negative_discrepancy(self) -> None:
        """Verify that downstream consumption exceeding transformer input triggers NEGATIVE_DISCREPANCY."""
        data = [
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 40.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 40.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 30.0},
        ]
        df = pd.DataFrame(data)

        # Input: 100.0, Metered: 110.0 -> Discrepancy: -10.0 (-10.0%)
        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=100.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
        )

        self.assertEqual(res.status, ReconciliationStatus.NEGATIVE_DISCREPANCY)
        self.assertEqual(res.measured_discrepancy_kwh, -10.0)
        self.assertEqual(res.measured_discrepancy_pct, -10.0)
        self.assertIn("solar reverse", res.recommended_action.lower())

    def test_zero_transformer_input(self) -> None:
        """Verify handling of zero transformer input."""
        df = pd.DataFrame([
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 15.0},
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 15.0},
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 10.0},
        ])

        # Input: 0.0, Metered: 40.0 -> Negative discrepancy
        res = reconcile_energy(
            transformer_metadata=self.dt_meta,
            transformer_input_kwh=0.0,
            downstream_readings_df=df,
            window_start="2015-01-01",
            window_end="2015-01-01",
        )
        self.assertEqual(res.status, ReconciliationStatus.NEGATIVE_DISCREPANCY)

    def test_i2r_technical_loss_calculation(self) -> None:
        """Verify I²R physics-based technical loss calculation with explicit parameters."""
        # 1000 kWh delivered over 24 hours
        # P_avg = 1000 / 24 = 41.6667 kW
        # 3-phase, 400V, power factor = 0.90
        # I_avg = 41666.67 / (sqrt(3) * 400 * 0.90) = 66.823 A
        # R_eq = 0.05 Ohms
        # P_loss = 3 * (66.823)^2 * 0.05 / 1000 = 0.6698 kW
        # E_loss = 0.6698 * 24 = 16.075 kWh (~1.61%)
        params = ElectricalParameters(
            method=TechnicalLossMethod.EQUIVALENT_RESISTANCE,
            r_ohm=0.05,
            nominal_voltage_v=400.0,
            power_factor=0.90,
            phases=3,
        )

        loss_kwh, loss_pct, method, warnings = calculate_technical_losses(
            transformer_input_kwh=1000.0,
            window_hours=24.0,
            electrical_params=params,
        )

        self.assertEqual(method, TechnicalLossMethod.EQUIVALENT_RESISTANCE)
        self.assertIsNotNone(loss_kwh)
        self.assertAlmostEqual(loss_kwh, 16.075, delta=0.1)
        self.assertAlmostEqual(loss_pct, 1.61, delta=0.1)
        self.assertEqual(len(warnings), 0)

    def test_boundary_and_invalid_electrical_parameters(self) -> None:
        """Verify boundary safeguards when invalid electrical parameters are passed."""
        # Negative resistance
        params_neg_r = ElectricalParameters(
            method=TechnicalLossMethod.EQUIVALENT_RESISTANCE,
            r_ohm=-0.5,
            nominal_voltage_v=400.0,
        )
        loss_kwh, _, method, warnings = calculate_technical_losses(
            transformer_input_kwh=100.0,
            window_hours=24.0,
            electrical_params=params_neg_r,
        )
        self.assertIsNone(loss_kwh)
        self.assertEqual(method, TechnicalLossMethod.UNAVAILABLE)
        self.assertTrue(any("r_ohm" in w for w in warnings))

        # Empirical factor above 50%
        params_high_factor = ElectricalParameters(
            method=TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR,
            loss_factor_percent=75.0,
        )
        loss_kwh2, _, method2, warnings2 = calculate_technical_losses(
            transformer_input_kwh=100.0,
            window_hours=24.0,
            electrical_params=params_high_factor,
        )
        self.assertIsNone(loss_kwh2)
        self.assertEqual(method2, TechnicalLossMethod.UNAVAILABLE)

    def test_mismatched_time_windows(self) -> None:
        """Verify that readings outside the target window are excluded from reconciliation."""
        data = [
            {"consumer_id": "C1", "timestamp": "2014-12-31", "consumption_value": 99.0},  # Before window
            {"consumer_id": "C1", "timestamp": "2015-01-01", "consumption_value": 10.0},  # In window
            {"consumer_id": "C2", "timestamp": "2015-01-01", "consumption_value": 20.0},  # In window
            {"consumer_id": "C3", "timestamp": "2015-01-01", "consumption_value": 30.0},  # In window
            {"consumer_id": "C3", "timestamp": "2015-01-02", "consumption_value": 99.0},  # After window
        ]
        df = pd.DataFrame(data)

        summary = aggregate_downstream_readings(
            readings_df=df,
            mapped_consumer_ids=["C1", "C2", "C3"],
            window_start="2015-01-01",
            window_end="2015-01-01",
        )

        # Only 10 + 20 + 30 = 60.0 kWh included
        self.assertEqual(summary.total_metered_kwh, 60.0)
        self.assertEqual(summary.valid_readings_count, 3)

    def test_synthetic_feeder_topology_generator(self) -> None:
        """Verify that the synthetic demonstration generator returns valid populated scenarios."""
        scenarios = generate_synthetic_feeder_topology(sqlite_db_path="database/gridguard.db")
        self.assertEqual(len(scenarios), 3)

        for dt_meta, sim_input, df_readings in scenarios:
            self.assertIsInstance(dt_meta, TransformerMetadata)
            self.assertTrue(dt_meta.is_synthetic_demonstration)
            self.assertGreater(sim_input, 0.0)
            self.assertGreater(len(dt_meta.consumer_ids), 0)
            self.assertFalse(df_readings.empty)


if __name__ == "__main__":
    unittest.main()

