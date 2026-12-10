"""Consumer investigation, anomaly ranking, and time-series endpoints."""

from functools import lru_cache
import io
import sqlite3
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
import numpy as np
import pandas as pd

from config.settings import PROCESSED_DATA_DIR, RAW_DATA_DIR, REPORTS_DIR, get_settings
from src.data.adapters import DataCsvAdapter, ElectricityTheftAdapter
from src.data.schemas import QualityFlag
from src.explainability.investigation_report import build_investigation_report
from src.api.schemas import (
    ConsumerProfileResponse,
    ConsumerRankingItem,
    ConsumerRankingsResponse,
    ConsumerTimeSeriesResponse,
    InvestigationRequest,
    InvestigationResponse,
    TimeSeriesPoint,
)

router = APIRouter(prefix="/api/v1/consumers", tags=["consumers"])


@lru_cache(maxsize=1)
def _load_rankings_with_features() -> pd.DataFrame:
    rankings_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
    if not rankings_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Consumer anomaly rankings not found. Run ML pipeline first.",
        )
    df = pd.read_csv(rankings_path, dtype={"consumer_id": str})

    feature_frames = []
    for fname in ("features_dataset_a.csv", "features_dataset_b.csv"):
        fpath = PROCESSED_DATA_DIR / fname
        if fpath.exists():
            feature_frames.append(pd.read_csv(fpath, dtype={"consumer_id": str}))

    if feature_frames:
        features = pd.concat(feature_frames, ignore_index=True).drop_duplicates(
            subset=["consumer_id"], keep="first"
        )
        overlap_cols = [c for c in features.columns if c in df.columns and c != "consumer_id"]
        if overlap_cols:
            features = features.drop(columns=overlap_cols)
        df = df.merge(features, on="consumer_id", how="left")

    return df


@lru_cache(maxsize=64)
def _lookup_raw_consumer_timeseries(
    consumer_id: str,
    source_dataset: Optional[str] = None,
) -> pd.DataFrame:
    """Fallback lookup in raw wide CSVs using existing Dataset adapters for consumers not in the SQLite sample."""
    candidates = []
    if source_dataset == "Electricity_Theft_Data.csv":
        candidates = [(ElectricityTheftAdapter, RAW_DATA_DIR / "Electricity_Theft_Data.csv")]
    elif source_dataset == "data.csv":
        candidates = [(DataCsvAdapter, RAW_DATA_DIR / "data.csv")]
    else:
        candidates = [
            (DataCsvAdapter, RAW_DATA_DIR / "data.csv"),
            (ElectricityTheftAdapter, RAW_DATA_DIR / "Electricity_Theft_Data.csv"),
        ]

    target_prefix = f"{consumer_id},"
    for adapter_cls, raw_path in candidates:
        if not raw_path.exists():
            continue
        matched_line: Optional[str] = None
        header_line: Optional[str] = None
        with raw_path.open("r", encoding="utf-8", errors="replace") as f:
            header_line = f.readline()
            for line in f:
                if line.startswith(target_prefix):
                    matched_line = line
                    break
        if matched_line is None or not header_line:
            continue

        adapter = adapter_cls(raw_path)
        adapter.load_and_inspect_header()
        date_map = {col: dt.strftime("%Y-%m-%d") for dt, col in adapter.sorted_date_cols}
        date_cols = list(date_map.keys())

        row_df = pd.read_csv(
            io.StringIO(header_line + matched_line),
            dtype={adapter.id_column: str},
        )
        if row_df.empty:
            continue

        melted = pd.melt(
            row_df,
            id_vars=[adapter.id_column],
            value_vars=date_cols,
            var_name="raw_date_col",
            value_name="consumption_value",
        )
        melted["timestamp"] = melted["raw_date_col"].map(date_map)
        melted["consumption_value"] = pd.to_numeric(melted["consumption_value"], errors="coerce")
        val_col = melted["consumption_value"]
        conds = [
            val_col.isna(),
            val_col < 0.0,
            val_col == 0.0,
            val_col > adapter.outlier_threshold,
        ]
        choices = [
            QualityFlag.MISSING_VALUE.value,
            QualityFlag.NEGATIVE_READING.value,
            QualityFlag.ZERO_READING.value,
            QualityFlag.OUTLIER_HIGH.value,
        ]
        melted["data_quality_flags"] = np.select(conds, choices, default=QualityFlag.VALID.value)
        return melted[["timestamp", "consumption_value", "data_quality_flags"]].sort_values("timestamp")

    return pd.DataFrame()


