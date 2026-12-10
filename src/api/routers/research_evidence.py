"""Read-only views over isolated, frozen validation artifacts."""
import csv
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/research-evidence", tags=["Research evidence"])
ROOT = Path(__file__).resolve().parents[3] / "artifacts/ml-research"
EVIDENCE = "phase-6-5a-evidence"


def records(filename):
    try:
        return json.loads((ROOT / EVIDENCE / filename).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Research evidence unavailable") from exc


@router.get("/sgcc")
def sgcc():
    return records("sgcc_cases.json")


@router.get("/ceew")
def ceew():
    return records("ceew_cases.json") + records("ceew_telemetry_gaps.json")


@router.get("/ceew/series")
def series(track: str, meter: str):
    if not any(r["track"] == track and r["meter"] == meter for r in ceew()):
        raise HTTPException(404, "No saved investigation for this meter and track")
    path = ROOT / "phase-6-4c-baselines" / f"{track}_validation_predictions.csv"
    try:
        with path.open(encoding="utf-8") as stream:
            return [dict(date=r["date"], actual=float(r["complete_energy_kwh"]), ridge=float(r["ridge"]))
                    for r in csv.DictReader(stream) if r["meter"] == meter]
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Validation predictions unavailable") from exc
