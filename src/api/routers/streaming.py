"""Virtual IoT streaming & alert endpoints."""

from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

from src.simulator import (
    AnomalyScenario,
    CausalStreamProcessor,
    StreamAnomalyInjector,
    VirtualStreamGenerator,
)
from src.services import AlertService
from src.api.schemas import StreamSimulateRequest, StreamSimulateResponse

router = APIRouter(prefix="/api/v1/streaming", tags=["streaming"])


@router.post("/simulate", response_model=StreamSimulateResponse)
def simulate_telemetry_stream(payload: StreamSimulateRequest) -> StreamSimulateResponse:
    """Run a causal sliding-window simulation over virtual smart-meter telemetry."""
    scenario_key = payload.scenario.upper()
    if scenario_key == "NONE":
        scenario_key = "NORMAL"
    try:
        scenario = AnomalyScenario(scenario_key)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported scenario: {payload.scenario}",
        ) from exc

    generator = VirtualStreamGenerator(
        num_consumers=payload.num_meters,
        random_seed=payload.seed,
    )
    start_step = max(1, payload.num_steps // 2)
    injector = StreamAnomalyInjector(
        scenario=scenario,
        target_consumer_id=payload.target_meter_id,
        start_step=start_step,
        severity=payload.severity,
        random_seed=payload.seed,
    )
    processor = CausalStreamProcessor()
    alert_service = AlertService()

    assessments: List[Dict[str, Any]] = []
    alerts: List[Dict[str, Any]] = []
    readings_processed = 0

    for step in range(payload.num_steps):
        batch = generator.generate_step()
        for reading in batch:
            transformed = injector.transform_reading(reading, current_step=step)
            for r in transformed:
                readings_processed += 1
                assessment = processor.ingest_reading(r)
                assessments.append(assessment.to_dict())
                alert = alert_service.evaluate_assessment(assessment)
                if alert is not None:
                    alerts.append(alert.to_dict())

    return StreamSimulateResponse(
        readings_processed=readings_processed,
        injection_start_step=start_step if scenario != AnomalyScenario.NORMAL else None,
        assessments=assessments[-1000:],
        alerts_triggered=alerts[-100:],
    )
