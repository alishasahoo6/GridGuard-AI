"""Separate, authenticated, read-only views of measured and simulated power quality."""
import csv
import gzip
import hashlib
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.routers.research import local_research_access
from src.electrical.quality_snapshot import DIRECTORY, FIELD, SYNTHETIC, read_snapshot


router = APIRouter(
    prefix="/api/v1/electrical/power-quality", tags=["Power quality"],
    dependencies=[Depends(local_research_access)],
    responses={401: {"description": "Local key required"}, 403: {"description": "Local access denied"},
               503: {"description": "Power-quality snapshot unavailable or inconsistent"}},
)
District = Literal["bareilly", "mathura"]
Kind = Literal["undervoltage", "overvoltage", "low_frequency", "high_frequency"]


def snapshot(source):
    try:
        yield read_snapshot(source, DIRECTORY)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, EOFError) as exc:
        raise HTTPException(503, "Power-quality evidence unavailable or inconsistent") from exc


def field():
    yield from snapshot(FIELD)


def simulated():
    yield from snapshot(SYNTHETIC)


def header(data):
    return {key: data[key] for key in ("source", "notice", "is_simulated", "policy")}


@router.get("/field/{district}")
def field_report(district: District, data: dict = Depends(field)) -> dict:
    """Coverage, observed values, deviations, anonymized meter aliases and unsupported quantities."""
    return dict(**header(data), district=district, unavailable=data["unavailable"],
                evidence=data["districts"][district])


@router.get("/field/{district}/events")
def field_events(district: District, kind: Kind | None = None, meter: str | None = None,
                 severity: Literal["review", "elevated", "high"] | None = None,
                 offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                 data: dict = Depends(field)) -> dict:
    """Observed three-minute runs. Page in export order with the same filters and next_offset."""
    district_data = data["districts"][district]
    if meter is not None and meter not in district_data["meters"]:
        raise HTTPException(404, "Unknown meter alias in this district")
    raw = (DIRECTORY / "deviation_events.csv.gz").read_bytes()
    if hashlib.sha256(raw).hexdigest() != data["events_sha256"]:
        raise ValueError("Deviation event checksum mismatch")
    items = []
    skip = offset
    with gzip.open(io.BytesIO(raw), "rt", newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if (row["district"] != district or (kind and row["kind"] != kind)
                    or (meter is not None and row["meter"] != meter)
                    or (severity and row["severity"] != severity)):
                continue
            if skip:
                skip -= 1
                continue
            row["minutes"] = int(row["minutes"])
            for column in ("nominal", "limit", "extreme", "delta", "delta_pct", "peak_excess",
                           "excess_unit_minutes"):
                row[column] = float(row[column])
            for column in ("repeated", "quality_flagged"):
                row[column] = {"True": True, "False": False}[row[column]]
            items.append(row)
            if len(items) > limit:
                break
    return dict(source=district_data["source"], is_simulated=False, notice=data["notice"],
                events=items[:limit], next_offset=offset + limit if len(items) > limit else None)


@router.get("/simulations")
def simulations(data: dict = Depends(simulated)) -> dict:
    """Synthetic power consistency, imbalance and coherent waveform cases."""
    return dict(**header(data), scenarios={k: row["kind"] for k, row in data["scenarios"].items()})


@router.get("/simulations/{scenario}")
def simulation_detail(scenario: str, data: dict = Depends(simulated)) -> dict:
    """One simulation with assumptions, analytic validation and calculated evidence."""
    if scenario not in data["scenarios"]:
        raise HTTPException(404, "Unknown power-quality simulation")
    return dict(**header(data), scenario=scenario, evidence=data["scenarios"][scenario])
