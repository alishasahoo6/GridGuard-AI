"""Technical loss calculation and downstream smart-meter aggregation engine.

Provides mathematically grounded electrical engineering algorithms for technical
loss estimation and downstream telemetry data aggregation with data quality safeguards.
"""

import math
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
import pandas as pd

from src.energy_accounting.schemas import (
    DownstreamAggregationSummary,
    ElectricalParameters,
    TechnicalLossMethod,
)


def calculate_technical_losses(
    transformer_input_kwh: Optional[float],
    window_hours: float,
    electrical_params: Optional[ElectricalParameters],
) -> Tuple[Optional[float], Optional[float], TechnicalLossMethod, List[str]]:
    """Estimate distribution line and transformer core/copper technical losses.

    Args:
        transformer_input_kwh: Total energy delivered into the transformer (kWh).
        window_hours: Duration of the observation window in hours (e.g. 24 hours * days).
        electrical_params: Physical circuit parameters or empirical factor.

    Returns:
        (technical_loss_kwh, technical_loss_pct, method_used, warnings)

    FORENSIC PRINCIPLE:
        Do not claim I²R technical losses can be calculated accurately without
        verified circuit resistance, operating voltage, power factor, and time duration.
        If parameters are unavailable or incomplete, returns (None, None, UNAVAILABLE, ...).
    """
    warnings: List[str] = []

    if transformer_input_kwh is None or transformer_input_kwh <= 0:
        return (None, None, TechnicalLossMethod.UNAVAILABLE, ["Transformer input energy is zero or unavailable."])

    if electrical_params is None or electrical_params.method == TechnicalLossMethod.UNAVAILABLE:
        return (
            None,
            None,
            TechnicalLossMethod.UNAVAILABLE,
            ["Technical losses cannot be computed: conductor resistance, circuit topology, and load factor data are absent."],
        )

    # --------------------------------------------------------------------------
    # Method 1: Empirical Distribution Loss Factor (Utility Benchmark)
    # --------------------------------------------------------------------------
    if electrical_params.method == TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR:
        factor_pct = electrical_params.loss_factor_percent
        if factor_pct is None or factor_pct < 0 or factor_pct > 50.0:
            return (
                None,
                None,
                TechnicalLossMethod.UNAVAILABLE,
                [f"Invalid empirical technical loss factor: {factor_pct}% (must be 0.0% to 50.0%)."],
            )

        loss_kwh = round((factor_pct / 100.0) * transformer_input_kwh, 3)
        return (loss_kwh, round(factor_pct, 2), TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR, warnings)

    # --------------------------------------------------------------------------
    # Method 2: Equivalent Conductor Resistance & Current Model (I²R Physics)
    # --------------------------------------------------------------------------
    if electrical_params.method == TechnicalLossMethod.EQUIVALENT_RESISTANCE:
        r_ohm = electrical_params.r_ohm
        v_nom = electrical_params.nominal_voltage_v
        pf = electrical_params.power_factor
        phases = electrical_params.phases

        # Validate electrical inputs
        if r_ohm is None or r_ohm <= 0:
            warnings.append("Equivalent resistance (r_ohm) must be positive.")
        if v_nom is None or v_nom <= 0:
            warnings.append("Nominal voltage (nominal_voltage_v) must be positive.")
        if pf is None or pf <= 0 or pf > 1.0:
            warnings.append("Power factor must be between 0.0 and 1.0.")
        if window_hours <= 0:
            warnings.append("Window hours must be greater than zero.")

        if warnings:
            return (None, None, TechnicalLossMethod.UNAVAILABLE, warnings)

        # Average active power (kW)
        p_avg_kw = transformer_input_kwh / window_hours

        # Estimate average RMS current (Amperes)
        if phases == 3:
            # 3-phase line-to-line voltage: P = sqrt(3) * V_LL * I * pf
            i_avg = (p_avg_kw * 1000.0) / (math.sqrt(3.0) * v_nom * pf)
            # 3-phase I²R copper loss: P_loss = 3 * I² * R
            p_loss_kw = (3.0 * (i_avg ** 2) * r_ohm) / 1000.0
        else:
            # Single-phase line-to-neutral: P = V_LN * I * pf
            i_avg = (p_avg_kw * 1000.0) / (v_nom * pf)
            # Loop loss (phase + neutral): P_loss = 2 * I² * R
            p_loss_kw = (2.0 * (i_avg ** 2) * r_ohm) / 1000.0

        loss_kwh = round(p_loss_kw * window_hours, 3)
        loss_pct = round((loss_kwh / transformer_input_kwh) * 100.0, 2)

        # Boundary sanity check
        if loss_kwh > transformer_input_kwh:
            warnings.append(
                f"Computed technical loss ({loss_kwh:.1f} kWh) exceeds total transformer input ({transformer_input_kwh:.1f} kWh). Circuit resistance may be overestimated."
            )
            loss_kwh = transformer_input_kwh
            loss_pct = 100.0

        return (loss_kwh, loss_pct, TechnicalLossMethod.EQUIVALENT_RESISTANCE, warnings)

    return (None, None, TechnicalLossMethod.UNAVAILABLE, ["Unknown technical loss method."])


