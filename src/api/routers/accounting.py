"""Energy accounting and transformer topology endpoints."""

from dataclasses import asdict
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException, Query

from src.energy_accounting import (
    ElectricalParameters,
    TechnicalLossMethod,
    generate_synthetic_feeder_topology,
    reconcile_energy,
)
from src.api.schemas import (
    ReconcileRequest,
    ReconcileResponse,
    TopologyResponse,
)

router = APIRouter(prefix="/api/v1/accounting", tags=["accounting"])


@router.get("/topology", response_model=TopologyResponse)
def get_feeder_topology(
    max_meters_per_transformer: int = Query(default=15, ge=3, le=50),
) -> TopologyResponse:
    """Return feeder-to-transformer-to-meter topology with reconciled baseline statuses."""
    scenarios = generate_synthetic_feeder_topology(
        max_meters_per_transformer=max_meters_per_transformer
    )

    transformers_payload: List[Dict[str, Any]] = []
    for tx_meta, sim_input_kwh, readings_df in scenarios:
        window_start = str(readings_df["timestamp"].min()) if not readings_df.empty else "2015-01-01"
        window_end = str(readings_df["timestamp"].max()) if not readings_df.empty else "2015-01-30"
        elec = ElectricalParameters(
            method=TechnicalLossMethod.EMPIRICAL_LOSS_FACTOR,
            loss_factor_percent=3.5,
        )
        rec = reconcile_energy(
            transformer_metadata=tx_meta,
            transformer_input_kwh=sim_input_kwh,
            downstream_readings_df=readings_df,
            window_start=window_start,
            window_end=window_end,
            electrical_params=elec,
        )
        meter_totals = (
            readings_df.groupby("consumer_id")["consumption_value"].sum().to_dict()
            if not readings_df.empty
            else {}
        )
        meters = [
            {
                "consumer_id": cid,
                "total_kwh": round(float(meter_totals.get(cid, 0.0)), 2),
                "has_readings": cid in meter_totals,
            }
            for cid in tx_meta.consumer_ids
        ]
        transformers_payload.append(
            {
                "transformer": asdict(tx_meta),
                "simulated_input_kwh": sim_input_kwh,
                "window_start": window_start,
                "window_end": window_end,
                "reconciliation": asdict(rec),
                "meters": meters,
            }
        )

    return TopologyResponse(
        topology={
            "feeder_id": "FEEDER_NORTH_01",
            "transformer_count": len(transformers_payload),
            "transformers": transformers_payload,
        }
    )


@router.post("/reconcile", response_model=ReconcileResponse)
def run_energy_reconciliation(payload: ReconcileRequest) -> ReconcileResponse:
    """Reconcile a selected transformer's input energy against downstream smart-meter readings."""
    try:
        method = TechnicalLossMethod(payload.technical_loss_method.upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported technical_loss_method: {payload.technical_loss_method}",
        ) from exc

    scenarios = generate_synthetic_feeder_topology(max_meters_per_transformer=payload.num_meters)
    selected = None
    for tx_meta, sim_input_kwh, readings_df in scenarios:
        if tx_meta.transformer_id == payload.transformer_id:
            selected = (tx_meta, sim_input_kwh, readings_df)
            break
    if selected is None:
        selected = scenarios[0]

    tx_meta, _, readings_df = selected
    window_start = str(readings_df["timestamp"].min()) if not readings_df.empty else "2015-01-01"
    window_end = str(readings_df["timestamp"].max()) if not readings_df.empty else "2015-01-30"

    elec = ElectricalParameters(
        method=method,
        loss_factor_percent=round(payload.technical_loss_rate * 100.0, 2),
    )
    result = reconcile_energy(
        transformer_metadata=tx_meta,
        transformer_input_kwh=payload.input_energy_kwh,
        downstream_readings_df=readings_df,
        window_start=window_start,
        window_end=window_end,
        electrical_params=elec,
    )
    return ReconcileResponse(reconciliation=asdict(result))
