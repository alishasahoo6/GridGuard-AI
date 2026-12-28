"""GET-only access to the local electrical engineering review snapshot."""
from typing import Annotated, Literal
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from src.electrical.archive import ARCHIVE, read_events, read_summary
from src.api.routers.research import local_research_access


router = APIRouter(
    prefix="/api/v1/electrical/diagnostics", tags=["CEEW electrical diagnostics"],
    dependencies=[Depends(local_research_access)],
)
District = Literal["bareilly", "mathura"]
Meter = Annotated[str | None, Query(pattern=r"^[BM][0-9]{3}$")]
Severity = Literal["info", "review", "elevated", "high"]
NOTICE = ("Real CEEW screening evidence only. Events can overlap. Severity is review priority. "
          "Missing telemetry does not establish loss of supply. No confirmed faults or field ratings.")


def snapshot():
    try:
        yield read_summary(ARCHIVE)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        raise HTTPException(503, "Electrical diagnostic snapshot unavailable or inconsistent") from exc


Snapshot = Annotated[dict, Depends(snapshot)]


@router.get("/overview")
def overview(data: Snapshot) -> dict:
    """Thresholds, durations, coverage and alternate screens. Null means unavailable."""
    return dict(notice=NOTICE, policy=data["policy"], alternative=data["alternative"],
                guidance=data["guidance"], districts={
                    name: {key: district[key] for key in (
                        "source", "meter_count", "observed_slots", "missing_slots",
                        "distribution", "sensitivity")}
                    for name, district in data["districts"].items()
                })


def selection(data, district, meter):
    record = data["districts"][district]
    if meter is not None and meter not in record["current_profiles"]:
        raise HTTPException(404, "Unknown meter alias for this district")
    return record


@router.get("/events")
def events(data: Snapshot, district: District, kind: str | None = None, meter: Meter = None,
           severity: Severity | None = None, repeated: bool | None = None,
           after: int = Query(0, ge=0, le=2**63 - 1), limit: int = Query(50, ge=1, le=100)) -> dict:
    """Use next_after with identical filters. Timestamps bound half-open source-clock intervals."""
    record = selection(data, district, meter)
    if kind is not None and kind not in data["guidance"]:
        raise HTTPException(422, "Unknown diagnostic kind")
    page = read_events(ARCHIVE, data, district, kind=kind, meter=meter, repeated=repeated,
                       severity=severity, after=after, limit=limit)
    available = record["distribution"][kind] is not None if kind else None
    if kind == "abnormal_current" and meter:
        available = record["current_profiles"][meter]["upper_a"] is not None
    page.update(notice=NOTICE, screen_available=available)
    return page


@router.get("/zero-current")
def zero_current(data: Snapshot, district: District, meter: Meter = None) -> dict:
    """Return paired lag counts, resolution and per-meter evidence for positive kWh at zero A."""
    record = selection(data, district, meter)
    study = record["zero_current"]
    if meter is None:
        return dict(source=record["source"], notice=NOTICE, **study)
    row = next(row for row in study["meters"] if row["meter"] == meter)
    return dict(source=record["source"], notice=NOTICE, current_profile=record["current_profiles"][meter],
                **row)
