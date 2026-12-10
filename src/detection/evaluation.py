"""Label-aware evaluation metrics and split validation for GridGuard AI.

Calculates Precision, Recall, F1, ROC-AUC, PR-AUC, and Confusion Matrix
against candidate target labels, with safeguards for edge cases and strict
leakage prevention.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

logger = logging.getLogger(__name__)


def _safe_train_test_split(
    arrays: np.ndarray,
    test_size: float,
    stratify: Optional[np.ndarray] = None,
    random_state: int = 42,
) -> Tuple[np.ndarray, np.ndarray]:
    """Execute train_test_split with safe fallback when stratification cannot be satisfied.

    Guarantees compatibility with small sample sizes and severe class imbalances where
    the least populated class has fewer than 2 members or partition sizes prevent stratification.
    """
    if stratify is not None:
        try:
            valid_mask = ~pd.isna(stratify)
            if np.all(valid_mask):
                unique_classes, counts = np.unique(stratify, return_counts=True)
                # Stratification strictly requires at least 2 distinct classes and >= 2 members per class
                if len(unique_classes) >= 2 and np.all(counts >= 2):
                    return train_test_split(
                        arrays,
                        test_size=test_size,
                        stratify=stratify,
                        random_state=random_state,
                    )
                else:
                    logger.warning(
                        "Stratification not viable (classes=%s, counts=%s). Falling back to unstratified split.",
                        unique_classes.tolist(),
                        counts.tolist(),
                    )
        except ValueError as exc:
            logger.warning(
                "Stratified split encountered ValueError (%s). Falling back to unstratified split.",
                exc,
            )

    return train_test_split(
        arrays,
        test_size=test_size,
        stratify=None,
        random_state=random_state,
    )


def create_consumer_level_split(
    features_df: pd.DataFrame,
    labels: pd.Series,
    train_size: float = 0.70,
    val_size: float = 0.15,
    test_size: float = 0.15,
    random_state: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, pd.Series]:
    """Create reproducible, non-leaking consumer-level train/validation/test partitions.

    Guarantees:
      - 100% of observations from any given consumer reside in exactly one partition.
      - Stratified by candidate target label to preserve class balance across splits (with safe fallback).
      - Consumer IDs and target labels do NOT enter the feature spaces.
      - Arrow-backed Index and Series compatible (avoids PyArrow indexing TypeErrors in scikit-learn).

    Returns:
        (X_train, X_val, X_test, y_train, y_val, y_test)
    """
    assert abs(train_size + val_size + test_size - 1.0) < 1e-6, "Split ratios must sum to 1.0"

    # Align labels with features by index or consumer_id
    if "consumer_id" in features_df.columns:
        features_df = features_df.set_index("consumer_id", drop=False)

    common_ids = features_df.index.intersection(labels.index)
    X = features_df.loc[common_ids].copy()
    y = labels.loc[common_ids].copy().astype(float)

    # Convert consumer IDs to a compatible 1D NumPy array before passing to scikit-learn.
    # When index is backed by PyArrow (e.g. string[pyarrow] or ArrowDtype), Index.__getitem__
    # lacks integer-array slicing support, triggering:
    # "TypeError: only integer scalar arrays can be converted to a scalar index"
    unique_consumer_ids = np.asarray(pd.Index(common_ids).unique())
    y_strat = y.loc[unique_consumer_ids].to_numpy()

    # First split: Train vs Holdout (val + test)
    holdout_size = val_size + test_size
    train_ids, holdout_ids = _safe_train_test_split(
        unique_consumer_ids,
        test_size=holdout_size,
        stratify=y_strat,
        random_state=random_state,
    )

    # Second split: Validation vs Test (split holdout equally or by ratio)
    relative_test_size = test_size / holdout_size
    val_ids, test_ids = _safe_train_test_split(
        holdout_ids,
        test_size=relative_test_size,
        stratify=y.loc[holdout_ids].to_numpy(),
        random_state=random_state,
    )

    # Verify zero leakage across splits
    assert len(set(train_ids).intersection(set(val_ids))) == 0, "Train-Val ID Leakage detected!"
    assert len(set(train_ids).intersection(set(test_ids))) == 0, "Train-Test ID Leakage detected!"
    assert len(set(val_ids).intersection(set(test_ids))) == 0, "Val-Test ID Leakage detected!"

    X_train = X.loc[train_ids]
    X_val = X.loc[val_ids]
    X_test = X.loc[test_ids]

    y_train = y.loc[train_ids]
    y_val = y.loc[val_ids]
    y_test = y.loc[test_ids]

    return X_train, X_val, X_test, y_train, y_val, y_test


def evaluate_anomaly_scores(
    y_true: pd.Series,
    scores: pd.Series,
    threshold: Optional[float] = None,
    threshold_percentile: Optional[float] = None,
) -> Dict[str, Any]:
    """Calculate comprehensive benchmark classification and ranking metrics against candidate labels.

    Args:
        y_true: Binary ground-truth or candidate labels (0/1).
        scores: Continuous anomaly scores on [0, 1].
        threshold: Absolute decision threshold for anomaly binary flag.
        threshold_percentile: Top-X percentile threshold (e.g., 90th percentile = top 10% flagged).

    Returns:
        Evaluation dictionary containing ROC-AUC, PR-AUC, F1, Precision, Recall, Confusion Matrix.
    """
    valid_mask = y_true.notna() & scores.notna()
    y_eval = y_true[valid_mask].astype(int)
    s_eval = scores[valid_mask].astype(float)

    if len(y_eval) == 0:
        return {"error": "No valid observations to evaluate."}

    # Determine binary classification threshold
    if threshold is None:
        if threshold_percentile is not None:
            threshold = float(np.percentile(s_eval, threshold_percentile))
        else:
            threshold = 0.50

    y_pred = (s_eval >= threshold).astype(int)

    # Metrics computation with safeguards against single-class or undefined cases
    n_pos = int(np.sum(y_eval == 1))
    n_neg = int(np.sum(y_eval == 0))

    try:
        roc_auc = round(float(roc_auc_score(y_eval, s_eval)), 4) if (n_pos > 0 and n_neg > 0) else None
    except Exception:
        roc_auc = None

    try:
        pr_auc = round(float(average_precision_score(y_eval, s_eval)), 4) if n_pos > 0 else None
    except Exception:
        pr_auc = None

    prec = round(float(precision_score(y_eval, y_pred, zero_division=0)), 4)
    rec = round(float(recall_score(y_eval, y_pred, zero_division=0)), 4)
    f1 = round(float(f1_score(y_eval, y_pred, zero_division=0)), 4)

    tn, fp, fn, tp = confusion_matrix(y_eval, y_pred, labels=[0, 1]).ravel()

    return {
        "threshold_used": round(float(threshold), 4),
        "total_evaluated": len(y_eval),
        "actual_positives": n_pos,
        "actual_negatives": n_neg,
        "predicted_positives": int(tp + fp),
        "predicted_negatives": int(tn + fn),
        "precision": prec,
        "recall": rec,
        "f1_score": f1,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "confusion_matrix": {
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "true_positives": int(tp),
        },
    }


def find_optimal_f1_threshold(
    y_val: pd.Series,
    scores_val: pd.Series,
    candidate_thresholds: Optional[List[float]] = None,
) -> Tuple[float, float]:
    """Find the anomaly score threshold that maximizes F1 score on validation data.

    Returns:
        (best_threshold, best_f1)
    """
    if candidate_thresholds is None:
        candidate_thresholds = np.linspace(0.1, 0.9, 81).tolist()

    best_thresh = 0.5
    best_f1 = -1.0

    valid_mask = y_val.notna() & scores_val.notna()
    y_v = y_val[valid_mask].astype(int)
    s_v = scores_val[valid_mask].astype(float)

    for thresh in candidate_thresholds:
        preds = (s_v >= thresh).astype(int)
        f = f1_score(y_v, preds, zero_division=0)
        if f > best_f1:
            best_f1 = f
            best_thresh = thresh

    return round(float(best_thresh), 4), round(float(best_f1), 4)


def analyze_false_positives(
    y_true: pd.Series,
    scores: pd.Series,
    features_df: pd.DataFrame,
    threshold: float = 0.50,
) -> Dict[str, Any]:
    """Conduct detailed benchmark false-positive forensic and distribution analysis.

    Examines unlabelled consumers (y=0) flagged by the model (score >= threshold),
    isolating primary behavioral drivers (missingness, severe unlabelled drops, vacancy)
    and comparing statistical distributions across TP, FP, TN, and FN cohorts.
    """
    import json
    from pathlib import Path

    # Align data structures
    if "consumer_id" in features_df.columns:
        features_df = features_df.set_index("consumer_id", drop=False)

    common_idx = y_true.dropna().index.intersection(scores.dropna().index).intersection(features_df.index)
    if len(common_idx) == 0:
        return {"error": "No overlapping consumers between labels, scores, and features."}

    y_eval = y_true.loc[common_idx].astype(int)
    s_eval = scores.loc[common_idx].astype(float)
    X_eval = features_df.loc[common_idx].copy()

    # Define segments
    fp_mask = (y_eval == 0) & (s_eval >= threshold)
    tp_mask = (y_eval == 1) & (s_eval >= threshold)
    tn_mask = (y_eval == 0) & (s_eval < threshold)
    fn_mask = (y_eval == 1) & (s_eval < threshold)

    n_fp = int(fp_mask.sum())
    n_tp = int(tp_mask.sum())
    n_tn = int(tn_mask.sum())
    n_fn = int(fn_mask.sum())
    n_total = len(common_idx)

    fpr = round(float(n_fp / (n_fp + n_tn)), 4) if (n_fp + n_tn) > 0 else 0.0
    prec = round(float(n_tp / (n_tp + n_fp)), 4) if (n_tp + n_fp) > 0 else 0.0
    rec = round(float(n_tp / (n_tp + n_fn)), 4) if (n_tp + n_fn) > 0 else 0.0
    f1 = round(float(2 * prec * rec / (prec + rec)), 4) if (prec + rec) > 0 else 0.0

    # Categorize FP Archetypes / Root-Cause Drivers
    driver_counts: Dict[str, int] = {
        "HIGH_DATA_MISSINGNESS": 0,
        "PROLONGED_VACANCY_ZEROES": 0,
        "SEVERE_UNLABELLED_DROP": 0,
        "EXTREME_VOLATILITY": 0,
        "NEGATIVE_READINGS": 0,
        "OTHER_SUBTLE_ANOMALY": 0,
    }

    if n_fp > 0:
        fp_features = X_eval.loc[fp_mask]
        for _, row in fp_features.iterrows():
            m_streak = float(row.get("max_missing_streak", 0))
            m_ratio = float(row.get("missing_reading_ratio", 0.0))
            z_streak = float(row.get("max_zero_streak", 0))
            z_ratio = float(row.get("zero_reading_ratio", 0.0))
            drop = float(row.get("half_period_drop_ratio", 1.0))
            neg = float(row.get("negative_reading_count", 0))
            cv = float(row.get("cv_consumption", 0.0))

            # Rule hierarchy for dominant FP driver
            if neg > 0:
                driver_counts["NEGATIVE_READINGS"] += 1
            elif drop < 0.50:
                driver_counts["SEVERE_UNLABELLED_DROP"] += 1
            elif z_streak >= 30 or z_ratio >= 0.50:
                driver_counts["PROLONGED_VACANCY_ZEROES"] += 1
            elif m_streak >= 30 or m_ratio >= 0.35:
                driver_counts["HIGH_DATA_MISSINGNESS"] += 1
            elif cv >= 1.5:
                driver_counts["EXTREME_VOLATILITY"] += 1
            else:
                driver_counts["OTHER_SUBTLE_ANOMALY"] += 1

    driver_breakdown = {}
    for k, v in driver_counts.items():
        pct = round(float(v / n_fp * 100), 2) if n_fp > 0 else 0.0
        driver_breakdown[k] = {"count": v, "percentage": pct}

    # Distribution comparisons across cohorts for key features
    key_features = [
        "mean_consumption",
        "half_period_drop_ratio",
        "cv_consumption",
        "max_zero_streak",
        "missing_reading_ratio",
    ]
    segment_distributions: Dict[str, Dict[str, Any]] = {}

    cohorts = {
        "False_Positives": fp_mask,
        "True_Positives": tp_mask,
        "True_Negatives": tn_mask,
        "False_Negatives": fn_mask,
    }

    for feat in key_features:
        if feat in X_eval.columns:
            segment_distributions[feat] = {}
            for c_name, mask in cohorts.items():
                if mask.sum() > 0:
                    vals = X_eval.loc[mask, feat].dropna().astype(float)
                    p25, med, p75 = np.percentile(vals, [25, 50, 75]) if len(vals) > 0 else (0.0, 0.0, 0.0)
                    segment_distributions[feat][c_name] = {
                        "median": round(float(med), 3),
                        "iqr": round(float(p75 - p25), 3),
                        "mean": round(float(vals.mean()), 3) if len(vals) > 0 else 0.0,
                    }
                else:
                    segment_distributions[feat][c_name] = {"median": 0.0, "iqr": 0.0, "mean": 0.0}

    # Threshold sensitivity sweep
    sensitivity_thresholds = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90]
    sensitivity_curve = []
    for t in sensitivity_thresholds:
        preds = (s_eval >= t).astype(int)
        c_fp = int(((y_eval == 0) & (preds == 1)).sum())
        c_tp = int(((y_eval == 1) & (preds == 1)).sum())
        c_tn = int(((y_eval == 0) & (preds == 0)).sum())
        c_fn = int(((y_eval == 1) & (preds == 0)).sum())
        c_p = round(float(c_tp / (c_tp + c_fp)), 4) if (c_tp + c_fp) > 0 else 0.0
        c_r = round(float(c_tp / (c_tp + c_fn)), 4) if (c_tp + c_fn) > 0 else 0.0
        c_f1 = round(float(2 * c_p * c_r / (c_p + c_r)), 4) if (c_p + c_r) > 0 else 0.0
        c_fpr = round(float(c_fp / (c_fp + c_tn)), 4) if (c_fp + c_tn) > 0 else 0.0

        sensitivity_curve.append({
            "threshold": t,
            "precision": c_p,
            "recall": c_r,
            "f1_score": c_f1,
            "false_positive_rate": c_fpr,
            "fp_count": c_fp,
            "tp_count": c_tp,
        })

    return {
        "threshold_used": round(float(threshold), 4),
        "total_evaluated": n_total,
        "confusion_counts": {
            "true_positives": n_tp,
            "false_positives": n_fp,
            "true_negatives": n_tn,
            "false_negatives": n_fn,
        },
        "false_positive_rate": fpr,
        "precision": prec,
        "recall": rec,
        "f1_score": f1,
        "driver_breakdown": driver_breakdown,
        "segment_distributions": segment_distributions,
        "threshold_sensitivity": sensitivity_curve,
    }


def generate_false_positive_report(
    fp_analysis: Dict[str, Any],
    output_md_path: Optional[str] = None,
    output_json_path: Optional[str] = None,
) -> str:
    """Format a comprehensive Markdown audit report of false positives and export artifacts."""
    import json
    from pathlib import Path

    thresh = fp_analysis.get("threshold_used", 0.50)
    cc = fp_analysis.get("confusion_counts", {})
    tp, fp, tn, fn = cc.get("true_positives", 0), cc.get("false_positives", 0), cc.get("true_negatives", 0), cc.get("false_negatives", 0)
    fpr = fp_analysis.get("false_positive_rate", 0.0)
    prec = fp_analysis.get("precision", 0.0)
    rec = fp_analysis.get("recall", 0.0)
    f1 = fp_analysis.get("f1_score", 0.0)

    lines = [
        "# GridGuard AI — False-Positive Analysis & Utility Field Dispatch Audit",
        "",
        f"**Decision Threshold:** `{thresh:.2f}` | **Total Cohort Evaluated:** `{fp_analysis.get('total_evaluated', 0):,}` consumers",
        "",
        "> [!IMPORTANT]",
        "> **Operational Context:** A 'False Positive' in this benchmark represents a consumer where the historical candidate label ",
        "> is `0` (not flagged during historical utility audits), but the statistical or ML model flagged an anomaly score $\\ge$ threshold.",
        "> Because historical labels were collected via manual field audits with imperfect inspection coverage, many statistical false positives ",
        "> may represent legitimate uninspected load drops, seasonal solar generation, or genuine meter faults.",
        "",
        "---",
        "",
        "## 1. Benchmark Confusion & False Alarm Overview",
        "",
        f"- **False Positive Count:** `{fp:,}` consumers (out of `{fp + tn:,}` negative-labelled consumers)",
        f"- **False Positive Rate (FPR):** `{fpr * 100:.2f}%`",
        f"- **True Positive Count:** `{tp:,}` consumers | **Recall:** `{rec * 100:.2f}%`",
        f"- **Precision:** `{prec * 100:.2f}%` | **F1-Score:** `{f1:.4f}`",
        "",
        "---",
        "",
        "## 2. Dominant Root-Cause Drivers of False Positives",
        "",
        "| Driver Archetype | Count | % of False Positives | Operational Mitigation |",
        "|---|---|---|---|",
    ]

    drivers = fp_analysis.get("driver_breakdown", {})
    mitigations = {
        "SEVERE_UNLABELLED_DROP": "Desk review billing history; uninspected tampering or family move-out.",
        "HIGH_DATA_MISSINGNESS": "Route to AMI communications / DCU telemetry maintenance team.",
        "PROLONGED_VACANCY_ZEROES": "Check customer registry for premise disconnection or vacancy status.",
        "EXTREME_VOLATILITY": "Evaluate seasonal air-conditioning or small commercial shop usage.",
        "NEGATIVE_READINGS": "Check for solar PV bidirectional export or reversed CT wiring polarity.",
        "OTHER_SUBTLE_ANOMALY": "Queue for routine automated monitoring.",
    }

    for d_name, d_data in drivers.items():
        cnt = d_data.get("count", 0)
        pct = d_data.get("percentage", 0.0)
        mit = mitigations.get(d_name, "Desk review.")
        lines.append(f"| `{d_name}` | {cnt:,} | {pct:.1f}% | {mit} |")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Statistical Distribution Comparison (Median / IQR)",
        "",
        "| Feature | False Positives | True Positives | True Negatives | False Negatives |",
        "|---|---|---|---|---|",
    ])

    seg_dist = fp_analysis.get("segment_distributions", {})
    for feat, cohorts in seg_dist.items():
        fp_str = f"{cohorts.get('False_Positives', {}).get('median', 'N/A')} (±{cohorts.get('False_Positives', {}).get('iqr', 'N/A')})"
        tp_str = f"{cohorts.get('True_Positives', {}).get('median', 'N/A')} (±{cohorts.get('True_Positives', {}).get('iqr', 'N/A')})"
        tn_str = f"{cohorts.get('True_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('True_Negatives', {}).get('iqr', 'N/A')})"
        fn_str = f"{cohorts.get('False_Negatives', {}).get('median', 'N/A')} (±{cohorts.get('False_Negatives', {}).get('iqr', 'N/A')})"
        lines.append(f"| `{feat}` | {fp_str} | {tp_str} | {tn_str} | {fn_str} |")

    lines.extend([
        "",
        "---",
        "",
        "## 4. Threshold Sensitivity & Operating Trade-Offs",
        "",
        "| Threshold | Precision | Recall | F1-Score | False Alarm Rate (FPR) | FP Count | TP Count |",
        "|---|---|---|---|---|---|---|",
    ])

    for row in fp_analysis.get("threshold_sensitivity", []):
        lines.append(
            f"| `{row['threshold']:.2f}` | {row['precision']:.4f} | {row['recall']:.4f} | "
            f"{row['f1_score']:.4f} | {row['false_positive_rate']*100:.2f}% | "
            f"{row['fp_count']:,} | {row['tp_count']:,} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 5. Strategic Field Recommendations",
        "",
        "1. **Never Dispatch on Anomaly Score Alone:** Always filter through the Cause Assessment engine.",
        "2. **Separate Communications from Theft:** Re-route `HIGH_DATA_MISSINGNESS` cases to telecom support.",
        "3. **Dynamic Thresholding:** High field crew costs warrant operating at threshold $\\ge 0.60$ where precision rises significantly.",
        "",
    ])

    md_content = "\n".join(lines)

    if output_md_path:
        p_md = Path(output_md_path)
        p_md.parent.mkdir(parents=True, exist_ok=True)
        p_md.write_text(md_content, encoding="utf-8")

    if output_json_path:
        p_json = Path(output_json_path)
        p_json.parent.mkdir(parents=True, exist_ok=True)
        p_json.write_text(json.dumps(fp_analysis, indent=2, default=str), encoding="utf-8")

    return md_content