def aggregate_downstream_readings(
    readings_df: pd.DataFrame,
    mapped_consumer_ids: List[str],
    window_start: Optional[str] = None,
    window_end: Optional[str] = None,
    expected_days: Optional[int] = None,
) -> DownstreamAggregationSummary:
    """Aggregate downstream consumer smart-meter consumption with data quality auditing.

    Args:
        readings_df: DataFrame with ['consumer_id', 'timestamp', 'consumption_value']
                     (optionally with 'data_quality_flags').
        mapped_consumer_ids: Complete set of consumer identifiers mapped to this transformer.
        window_start: Start date string (YYYY-MM-DD). If None, inferred from min(timestamp).
        window_end: End date string (YYYY-MM-DD). If None, inferred from max(timestamp).
        expected_days: Expected number of calendar days in observation window.

    Returns:
        DownstreamAggregationSummary with total energy, coverage metrics, and hygiene warnings.
    """
    warnings: List[str] = []
    mapped_set = set(str(cid).strip() for cid in mapped_consumer_ids if str(cid).strip())
    total_mapped = len(mapped_set)

    if total_mapped == 0:
        return DownstreamAggregationSummary(
            total_consumers_mapped=0,
            active_consumers_counted=0,
            expected_readings_count=0,
            valid_readings_count=0,
            missing_readings_count=0,
            zero_readings_count=0,
            negative_readings_count=0,
            duplicate_readings_count=0,
            meter_coverage_ratio=0.0,
            reading_completeness_ratio=0.0,
            total_metered_kwh=0.0,
            warnings=["No downstream consumers mapped to this transformer."],
        )

    if readings_df.empty:
        return DownstreamAggregationSummary(
            total_consumers_mapped=total_mapped,
            active_consumers_counted=0,
            expected_readings_count=total_mapped * (expected_days or 1),
            valid_readings_count=0,
            missing_readings_count=total_mapped * (expected_days or 1),
            zero_readings_count=0,
            negative_readings_count=0,
            duplicate_readings_count=0,
            meter_coverage_ratio=0.0,
            reading_completeness_ratio=0.0,
            total_metered_kwh=0.0,
            warnings=["Downstream consumption dataset is completely empty."],
        )

    # Standardize DataFrame
    df = readings_df.copy()
    df["consumer_id"] = df["consumer_id"].astype(str).str.strip()
    df["timestamp"] = df["timestamp"].astype(str).str.slice(0, 10)

    # Filter to mapped consumers
    df = df[df["consumer_id"].isin(mapped_set)]

    # Temporal window filtering
    if window_start:
        df = df[df["timestamp"] >= window_start]
    if window_end:
        df = df[df["timestamp"] <= window_end]

    # Calculate expected days if not provided
    if expected_days is None or expected_days <= 0:
        if not df.empty:
            unique_dates = df["timestamp"].unique()
            expected_days = max(1, len(unique_dates))
        else:
            expected_days = 1

    expected_readings = total_mapped * expected_days

    # Detect duplicate readings (same consumer and timestamp)
    dups_mask = df.duplicated(subset=["consumer_id", "timestamp"], keep="last")
    duplicate_count = int(dups_mask.sum())
    if duplicate_count > 0:
        warnings.append(f"Deduplicated {duplicate_count} conflicting consumer-day readings (kept latest).")
        df = df[~dups_mask]

    # Audit reading values
    val_series = pd.to_numeric(df["consumption_value"], errors="coerce")
    
    null_count = int(val_series.isna().sum())
    neg_count = int((val_series < 0).sum())
    zero_count = int((val_series == 0.0).sum())
    
    # Valid readings are non-null and non-negative
    valid_mask = val_series.notna() & (val_series >= 0.0)
    valid_count = int(valid_mask.sum())
    
    if neg_count > 0:
        warnings.append(
            f"Encountered {neg_count} invalid negative reading(s) (quarantined from energy sum)."
        )

    total_metered_kwh = float(round(val_series[valid_mask].sum(), 3))

    # Calculate consumer coverage
    consumers_with_valid = set(df.loc[valid_mask, "consumer_id"].unique())
    active_count = len(consumers_with_valid)
    coverage_ratio = round(active_count / total_mapped, 4) if total_mapped > 0 else 0.0

    # Total missing reading slots: expected minus (valid + zero + negative)
    actual_records = len(df)
    missing_slots = max(0, expected_readings - actual_records) + null_count
    completeness_ratio = round(valid_count / expected_readings, 4) if expected_readings > 0 else 0.0

    # Coverage warnings
    missing_consumers_count = total_mapped - active_count
    if missing_consumers_count > 0:
        warnings.append(
            f"{missing_consumers_count} mapped consumer(s) have zero valid readings in this window."
        )

    if coverage_ratio < 0.85:
        warnings.append(
            f"Low downstream meter coverage ({coverage_ratio * 100:.1f}% < 85.0%). Discrepancy analysis may be severely skewed."
        )

    return DownstreamAggregationSummary(
        total_consumers_mapped=total_mapped,
        active_consumers_counted=active_count,
        expected_readings_count=expected_readings,
        valid_readings_count=valid_count,
        missing_readings_count=missing_slots,
        zero_readings_count=zero_count,
        negative_readings_count=neg_count,
        duplicate_readings_count=duplicate_count,
        meter_coverage_ratio=coverage_ratio,
        reading_completeness_ratio=completeness_ratio,
        total_metered_kwh=total_metered_kwh,
        warnings=warnings,
    )

