"""Model performance benchmark and false-positive audit endpoints."""

from functools import lru_cache
import json
from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
import numpy as np
import pandas as pd
from sklearn.metrics import auc, average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

from config.settings import PROCESSED_DATA_DIR
from src.api.schemas import FalsePositiveResponse, ModelBenchmarkResponse

router = APIRouter(prefix="/api/v1/models", tags=["models"])


def _read_json_artifact(filename: str) -> dict:
    path = PROCESSED_DATA_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Artifact '{filename}' not found.")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _compute_real_curves() -> Dict[str, Any]:
    """Compute ROC and Precision-Recall curves from persisted consumer_anomaly_rankings.csv.

    Never fabricates curves if rankings or labels are unavailable.
    """
    rankings_path = PROCESSED_DATA_DIR / "consumer_anomaly_rankings.csv"
    if not rankings_path.exists():
        return {"available": False, "reason": "consumer_anomaly_rankings.csv not found."}

    df = pd.read_csv(rankings_path)
    if "candidate_label" not in df.columns or "anomaly_score" not in df.columns:
        return {"available": False, "reason": "Required score/label columns unavailable."}

    valid = df[["candidate_label", "anomaly_score"]].dropna()
    if valid.empty or valid["candidate_label"].nunique() < 2:
        return {"available": False, "reason": "Insufficient positive/negative labels for curve computation."}

    y_true = valid["candidate_label"].astype(int).to_numpy()
    y_score = valid["anomaly_score"].astype(float).to_numpy()

    fpr, tpr, _ = roc_curve(y_true, y_score)
    prec, rec, _ = precision_recall_curve(y_true, y_score)

    # Downsample to <= 120 points while preserving endpoints for responsive frontend charting
    def _downsample(xs: np.ndarray, ys: np.ndarray, max_pts: int = 120) -> List[Dict[str, float]]:
        n = len(xs)
        if n <= max_pts:
            idxs = np.arange(n)
        else:
            idxs = np.unique(np.linspace(0, n - 1, max_pts, dtype=int))
        return [{"x": round(float(xs[i]), 4), "y": round(float(ys[i]), 4)} for i in idxs]

    return {
        "available": True,
        "provenance": "consumer_anomaly_rankings.csv (Isolation Forest Holdout Test Cohort, data.csv)",
        "cohort": "Holdout Test Cohort (data.csv)",
        "sample_count": int(len(y_true)),
        "roc_auc": round(float(roc_auc_score(y_true, y_score)), 4),
        "average_precision": round(float(average_precision_score(y_true, y_score)), 4),
        "trapezoidal_pr_auc": round(float(auc(rec, prec)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_score)), 4),
        "roc_points": [{"fpr": p["x"], "tpr": p["y"]} for p in _downsample(fpr, tpr)],
        "pr_points": [{"recall": p["x"], "precision": p["y"]} for p in _downsample(rec, prec)],
    }


@router.get("/benchmark", response_model=ModelBenchmarkResponse)
def get_model_benchmark() -> ModelBenchmarkResponse:
    """Return persisted ML model evaluation metrics and real holdout ROC/PR curves."""
    return ModelBenchmarkResponse(
        evaluation_results=_read_json_artifact("model_evaluation_results.json"),
        curves=_compute_real_curves(),
    )


@router.get("/false-positives", response_model=FalsePositiveResponse)
def get_false_positive_analysis() -> FalsePositiveResponse:
    """Return persisted false-positive & dispatch audit analysis."""
    return FalsePositiveResponse(
        false_positive_analysis=_read_json_artifact("false_positive_analysis.json")
    )
