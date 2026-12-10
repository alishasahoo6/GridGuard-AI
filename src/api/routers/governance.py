"""Governance, data health, and operational export archive endpoints."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
import pandas as pd

from config.settings import PROCESSED_DATA_DIR, REPORTS_DIR
from src.api.schemas import DataHealthResponse, ReportFileItem, ReportsListResponse

router = APIRouter(prefix="/api/v1/governance", tags=["governance"])

ALLOWED_PROCESSED_ARTIFACTS = {
    "consumer_anomaly_rankings.csv",
    "model_evaluation_results.json",
    "false_positive_analysis.json",
    "dataset_inspection.json",
    "dataset_compatibility.json",
    "data_quality_report.json",
    "quarantined_records.csv",
}


def _read_optional_json(filename: str) -> Any:
    path = PROCESSED_DATA_DIR / filename
    if not path.exists():
        return {"status": "not_generated", "artifact": filename}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/data-health", response_model=DataHealthResponse)
def get_data_health() -> DataHealthResponse:
    """Return dataset inspection, compatibility, data quality reports, and quarantined records."""
    quarantined_records: List[Dict[str, Any]] = []
    q_path = PROCESSED_DATA_DIR / "quarantined_records.csv"
    if q_path.exists():
        q_df = pd.read_csv(q_path).fillna("")
        quarantined_records = q_df.head(200).to_dict(orient="records")

    return DataHealthResponse(
        dataset_inspection=_read_optional_json("dataset_inspection.json"),
        dataset_compatibility=_read_optional_json("dataset_compatibility.json"),
        data_quality_report=_read_optional_json("data_quality_report.json"),
        quarantined_records=quarantined_records,
    )


def _resolve_export_target(filename: str) -> Optional[Path]:
    """Resolve an export file safely from reports/ or allowed data/processed/ artifacts."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")

    if REPORTS_DIR.exists():
        rep_target = (REPORTS_DIR / filename).resolve()
        if rep_target.is_file() and rep_target.parent == REPORTS_DIR.resolve():
            return rep_target

    if filename in ALLOWED_PROCESSED_ARTIFACTS and PROCESSED_DATA_DIR.exists():
        proc_target = (PROCESSED_DATA_DIR / filename).resolve()
        if proc_target.is_file() and proc_target.parent == PROCESSED_DATA_DIR.resolve():
            return proc_target

    return None


@router.get("/reports", response_model=ReportsListResponse)
def list_export_reports(
    search: Optional[str] = Query(default=None),
) -> ReportsListResponse:
    """List generated PDF/Markdown reports in reports/ and key processed audit artifacts."""
    items: List[ReportFileItem] = []

    if REPORTS_DIR.exists():
        for p in sorted(REPORTS_DIR.iterdir()):
            if p.is_file() and p.suffix.lower() in {".pdf", ".md", ".json", ".csv"}:
                stat = p.stat()
                items.append(
                    ReportFileItem(
                        filename=p.name,
                        category="investigation_report" if p.name.startswith("investigation_") else "report",
                        format=p.suffix.lstrip(".").lower(),
                        size_bytes=stat.st_size,
                        modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                    )
                )

    for fname in sorted(ALLOWED_PROCESSED_ARTIFACTS):
        p = PROCESSED_DATA_DIR / fname
        if p.is_file():
            stat = p.stat()
            items.append(
                ReportFileItem(
                    filename=p.name,
                    category="analytical_artifact",
                    format=p.suffix.lstrip(".").lower(),
                    size_bytes=stat.st_size,
                    modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                )
            )

    if search:
        q = search.strip().lower()
        items = [it for it in items if q in it.filename.lower() or q in it.category.lower()]

    return ReportsListResponse(total_count=len(items), reports=items)


@router.get("/reports/{filename}")
def download_export_report(
    filename: str,
    inline: bool = Query(default=False),
) -> FileResponse:
    """Download or inline-view a specific report or analytical artifact safely."""
    target = _resolve_export_target(filename)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Report '{filename}' not found.")

    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(target),
        filename=target.name,
        content_disposition_type=disposition,
    )


@router.get("/reports/{filename}/preview")
def preview_export_report(
    filename: str,
    max_chars: int = Query(default=25000, ge=500, le=100000),
) -> PlainTextResponse:
    """Return a bounded UTF-8 text preview for Markdown, JSON, or CSV artifacts."""
    target = _resolve_export_target(filename)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Report '{filename}' not found.")

    if target.suffix.lower() not in {".md", ".json", ".csv", ".txt"}:
        raise HTTPException(
            status_code=415,
            detail="Text preview is only supported for .md, .json, and .csv files. Use inline PDF viewer for .pdf.",
        )

    with target.open("r", encoding="utf-8", errors="replace") as f:
        snippet = f.read(max_chars)
    return PlainTextResponse(content=snippet)
