"""FastAPI application factory for GridGuard AI."""

import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config.settings import get_settings
from src.api.routers.accounting import router as accounting_router
from src.api.routers.consumers import router as consumers_router
from src.api.routers.electrical_diagnostics import router as electrical_diagnostics_router
from src.api.routers.evidence_fusion import router as evidence_fusion_router
from src.api.routers.fault_reasoning import router as fault_reasoning_router
from src.api.routers.feeder_diagnostics import router as feeder_diagnostics_router
from src.api.routers.governance import router as governance_router
from src.api.routers.live_diagnostics import router as live_diagnostics_router
from src.api.routers.models import router as models_router
from src.api.routers.power_quality import router as power_quality_router
from src.api.routers.research import router as research_router
from src.api.routers.streaming import router as streaming_router
from src.api.routers.telemetry import router as telemetry_router
from src.api.routers.research_evidence import router as research_evidence_router
from src.api.routers.reviews import router as reviews_router
from src.api.schemas import HealthResponse

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the GridGuard AI FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=settings.app_tagline,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Return JSON 500 inside CORSMiddleware so browsers receive CORS headers on errors."""
        logger.exception("Unhandled error for %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {type(exc).__name__}"},
        )

    @application.get("/api/v1/health", response_model=HealthResponse, tags=["health"])
    def health_check() -> HealthResponse:
        return HealthResponse(
            status="ok",
            app_name=settings.app_name,
            app_version=settings.app_version,
            environment=settings.environment,
        )

    application.include_router(reviews_router)
    application.include_router(research_evidence_router)
    application.include_router(research_router)
    application.include_router(electrical_diagnostics_router)
    application.include_router(feeder_diagnostics_router)
    application.include_router(power_quality_router)
    application.include_router(fault_reasoning_router)
    application.include_router(evidence_fusion_router)
    application.include_router(consumers_router)
    application.include_router(accounting_router)
    application.include_router(streaming_router)
    application.include_router(telemetry_router)
    application.include_router(live_diagnostics_router)
    application.include_router(models_router)
    application.include_router(governance_router)

    return application


app = create_app()
