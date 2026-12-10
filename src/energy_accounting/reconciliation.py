"""Distribution transformer energy balance reconciliation and anomaly diagnosis engine.

Coordinates feeder-level energy accounting, technical loss segregation,
residual discrepancy evaluation, and forensic operational recommendations.
"""

from datetime import datetime
import logging
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from src.energy_accounting.loss_calculator import (
    aggregate_downstream_readings,
    calculate_technical_losses,
)
from src.energy_accounting.schemas import (
    DownstreamAggregationSummary,
    ElectricalParameters,
    EnergyReconciliationResult,
    ReconciliationStatus,
    TechnicalLossMethod,
    TransformerMetadata,
)

logger = logging.getLogger(__name__)


def reconcile_energy(
    transformer_metadata: TransformerMetadata,
    transformer_input_kwh: Optional[float],
    downstream_readings_df: pd.DataFrame,
    window_start: str,
    window_end: str,
    electrical_params: Optional[ElectricalParameters] = None,
    threshold_discrepancy_pct: float = 10.0,
    threshold_residual_pct: float = 5.0,
    min_coverage_ratio: float = 0.85,
) -> EnergyReconciliationResult:
    """Reconcile transformer input energy with aggregated downstream consumer consumption.

    Args:
        transformer_metadata: Transformer specs and mapped consumer IDs.
        transformer_input_kwh: Measured energy at the transformer secondary meter (None if missing).
        downstream_readings_df: DataFrame with ['consumer_id', 'timestamp', 'consumption_value'].
        window_start: Start of reconciliation window (YYYY-MM-DD).
        window_end: End of reconciliation window (YYYY-MM-DD).
        electrical_params: Parameters for technical loss calculation (or None).
        threshold_discrepancy_pct: Discrepancy % above which review is flagged.
        threshold_residual_pct: Unexplained residual % above which NTL is suspected.
        min_coverage_ratio: Minimum ratio of active mapped meters required for valid balance.

    Returns:
        EnergyReconciliationResult dataclass containing audit findings and recommendations.

    FORENSIC PRINCIPLE:
        An unexplained residual discrepancy alone NEVER proves electricity theft.
        Legitimate technical drivers (unmetered utility auxiliary equipment, streetlighting,
        phase unbalance, and meter calibration errors) must be documented as competing hypotheses.
    """
    all_warnings: List[str] = []
    supporting_evidence: List[str] = []
    competing_hypotheses: List[str] = []

    # Calculate window duration
    try:
        d_start = datetime.strptime(window_start, "%Y-%m-%d").date()
        d_end = datetime.strptime(window_end, "%Y-%m-%d").date()
        window_days = (d_end - d_start).days + 1
        if window_days <= 0:
            raise ValueError(f"window_end ({window_end}) must be >= window_start ({window_start})")
    except Exception as exc:
        window_days = 1
        all_warnings.append(f"Invalid date window: {exc}. Defaulted to 1 day.")

    window_hours = float(window_days * 24.0)

    # 1. Aggregate downstream meter readings
    coverage = aggregate_downstream_readings(
        readings_df=downstream_readings_df,
        mapped_consumer_ids=transformer_metadata.consumer_ids,
        window_start=window_start,
        window_end=window_end,
        expected_days=window_days,
    )
    all_warnings.extend(coverage.warnings)

    metered_kwh = coverage.total_metered_kwh
    supporting_evidence.append(
        f"Total downstream metered energy across {coverage.active_consumers_counted} active meters: {metered_kwh:,.2f} kWh."
    )
    supporting_evidence.append(
        f"Downstream meter coverage: {coverage.meter_coverage_ratio * 100:.1f}% ({coverage.active_consumers_counted} of {coverage.total_consumers_mapped} mapped consumers)."
    )

    # 2. Check for missing transformer input energy
    if transformer_input_kwh is None:
        all_warnings.append("Transformer input energy measurement is completely unavailable.")
        return EnergyReconciliationResult(
            transformer_id=transformer_metadata.transformer_id,
            feeder_id=transformer_metadata.feeder_id,
            window_start=window_start,
            window_end=window_end,
            window_days=window_days,
            is_synthetic_data=transformer_metadata.is_synthetic_demonstration,
            transformer_input_kwh=None,
            downstream_metered_kwh=metered_kwh,
            measured_discrepancy_kwh=None,
            measured_discrepancy_pct=None,
            technical_loss_kwh=None,
            technical_loss_pct=None,
            technical_loss_method=TechnicalLossMethod.UNAVAILABLE,
            residual_loss_kwh=None,
            residual_loss_pct=None,
            status=ReconciliationStatus.INSUFFICIENT_DATA,
            status_rationale="Transformer input energy measurement is unavailable. Cannot calculate energy discrepancy.",
            supporting_evidence=supporting_evidence,
            competing_hypotheses=[
                "Substation/transformer RTU communication offline.",
                "Primary or secondary check meter not installed or uncommissioned.",
            ],
            recommended_action="Inspect transformer metering unit communication modem and verify check-meter commissioning.",
            coverage_summary=coverage,
            warnings=all_warnings,
        )

    supporting_evidence.append(
        f"Transformer input energy: {transformer_input_kwh:,.2f} kWh over {window_days} days."
    )

    # 3. Check for low consumer coverage
    if coverage.meter_coverage_ratio < min_coverage_ratio:
        all_warnings.append(
            f"Coverage ({coverage.meter_coverage_ratio * 100:.1f}%) is below minimum required threshold ({min_coverage_ratio * 100:.1f}%)."
        )
        return EnergyReconciliationResult(
            transformer_id=transformer_metadata.transformer_id,
            feeder_id=transformer_metadata.feeder_id,
            window_start=window_start,
            window_end=window_end,
            window_days=window_days,
            is_synthetic_data=transformer_metadata.is_synthetic_demonstration,
            transformer_input_kwh=transformer_input_kwh,
            downstream_metered_kwh=metered_kwh,
            measured_discrepancy_kwh=round(transformer_input_kwh - metered_kwh, 3),
            measured_discrepancy_pct=round(((transformer_input_kwh - metered_kwh) / transformer_input_kwh) * 100.0, 2)
            if transformer_input_kwh > 0 else 0.0,
            technical_loss_kwh=None,
            technical_loss_pct=None,
            technical_loss_method=TechnicalLossMethod.UNAVAILABLE,
            residual_loss_kwh=None,
            residual_loss_pct=None,
            status=ReconciliationStatus.INSUFFICIENT_DATA,
            status_rationale=f"Insufficient meter coverage ({coverage.meter_coverage_ratio * 100:.1f}% < {min_coverage_ratio * 100:.1f}%). Missing meters prevent defensible energy balance reconciliation.",
            supporting_evidence=supporting_evidence,
            competing_hypotheses=[
                "AMI mesh collector / gateway packet drops affecting unpolled downstream meters.",
                "Unindexed or re-assigned customer meters on adjacent feeder circuits.",
            ],
            recommended_action="Restore AMI gateway communication for unpolled meters before dispatching field inspection crews.",
            coverage_summary=coverage,
            warnings=all_warnings,
        )

    # 4. Calculate measured energy discrepancy
    discrepancy_kwh = round(transformer_input_kwh - metered_kwh, 3)
    if transformer_input_kwh > 0:
        discrepancy_pct = round((discrepancy_kwh / transformer_input_kwh) * 100.0, 2)
    elif transformer_input_kwh == 0 and metered_kwh == 0:
        discrepancy_pct = 0.0
    else:
        discrepancy_pct = -100.0

    supporting_evidence.append(
        f"Measured energy discrepancy: {discrepancy_kwh:,.2f} kWh ({discrepancy_pct:.2f}% of transformer infeed)."
    )

    # 5. Calculate technical losses (if parameters are provided)
    tech_loss_kwh, tech_loss_pct, tech_method, tech_warnings = calculate_technical_losses(
        transformer_input_kwh=transformer_input_kwh,
        window_hours=window_hours,
        electrical_params=electrical_params,
    )
    all_warnings.extend(tech_warnings)

    if tech_loss_kwh is not None:
        supporting_evidence.append(
            f"Estimated technical losses ({tech_method.value}): {tech_loss_kwh:,.2f} kWh ({tech_loss_pct:.2f}% of infeed)."
        )
        residual_kwh = round(discrepancy_kwh - tech_loss_kwh, 3)
        residual_pct = round((residual_kwh / transformer_input_kwh) * 100.0, 2) if transformer_input_kwh > 0 else 0.0
        supporting_evidence.append(
            f"Unexplained residual discrepancy: {residual_kwh:,.2f} kWh ({residual_pct:.2f}% of infeed)."
        )
    else:
        residual_kwh = None
        residual_pct = None
        supporting_evidence.append(
            "Technical losses cannot be estimated: circuit resistance and voltage/load factor parameters were not provided."
        )

    # 6. Formulate competing engineering hypotheses
    competing_hypotheses.extend([
        "Unmetered secondary bypass or direct tapping on downstream service lines.",
        "Unmetered utility auxiliary loads (e.g. streetlighting, traffic signaling, water booster pumps) fed from LV bus.",
        "Calibration drift, CT ratio misconfiguration, or phase angle error at transformer secondary meter.",
        "Elevated neutral current and phase imbalance causing higher actual copper heating losses than standard models predict.",
    ])

    # 7. Evaluate operational status and decision rules
    # Case A: Negative discrepancy (downstream consumption exceeds transformer input)
    if discrepancy_pct < -3.0:
        status = ReconciliationStatus.NEGATIVE_DISCREPANCY
        status_rationale = (
            f"Negative energy discrepancy detected ({discrepancy_pct:.2f}%). "
            f"Total downstream metered consumption ({metered_kwh:,.1f} kWh) exceeds transformer infeed ({transformer_input_kwh:,.1f} kWh)."
        )
        recommended_action = (
            "Inspect transformer secondary CT scaling factors and audit downstream consumer premises for unmetered rooftop solar reverse power injection."
        )

    # Case B: Significant residual loss with technical parameters available
    elif residual_kwh is not None and residual_pct is not None:
        if residual_pct > threshold_residual_pct:
            status = ReconciliationStatus.SUSPECTED_NON_TECHNICAL_LOSS
            status_rationale = (
                f"Elevated unexplained residual loss ({residual_pct:.2f}% > threshold {threshold_residual_pct:.1f}%). "
                f"Measured discrepancy is {discrepancy_pct:.2f}%, of which {tech_loss_pct:.2f}% is estimated technical line loss."
            )
            recommended_action = (
                "Dispatch field audit crew with clamp-on CT meter to inspect LV service drops, verify unmetered streetlighting taps, and review high-anomaly consumer meters."
            )
        else:
            status = ReconciliationStatus.BALANCED
            status_rationale = (
                f"Energy balance within acceptable operational tolerances. "
                f"Residual discrepancy ({residual_pct:.2f}%) is below threshold ({threshold_residual_pct:.1f}%)."
            )
            recommended_action = "Maintain standard periodic feeder monitoring. No immediate field intervention required."

    # Case C: Technical parameters unavailable, evaluate raw measured discrepancy
    else:
        if discrepancy_pct > threshold_discrepancy_pct:
            status = ReconciliationStatus.EXCESS_MEASURED_DISCREPANCY
            status_rationale = (
                f"Measured energy discrepancy ({discrepancy_pct:.2f}%) exceeds allowable threshold ({threshold_discrepancy_pct:.1f}%). "
                f"Technical losses cannot be segregated without circuit impedance data."
            )
            recommended_action = (
                "Conduct field verification of transformer metering calibration and measure feeder conductor resistance to segregate technical losses."
            )
        else:
            status = ReconciliationStatus.BALANCED
            status_rationale = (
                f"Measured energy discrepancy ({discrepancy_pct:.2f}%) is within standard tolerance ({threshold_discrepancy_pct:.1f}%)."
            )
            recommended_action = "Maintain routine periodic monitoring."

    return EnergyReconciliationResult(
        transformer_id=transformer_metadata.transformer_id,
        feeder_id=transformer_metadata.feeder_id,
        window_start=window_start,
        window_end=window_end,
        window_days=window_days,
        is_synthetic_data=transformer_metadata.is_synthetic_demonstration,
        transformer_input_kwh=transformer_input_kwh,
        downstream_metered_kwh=metered_kwh,
        measured_discrepancy_kwh=discrepancy_kwh,
        measured_discrepancy_pct=discrepancy_pct,
        technical_loss_kwh=tech_loss_kwh,
        technical_loss_pct=tech_loss_pct,
        technical_loss_method=tech_method,
        residual_loss_kwh=residual_kwh,
        residual_loss_pct=residual_pct,
        status=status,
        status_rationale=status_rationale,
        supporting_evidence=supporting_evidence,
        competing_hypotheses=competing_hypotheses,
        recommended_action=recommended_action,
        coverage_summary=coverage,
        warnings=all_warnings,
    )


