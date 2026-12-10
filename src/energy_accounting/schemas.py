"""Data schemas and domain models for distribution feeder and transformer energy accounting.

Defines schemas for transformer metadata, electrical circuit parameters,
energy measurement inputs, and comprehensive reconciliation results.
"""

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ReconciliationStatus(str, Enum):
    """Operational energy balance status classification."""
    BALANCED = "BALANCED"
    SUSPECTED_NON_TECHNICAL_LOSS = "SUSPECTED_NON_TECHNICAL_LOSS"
    EXCESS_MEASURED_DISCREPANCY = "EXCESS_MEASURED_DISCREPANCY"
    NEGATIVE_DISCREPANCY = "NEGATIVE_DISCREPANCY"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    DATA_QUALITY_ALERT = "DATA_QUALITY_ALERT"


class TechnicalLossMethod(str, Enum):
    """Documented engineering methods for estimating technical line losses."""
    EMPIRICAL_LOSS_FACTOR = "EMPIRICAL_LOSS_FACTOR"
    EQUIVALENT_RESISTANCE = "EQUIVALENT_RESISTANCE"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class ElectricalParameters:
    """Electrical network parameters for secondary distribution circuit modeling.

    Attributes:
        method: Engineering estimation method to apply.
        loss_factor_percent: Standard empirical technical loss percentage (e.g. 2.0% - 6.0%).
        r_ohm: Equivalent conductor loop resistance in Ohms.
        nominal_voltage_v: Line-to-line or line-to-neutral nominal voltage in Volts.
        power_factor: Average operating load power factor (0.0 < pf <= 1.0).
        phases: Number of electrical phases (1 or 3).
    """
    method: TechnicalLossMethod = TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR
    loss_factor_percent: Optional[float] = 3.5  # Typical secondary LV network loss benchmark
    r_ohm: Optional[float] = None
    nominal_voltage_v: Optional[float] = 400.0  # Standard 400V 3-phase / 230V single-phase
    power_factor: float = 0.90
    phases: int = 3

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["method"] = self.method.value
        return d


@dataclass(frozen=True)
class TransformerMetadata:
    """Distribution transformer (DT) metadata and network topology assignment.

    Attributes:
        transformer_id: Unique identifier string for the distribution transformer.
        feeder_id: Feeder circuit to which this transformer is connected.
        rated_kva: Transformer rated capacity in kVA.
        primary_voltage_v: Medium-voltage primary side (e.g. 10,000V or 11,000V).
        secondary_voltage_v: Low-voltage secondary side (e.g. 400V or 230V).
        phases: Operating phase configuration (1 or 3).
        consumer_ids: List of smart-meter consumer identifiers served by this transformer.
        is_synthetic_demonstration: Explicit flag indicating whether topology is synthetic.
        description: Human-readable location or operational notes.
    """
    transformer_id: str
    feeder_id: str
    rated_kva: float
    primary_voltage_v: float = 10000.0
    secondary_voltage_v: float = 400.0
    phases: int = 3
    consumer_ids: List[str] = field(default_factory=list)
    is_synthetic_demonstration: bool = True
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DownstreamAggregationSummary:
    """Summary of consumer-level metered energy over an analysis window.

    Attributes:
        total_consumers_mapped: Total consumers assigned to this transformer.
        active_consumers_counted: Number of consumers with at least one valid reading in window.
        expected_readings_count: Total expected reading records (mapped consumers * window days).
        valid_readings_count: Number of valid positive readings included.
        missing_readings_count: Number of missing/null reading slots in window.
        zero_readings_count: Number of zero-consumption readings.
        negative_readings_count: Number of invalid negative readings excluded.
        duplicate_readings_count: Number of duplicate records deduplicated.
        meter_coverage_ratio: Ratio of consumers with valid data (active / total_mapped).
        reading_completeness_ratio: Ratio of valid readings (valid / expected).
        total_metered_kwh: Total energy sum of valid downstream consumption in kWh.
        warnings: List of specific data hygiene or coverage warnings.
    """
    total_consumers_mapped: int
    active_consumers_counted: int
    expected_readings_count: int
    valid_readings_count: int
    missing_readings_count: int
    zero_readings_count: int
    negative_readings_count: int
    duplicate_readings_count: int
    meter_coverage_ratio: float
    reading_completeness_ratio: float
    total_metered_kwh: float
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EnergyReconciliationResult:
    """Comprehensive energy accounting and balance reconciliation audit result.

    Attributes:
        transformer_id: Identifier of the analyzed transformer.
        feeder_id: Parent feeder circuit.
        window_start: Start date of observation window (YYYY-MM-DD).
        window_end: End date of observation window (YYYY-MM-DD).
        window_days: Number of calendar days in window.
        is_synthetic_data: Explicit flag if data or topology is synthetically demonstrated.
        
        # Energy Accounting Quantities (kWh)
        transformer_input_kwh: Bulk energy measured at transformer input (None if missing).
        downstream_metered_kwh: Total aggregated consumer consumption.
        measured_discrepancy_kwh: Input energy minus metered energy.
        measured_discrepancy_pct: Discrepancy as percentage of input energy.
        
        # Technical Loss Segregation (kWh)
        technical_loss_kwh: Estimated technical losses (None if parameters inadequate).
        technical_loss_pct: Technical losses as percentage of input energy.
        technical_loss_method: Method applied or UNAVAILABLE.
        
        # Unexplained Commercial / Residual Loss (kWh)
        residual_loss_kwh: Unexplained discrepancy after technical losses (None if technical unavailable).
        residual_loss_pct: Residual loss as percentage of input energy.
        
        # Operational Evaluation
        status: High-level reconciliation classification.
        status_rationale: Detailed human-readable justification of the status.
        supporting_evidence: Objective observed facts and telemetry stats.
        competing_hypotheses: Plausible alternative engineering explanations.
        recommended_action: Actionable diagnostic step for grid dispatchers.
        coverage_summary: Detailed breakdown of downstream consumer data quality.
        warnings: Overall reconciliation warnings.
    """
    transformer_id: str
    feeder_id: str
    window_start: str
    window_end: str
    window_days: int
    is_synthetic_data: bool

    transformer_input_kwh: Optional[float]
    downstream_metered_kwh: float
    measured_discrepancy_kwh: Optional[float]
    measured_discrepancy_pct: Optional[float]

    technical_loss_kwh: Optional[float]
    technical_loss_pct: Optional[float]
    technical_loss_method: TechnicalLossMethod

    residual_loss_kwh: Optional[float]
    residual_loss_pct: Optional[float]

    status: ReconciliationStatus
    status_rationale: str
    supporting_evidence: List[str] = field(default_factory=list)
    competing_hypotheses: List[str] = field(default_factory=list)
    recommended_action: str = ""
    coverage_summary: Optional[DownstreamAggregationSummary] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["technical_loss_method"] = self.technical_loss_method.value
        d["status"] = self.status.value
        return d

