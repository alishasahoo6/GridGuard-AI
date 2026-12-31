"""Direct loopback, authenticated reads of the simulated diagnostic database."""
from dataclasses import asdict
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from src.api.routers.research import local_research_access
from src.api.routers import telemetry
from src.live_diagnostics.processor import view


router = APIRouter(prefix="/api/v1/telemetry/simulated/devices/{device}",
                   tags=["Live simulated diagnostics"], dependencies=[Depends(local_research_access)])


def session(device: str):
    try:
        with view(telemetry.DATABASE) as (db, plans, progress):
            plan = plans.get(device)
            if not plan:
                raise HTTPException(404, "Unknown virtual meter")
            ident = asdict(plan.identity)
            yield db, dict(**ident, is_simulated=True, interval_ms=plan.interval_ms, progress=progress)
    except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        raise HTTPException(503, "Virtual diagnostic snapshot unavailable or inconsistent") from exc


def page(after: int = Query(0, ge=0, le=2**63 - 1), limit: int = Query(25, ge=1, le=100)):
    return after, limit


def _rows(data, paging, table, fields="*", state=None):
    # Column and table constants are supplied only by these routes.
    db, meta = data
    after, limit = paging
    where = "device=? AND id>?"
    args = [meta["device_id"], after]
    if state is not None:
        where += " AND state=?"
        args.append(state)
    rows = db.execute(f"SELECT {fields} FROM {table} WHERE {where} ORDER BY id LIMIT ?",
                      (*args, limit)).fetchall()
    return dict(meta, next_after=rows[-1]["id"] if rows else after, items=[dict(r) for r in rows])


@router.get("/measurements")
def measurements(data=Depends(session), paging=Depends(page)) -> dict:
    """Meter intervals, their source journal IDs, electrical calculations and quality flags."""
    result = _rows(data, paging, "measurements", "id,body")
    result["items"] = [json.loads(r["body"]) for r in result["items"]]
    return result


@router.get("/diagnostic-events")
def events(data=Depends(session), paging=Depends(page)) -> dict:
    """Phase 8 screen episodes, including explicit evidence interruptions."""
    return _rows(data, paging, "diagnostic_events")


@router.get("/alerts")
def alerts(state: str | None = Query(None, pattern="^(active|unverified|recovered)$"),
           data=Depends(session), paging=Depends(page)) -> dict:
    """One row per hypothesis episode. Refresh from zero for updated status."""
    return _rows(data, paging, "alerts", state=state)


@router.get("/alerts/{alert_id}/transitions")
def transitions(alert_id: int = Path(ge=1, le=2**63 - 1), data=Depends(session), paging=Depends(page)) -> dict:
    db, meta = data
    after, limit = paging
    if not db.execute("SELECT 1 FROM alerts WHERE id=? AND device=?", (alert_id, meta["device_id"])).fetchone():
        raise HTTPException(404, "Unknown alert for this meter")
    rows = db.execute("""SELECT * FROM transitions WHERE alert_id=? AND source_id>?
                         ORDER BY source_id LIMIT ?""", (alert_id, after, limit)).fetchall()
    return dict(meta, next_after=rows[-1]["source_id"] if rows else after, items=[dict(r) for r in rows])


@router.get("/investigations")
def investigations(data=Depends(session), paging=Depends(page)) -> dict:
    return _rows(data, paging, "investigations", "id,start_ms,end_ms,quality,outcome")


@router.get("/investigations/{report_id}")
def investigation(report_id: int = Path(ge=1, le=2**63 - 1), data=Depends(session)) -> dict:
    """Window evidence, competing hypotheses, engineering checks and rendered report."""
    db, meta = data
    row = db.execute("SELECT * FROM investigations WHERE id=? AND device=?",
                     (report_id, meta["device_id"])).fetchone()
    if not row:
        raise HTTPException(404, "Unknown investigation for this meter")
    return dict(meta, id=report_id, slot=json.loads(row["slot"]), case=json.loads(row["reasoning"]),
                report=row["report"])