def generate_synthetic_feeder_topology(
    sqlite_db_path: Optional[str] = None,
    max_meters_per_transformer: int = 15,
) -> List[Tuple[TransformerMetadata, float, pd.DataFrame]]:
    """Generate reproducible demonstration distribution transformer topologies coupled with real consumer readings.

    Creates three demonstration scenarios with real consumer readings:
    1. DT_NORTH_01 (BALANCED): Realistic 3.5% technical loss, nominal discrepancy.
    2. DT_NORTH_02 (SUSPECTED_NON_TECHNICAL_LOSS): 18.5% measured discrepancy, high residual loss.
    3. DT_NORTH_03 (INSUFFICIENT_DATA): Simulates communication blackout where 50% of meters have missing telemetry.

    Returns:
        List of (TransformerMetadata, simulated_input_kwh, consumer_readings_df).
    """
    import sqlite3
    from config.settings import get_settings

    settings = get_settings()
    db_file = sqlite_db_path or str(settings.sqlite_db_path)

    # Fetch real consumer IDs from the database
    consumer_ids: List[str] = []
    sample_readings: List[Dict[str, Any]] = []

    try:
        conn = sqlite3.connect(db_file)
        cur = conn.cursor()
        cur.execute("SELECT consumer_id FROM consumer_labels WHERE recorded_days >= 800 AND source_dataset = 'data.csv' LIMIT 30")
        rows = cur.fetchall()
        consumer_ids = [str(r[0]) for r in rows]

        if consumer_ids:
            placeholders = ",".join(["?"] * len(consumer_ids))
            cur.execute(
                f"""
                SELECT consumer_id, timestamp, consumption_value
                FROM standardized_consumption
                WHERE consumer_id IN ({placeholders}) AND consumption_value IS NOT NULL
                ORDER BY timestamp ASC
                LIMIT 5000
                """,
                consumer_ids,
            )
            data_rows = cur.fetchall()
            for r in data_rows:
                sample_readings.append({
                    "consumer_id": str(r[0]),
                    "timestamp": str(r[1]),
                    "consumption_value": float(r[2]),
                })
        conn.close()
    except Exception as exc:
        logger.warning("Could not query SQLite for feeder demonstration (%s). Using synthetic fallback.", exc)

    # Fallback synthetic readings if DB is unavailable or empty
    if not sample_readings:
        dates = pd.date_range("2015-01-01", periods=30, freq="D").strftime("%Y-%m-%d").tolist()
        consumer_ids = [f"CONS_{i:04d}" for i in range(1, 46)]
        np.random.seed(42)
        for cid in consumer_ids:
            base_load = np.random.uniform(5.0, 25.0)
            for d in dates:
                sample_readings.append({
                    "consumer_id": cid,
                    "timestamp": d,
                    "consumption_value": max(0.0, float(base_load + np.random.normal(0, 2.0))),
                })

    all_df = pd.DataFrame(sample_readings)

    # Use consumers actually present in the data
    active_cids = list(all_df["consumer_id"].unique())
    n_per_tx = max(5, len(active_cids) // 3)
    t1_cids = active_cids[:n_per_tx]
    t2_cids = active_cids[n_per_tx : 2 * n_per_tx]
    t3_cids = active_cids[2 * n_per_tx : 3 * n_per_tx]

    t1_df = all_df[all_df["consumer_id"].isin(t1_cids)].copy()
    t2_df = all_df[all_df["consumer_id"].isin(t2_cids)].copy()
    t3_df = all_df[all_df["consumer_id"].isin(t3_cids)].copy()

    # Scenario 1: DT_NORTH_01 (BALANCED)
    # Input equals metered sum + 3.8% technical loss
    t1_metered_sum = float(t1_df["consumption_value"].dropna().sum()) or 12000.0
    t1_input = round(t1_metered_sum * 1.038, 2)
    dt1 = TransformerMetadata(
        transformer_id="DT_NORTH_01",
        feeder_id="FEEDER_NORTH_01",
        rated_kva=250.0,
        primary_voltage_v=10000.0,
        secondary_voltage_v=400.0,
        phases=3,
        consumer_ids=t1_cids,
        is_synthetic_demonstration=True,
        description="Suburban Residential Circuit — Normal balanced technical operation.",
    )

    # Scenario 2: DT_NORTH_02 (SUSPECTED_NON_TECHNICAL_LOSS)
    # Significant unmetered gap: Input has ~18.5% surplus above metered sum
    t2_metered_sum = float(t2_df["consumption_value"].dropna().sum()) or 11500.0
    t2_input = round(t2_metered_sum * 1.225, 2)
    dt2 = TransformerMetadata(
        transformer_id="DT_NORTH_02",
        feeder_id="FEEDER_NORTH_01",
        rated_kva=315.0,
        primary_voltage_v=10000.0,
        secondary_voltage_v=400.0,
        phases=3,
        consumer_ids=t2_cids,
        is_synthetic_demonstration=True,
        description="Mixed Commercial/Residential — Elevated discrepancy with suspected non-technical loss.",
    )

    # Scenario 3: DT_NORTH_03 (INSUFFICIENT_DATA)
    # Drop half the consumers to simulate AMI communication dropout
    drop_count = max(1, len(t3_cids) // 2)
    t3_half_drop = t3_cids[:drop_count]
    t3_df_degraded = t3_df[~t3_df["consumer_id"].isin(t3_half_drop)].copy()
    t3_metered_sum = float(t3_df["consumption_value"].dropna().sum()) or 8000.0
    t3_input = round(t3_metered_sum * 1.05, 2)
    dt3 = TransformerMetadata(
        transformer_id="DT_NORTH_03",
        feeder_id="FEEDER_NORTH_02",
        rated_kva=160.0,
        primary_voltage_v=10000.0,
        secondary_voltage_v=400.0,
        phases=3,
        consumer_ids=t3_cids,
        is_synthetic_demonstration=True,
        description="Rural Feeder Spur — Severe AMI communication dropout (< 50% meter coverage).",
    )

    return [
        (dt1, t1_input, t1_df),
        (dt2, t2_input, t2_df),
        (dt3, t3_input, t3_df_degraded),
    ]
