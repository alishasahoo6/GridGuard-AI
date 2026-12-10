"""Distribution feeder and distribution transformer energy balance accounting.

Provides schemas, technical loss calculation models, and energy balance
reconciliation engines for GridGuard AI.
"""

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

__all__ = [
    "ReconciliationStatus",
    "TechnicalLossMethod",
    "ElectricalParameters",
    "TransformerMetadata",
    "DownstreamAggregationSummary",
    "EnergyReconciliationResult",
    "calculate_technical_losses",
    "aggregate_downstream_readings",
    "reconcile_energy",
    "generate_synthetic_feeder_topology",
]
