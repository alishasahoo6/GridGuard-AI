"""Private, read-only virtual telemetry. Opening a snapshot never starts MQTT."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.routers.research import local_research_access
from src.telemetry.journal import DATABASE, history, overview, snapshot


router = APIRouter(prefix="/api/v1/telemetry/simulated", tags=["Virtual telemetry"],
                   dependencies=[Depends(local_research_access)])


def database():
    try:
        with snapshot(DATABASE) as db:
            yield db
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        raise HTTPException(503, "Virtual telemetry unavailable or inconsistent") from exc


@router.get("/devices")
def devices(db=Depends(database)) -> dict:
    """Current connectivity, measurement freshness and ingestion counts."""
    return overview(db)


@router.get("/devices/{device}/events")
def events(device: str, after: int = Query(0, ge=0, le=2**63 - 1),
           limit: int = Query(50, ge=1, le=100), db=Depends(database)) -> dict:
    """Finalized readings, heartbeat events and missing ranges, ordered by journal ID."""
    result = history(db, device, after, limit)
    if result is None:
        raise HTTPException(404, "Unknown virtual device")
    return result
