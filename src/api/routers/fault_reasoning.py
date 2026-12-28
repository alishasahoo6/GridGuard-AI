"""GET-only electrical review. No live inference, SGCC prediction loading or scoring hooks."""
import sqlite3
from typing import Literal
import zlib

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from src.api.routers.research import local_research_access
from src.fault_reasoning.archive import DIRECTORY, page, summary


router = APIRouter(
    prefix="/api/v1/electrical/reasoning", tags=["Electrical diagnostic hypotheses"],
    dependencies=[Depends(local_research_access)],
    responses={401: {"description": "Local key required"}, 403: {"description": "Local access denied"},
               503: {"description": "Reasoning archive unavailable or inconsistent"}},
)
Group = Literal["bareilly", "mathura", "network", "power_quality"]
Outcome = Literal["hypotheses", "insufficient_evidence", "no_rule_triggered"]


def snapshot():
    try:
        yield summary(DIRECTORY)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, zlib.error) as exc:
        raise HTTPException(503, "Reasoning archive unavailable or inconsistent") from exc


@router.get("/overview")
def overview(data: dict = Depends(snapshot)) -> dict:
    """Discover evidence groups, reviewed cases, rules and example IDs. Counts can overlap."""
    return {k: data[k] for k in ("sources", "groups", "notice", "rules")}


@router.get("/{group}/cases")
def cases(group: Group, hypothesis: str | None = None, outcome: Outcome | None = None,
          equipment: str | None = None, run: str | None = None,
          after: int = Query(0, ge=0, le=2**63 - 1), limit: int = Query(25, ge=1, le=100),
          data: dict = Depends(snapshot)) -> dict:
    """Return a single source. Use next_after as after with the same filters."""
    if hypothesis is not None and hypothesis not in data["rules"]:
        raise HTTPException(422, "Unknown electrical hypothesis")
    result = page(DIRECTORY, group, hypothesis=hypothesis, outcome=outcome, equipment=equipment,
                  run=run, after=after, limit=limit)
    return dict(notice=data["notice"], **result)


@router.get("/{group}/cases/{identifier}")
def detail(group: Group, identifier: int = Path(ge=1, le=2**63 - 1),
           data: dict = Depends(snapshot)) -> dict:
    """One scoped case, its measurements, counterevidence, alternatives and engineering checks."""
    result = page(DIRECTORY, group, identifier=identifier, limit=1)
    if not result["cases"]:
        raise HTTPException(404, "Case unavailable for this source")
    return dict(notice=data["notice"], **result["cases"][0])
