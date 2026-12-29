"""GET-only rankings of verified local electrical cases."""
import sqlite3
import zlib

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from src.api.routers.fault_reasoning import Group, Outcome
from src.api.routers.research import local_research_access
from src.evidence_fusion.archive import ranked_page, summary
from src.fault_reasoning.guidance import GUIDES


router = APIRouter(
    prefix="/api/v1/electrical/fusion", tags=["Electrical evidence ranking"],
    dependencies=[Depends(local_research_access)],
    responses={401: {"description": "Local key required"}, 403: {"description": "Local access denied"},
               503: {"description": "Ranking study unavailable or inconsistent"}},
)


def snapshot():
    try:
        yield summary()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error, zlib.error) as exc:
        raise HTTPException(503, "Ranking study unavailable or inconsistent") from exc


@router.get("/overview")
def overview(data: dict = Depends(snapshot)) -> dict:
    """Review policy, source coverage, tied first ranks and sensitivity counts per group."""
    return dict(data, rules=sorted(GUIDES))


@router.get("/{group}/cases")
def cases(group: Group, hypothesis: str | None = None, outcome: Outcome | None = None,
          equipment: str | None = None, run: str | None = None,
          after: int = Query(0, ge=0, le=2**63 - 1), limit: int = Query(25, ge=1, le=100),
          data: dict = Depends(snapshot)) -> dict:
    """Filter cases by source and cursor. A matching case retains every competing hypothesis."""
    if hypothesis is not None and hypothesis not in GUIDES:
        raise HTTPException(422, "Unknown electrical hypothesis")
    result = ranked_page(group, hypothesis=hypothesis, outcome=outcome, run=run,
                         equipment=equipment, after=after, limit=limit)
    return dict(notice=data["notice"], policy=data["policies"]["default"], **result)


@router.get("/{group}/cases/{identifier}")
def detail(group: Group, identifier: int = Path(ge=1, le=2**63 - 1),
           data: dict = Depends(snapshot)) -> dict:
    """Inspect one ranking, including terms, missing information and prioritized checks."""
    result = ranked_page(group, identifier=identifier, limit=1)
    if not result["cases"]:
        raise HTTPException(404, "Case unavailable for this source")
    return dict(notice=data["notice"], policy=data["policies"]["default"], **result["cases"][0])