@router.get("/rankings", response_model=ConsumerRankingsResponse)
def get_consumer_rankings(
    limit: int = Query(default=25, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    source_dataset: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
) -> ConsumerRankingsResponse:
    """Return ranked consumer anomalies joined with feature profiles."""
    df = _load_rankings_with_features()
    global_total = len(df)
    global_priority_counts = {}
    if "review_priority" in df.columns:
        global_priority_counts = {
            str(k): int(v)
            for k, v in df["review_priority"].fillna("UNKNOWN").value_counts().to_dict().items()
        }

    if source_dataset and "source_dataset" in df.columns:
        df = df[df["source_dataset"] == source_dataset]
    if search:
        q = search.strip().lower()
        df = df[df["consumer_id"].astype(str).str.lower().str.contains(q, na=False)]
    if priority and "review_priority" in df.columns:
        df = df[df["review_priority"].astype(str).str.upper() == priority.strip().upper()]

    priority_counts = {}
    if "review_priority" in df.columns:
        priority_counts = {
            str(k): int(v)
            for k, v in df["review_priority"].fillna("UNKNOWN").value_counts().to_dict().items()
        }

    total = len(df)
    page = df.iloc[offset : offset + limit]
    items = []
    for _, row in page.iterrows():
        rev_prio = (
            str(row["review_priority"])
            if pd.notna(row.get("review_priority"))
            else (str(row["anomaly_severity"]) if pd.notna(row.get("anomaly_severity")) else None)
        )
        items.append(
            ConsumerRankingItem(
                consumer_id=str(row.get("consumer_id", "")),
                source_dataset=str(row["source_dataset"]) if pd.notna(row.get("source_dataset")) else None,
                anomaly_score=float(row.get("anomaly_score", 0.0)),
                anomaly_rank=int(row["anomaly_rank"]) if pd.notna(row.get("anomaly_rank")) else None,
                anomaly_severity=rev_prio,
                review_priority=rev_prio,
                candidate_label=float(row["candidate_label"]) if pd.notna(row.get("candidate_label")) else None,
                candidate_label_agreement=(
                    str(row["candidate_label_agreement"])
                    if pd.notna(row.get("candidate_label_agreement"))
                    else None
                ),
                mean_consumption=float(row["mean_consumption"]) if pd.notna(row.get("mean_consumption")) else None,
                valid_days_count=int(row["valid_days_count"]) if pd.notna(row.get("valid_days_count")) else None,
            )
        )
    return ConsumerRankingsResponse(
        total_count=total,
        global_total_count=global_total,
        priority_counts=priority_counts,
        global_priority_counts=global_priority_counts,
        items=items,
    )


@router.get("/{consumer_id}/profile", response_model=ConsumerProfileResponse)
def get_consumer_profile(consumer_id: str) -> ConsumerProfileResponse:
    """Return profile features for any consumer, explicitly flagging if outside the evaluated holdout cohort."""
    rankings_df = _load_rankings_with_features()
    in_cohort = not rankings_df[rankings_df["consumer_id"].astype(str) == str(consumer_id)].empty

    if in_cohort:
        row = rankings_df[rankings_df["consumer_id"].astype(str) == str(consumer_id)].iloc[0]
        return ConsumerProfileResponse(
            consumer_id=consumer_id,
            in_evaluated_cohort=True,
            cohort_status="In evaluated holdout ranking cohort",
            source_dataset=str(row["source_dataset"]) if pd.notna(row.get("source_dataset")) else None,
            mean_consumption=float(row["mean_consumption"]) if pd.notna(row.get("mean_consumption")) else None,
            median_consumption=float(row["median_consumption"]) if pd.notna(row.get("median_consumption")) else None,
            valid_days_count=int(row["valid_days_count"]) if pd.notna(row.get("valid_days_count")) else None,
            missing_reading_ratio=float(row["missing_reading_ratio"]) if pd.notna(row.get("missing_reading_ratio")) else None,
        )

    for fname, ds_name in (
        ("features_dataset_a.csv", "data.csv"),
        ("features_dataset_b.csv", "Electricity_Theft_Data.csv"),
    ):
        fpath = PROCESSED_DATA_DIR / fname
        if not fpath.exists():
            continue
        fdf = pd.read_csv(fpath, dtype={"consumer_id": str})
        match = fdf[fdf["consumer_id"] == str(consumer_id)]
        if not match.empty:
            row = match.iloc[0]
            return ConsumerProfileResponse(
                consumer_id=consumer_id,
                in_evaluated_cohort=False,
                cohort_status="Not in evaluated ranking cohort",
                source_dataset=ds_name,
                mean_consumption=float(row["mean_consumption"]) if pd.notna(row.get("mean_consumption")) else None,
                median_consumption=float(row["median_consumption"]) if pd.notna(row.get("median_consumption")) else None,
                valid_days_count=int(row["valid_days_count"]) if pd.notna(row.get("valid_days_count")) else None,
                missing_reading_ratio=float(row["missing_reading_ratio"]) if pd.notna(row.get("missing_reading_ratio")) else None,
            )

    raise HTTPException(status_code=404, detail=f"Consumer '{consumer_id}' not found in any dataset.")


@router.get("/{consumer_id}/timeseries", response_model=ConsumerTimeSeriesResponse)
def get_consumer_timeseries(
    consumer_id: str,
    max_points: int = Query(default=365, ge=10, le=2000),
    source_dataset: Optional[str] = Query(default=None),
) -> ConsumerTimeSeriesResponse:
    """Return consumption time-series from SQLite, sample CSV, or raw dataset adapter fallback."""
    settings = get_settings()
    ts_df = pd.DataFrame()

    if settings.sqlite_db_path.exists():
        try:
            conn = sqlite3.connect(settings.sqlite_db_path)
            ts_df = pd.read_sql_query(
                """
                SELECT timestamp, consumption_value, data_quality_flags
                FROM standardized_consumption
                WHERE consumer_id = ?
                ORDER BY timestamp ASC
                """,
                conn,
                params=(consumer_id,),
            )
            conn.close()
        except Exception:
            ts_df = pd.DataFrame()

    if ts_df.empty:
        sample_csv = PROCESSED_DATA_DIR / "standardized_consumption_sample.csv"
        if sample_csv.exists():
            df_sample = pd.read_csv(sample_csv, dtype={"consumer_id": str})
            matched = df_sample[df_sample["consumer_id"] == consumer_id]
            if not matched.empty:
                ts_df = matched[["timestamp", "consumption_value", "data_quality_flags"]].sort_values("timestamp")

    if ts_df.empty:
        inferred_source = source_dataset
        if inferred_source is None:
            try:
                ranks = _load_rankings_with_features()
                match = ranks[ranks["consumer_id"].astype(str) == str(consumer_id)]
                if not match.empty and pd.notna(match.iloc[0].get("source_dataset")):
                    inferred_source = str(match.iloc[0]["source_dataset"])
            except Exception:
                inferred_source = None
        ts_df = _lookup_raw_consumer_timeseries(consumer_id, inferred_source)

    total_points = len(ts_df)
    if total_points > max_points:
        ts_df = ts_df.tail(max_points)

    mean_baseline: Optional[float] = None
    if not ts_df.empty and "consumption_value" in ts_df.columns:
        valid_vals = pd.to_numeric(ts_df["consumption_value"], errors="coerce").dropna()
        if not valid_vals.empty:
            mean_baseline = round(float(valid_vals.mean()), 4)

    points = [
        TimeSeriesPoint(
            timestamp=str(row["timestamp"]),
            consumption_value=(
                round(float(row["consumption_value"]), 4)
                if pd.notna(row.get("consumption_value"))
                else None
            ),
            data_quality_flags=(
                str(row["data_quality_flags"])
                if pd.notna(row.get("data_quality_flags"))
                else None
            ),
        )
        for _, row in ts_df.iterrows()
    ]

    return ConsumerTimeSeriesResponse(
        consumer_id=consumer_id,
        total_points=total_points,
        mean_baseline=mean_baseline,
        points=points,
    )


@router.post("/{consumer_id}/investigation", response_model=InvestigationResponse)
def create_consumer_investigation(
    consumer_id: str,
    payload: InvestigationRequest,
) -> InvestigationResponse:
    """Build a forensic investigation dossier for a specific consumer."""
    df = _load_rankings_with_features()
    matches = df[df["consumer_id"].astype(str) == str(consumer_id)]
    if payload.source_dataset and "source_dataset" in matches.columns:
        matches = matches[matches["source_dataset"] == payload.source_dataset]

    if matches.empty:
        raise HTTPException(status_code=404, detail=f"Consumer '{consumer_id}' not found in rankings.")

    row = matches.iloc[0]
    anomaly_score = float(row.get("anomaly_score", 0.0))
    source_ds = str(row.get("source_dataset", payload.source_dataset or "unknown"))
    candidate_label = float(row["candidate_label"]) if pd.notna(row.get("candidate_label")) else None

    report = build_investigation_report(
        consumer_id=consumer_id,
        source_dataset=source_ds,
        anomaly_score=anomaly_score,
        feature_row=row,
        candidate_label=candidate_label,
    )

    pdf_path: Optional[str] = None
    pdf_filename: Optional[str] = None
    if payload.include_pdf_export:
        pdf_filename = f"investigation_{consumer_id}.pdf"
        out_file = REPORTS_DIR / pdf_filename
        report.generate_pdf(str(out_file))
        pdf_path = str(out_file)

    return InvestigationResponse(
        report=report.to_dict(),
        pdf_path=pdf_path,
        pdf_filename=pdf_filename,
    )
