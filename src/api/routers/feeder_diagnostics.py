"""Read-only access to validated synthetic transformer and feeder evidence."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from src.api.routers.research import local_research_access
from src.energy_accounting.feeder_snapshot import read_study


router = APIRouter(
    prefix="/api/v1/electrical/feeders", tags=["Simulated transformer and feeder diagnostics"],
    dependencies=[Depends(local_research_access)],
    responses={401: {"description": "Local key required"}, 403: {"description": "Local access denied"},
               503: {"description": "Simulation snapshot unavailable or inconsistent"}},
)


def snapshot():
    try:
        yield read_study()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Feeder simulation snapshot unavailable or inconsistent") from exc


Study = Annotated[dict, Depends(snapshot)]


def provenance(study):
    return {k: study[k] for k in ("source", "is_simulated", "notice", "event_policy")}


def select(study, name):
    if name not in study["scenarios"]:
        raise HTTPException(404, "Unknown simulation scenario")
    return study["scenarios"][name]


@router.get("/overview")
def overview(study: Study) -> dict:
    """List synthetic networks, energy totals, coverage and validation results."""
    records = {name: {key: row[key] for key in ("description", "network", "summary", "validation")}
               for name, row in study["scenarios"].items()}
    return dict(**provenance(study), inputs=study["inputs"], scenarios=records)


@router.get("/scenarios/{scenario}")
def scenario_detail(scenario: str, study: Study) -> dict:
    """Inspect simulated readings, separate generation truth and calculated uncertainty by interval."""
    return dict(**provenance(study), inputs=study["inputs"], scenario=scenario, **select(study, scenario))


@router.get("/events")
def events(study: Study, scenario: str | None = None) -> dict:
    """List contiguous synthetic events with boundaries, evidence and recommended checks."""
    rows = study["scenarios"] if scenario is None else {scenario: select(study, scenario)}
    items = [dict(scenario=name, **event) for name, row in rows.items() for event in row["events"]]
    return dict(**provenance(study), events=items)
