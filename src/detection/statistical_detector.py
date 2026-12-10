"""Robust statistical anomaly detector for GridGuard AI.

Calculates composite behavioral deviation scores based on robust quantiles,
sudden consumption suppression, excess zero-streaks, and erratic volatility.
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


class StatisticalAnomalyDetector:
    """Statistical anomaly scorer for smart-meter consumer profiles.

    Evaluates multi-dimensional consumption irregularities:
    1. Drop Score: Macro reduction in latter observation window vs historical baseline.
    2. Volatility Score: Extreme load variance normalized by consumption scale.
    3. Inactivity Score: Long streaks of zero-consumption readings.
    4. Data Quality Score: Negative readings and prolonged missingness streaks.

    CRITICAL: Scores represent anomaly severity on a [0, 1] continuum,
    NOT probabilities of confirmed electricity theft.
    """

    def __init__(
        self,
        weight_drop: float = 0.35,
        weight_zero_streak: float = 0.25,
        weight_volatility: float = 0.20,
        weight_missing: float = 0.10,
        weight_negative: float = 0.10,
        min_history_days: int = 30,
        version: str = "statistical_v1.0",
    ) -> None:
        self.weight_drop = weight_drop
        self.weight_zero_streak = weight_zero_streak
        self.weight_volatility = weight_volatility
        self.weight_missing = weight_missing
        self.weight_negative = weight_negative
        self.min_history_days = min_history_days
        self.version = version

        # Population reference parameters learned strictly on training cohort
        self.train_p95_cv: float = 1.0
        self.train_p95_zero_streak: float = 30.0
        self.train_p95_missing_streak: float = 30.0
        self.is_fitted: bool = False

    def fit(self, X_train: pd.DataFrame) -> "StatisticalAnomalyDetector":
        """Learn population reference quantiles strictly from training cohort features."""
        if "cv_consumption" in X_train.columns:
            self.train_p95_cv = float(np.nanpercentile(X_train["cv_consumption"].dropna(), 95)) or 1.0
        if "max_zero_streak" in X_train.columns:
            self.train_p95_zero_streak = float(np.nanpercentile(X_train["max_zero_streak"].dropna(), 95)) or 30.0
        if "max_missing_streak" in X_train.columns:
            self.train_p95_missing_streak = float(np.nanpercentile(X_train["max_missing_streak"].dropna(), 95)) or 30.0

        self.is_fitted = True
        return self

    def score_consumer(self, row: pd.Series) -> Tuple[float, List[str], List[str]]:
        """Score a single consumer profile row.

        Returns:
            (anomaly_score, contributing_features, quality_warnings)
        """
        warnings = []
        contributors = []

        valid_days = row.get("valid_days_count", 0)
        if valid_days < self.min_history_days:
            warnings.append(f"INSUFFICIENT_HISTORY: Only {valid_days} valid days (minimum: {self.min_history_days}).")

        # 1. Drop Score: half_period_drop_ratio < 1.0 indicates reduction in latter half
        drop_ratio = row.get("half_period_drop_ratio", 1.0)
        if pd.isna(drop_ratio):
            drop_score = 0.0
        elif drop_ratio < 0.2:
            drop_score = 1.0
            contributors.append("Severe consumption drop (>80% reduction in latter half)")
        elif drop_ratio < 0.5:
            drop_score = 0.7
            contributors.append("Substantial consumption drop (>50% reduction in latter half)")
        elif drop_ratio < 0.8:
            drop_score = 0.35
        else:
            drop_score = 0.0

        # 2. Zero Streak Score
        zero_streak = row.get("max_zero_streak", 0)
        zero_score = min(1.0, zero_streak / (self.train_p95_zero_streak or 30.0))
        if zero_streak >= 14:
            contributors.append(f"Extended zero-consumption streak ({zero_streak} consecutive days)")

        # 3. Volatility Score
        cv = row.get("cv_consumption", 0.0)
        vol_score = min(1.0, cv / (self.train_p95_cv or 1.0))
        if cv > (self.train_p95_cv * 1.5):
            contributors.append(f"Extreme consumption volatility (CV={cv:.2f})")

        # 4. Missing Streak Score
        missing_streak = row.get("max_missing_streak", 0)
        missing_score = min(1.0, missing_streak / (self.train_p95_missing_streak or 30.0))
        if missing_streak >= 30:
            warnings.append(f"Prolonged telemetry blackout ({missing_streak} consecutive missing days)")

        # 5. Negative Reading Score
        neg_count = row.get("negative_reading_count", 0)
        if neg_count > 0:
            neg_score = min(1.0, neg_count / 10.0)
            warnings.append(f"Physical anomaly: {neg_count} negative consumption readings")
            contributors.append(f"Negative readings detected ({neg_count} days)")
        else:
            neg_score = 0.0

        composite_score = (
            self.weight_drop * drop_score
            + self.weight_zero_streak * zero_score
            + self.weight_volatility * vol_score
            + self.weight_missing * missing_score
            + self.weight_negative * neg_score
        )
        composite_score = round(float(np.clip(composite_score, 0.0, 1.0)), 4)

        return composite_score, contributors, warnings

    def predict_scores(
        self,
        X: pd.DataFrame,
        source_dataset: str = "unknown",
        detection_window: str = "full_history",
    ) -> pd.DataFrame:
        """Score a batch of consumer profiles.

        Returns:
            Standardized inference DataFrame.
        """
        if not self.is_fitted:
            self.fit(X)

        results = []
        has_id = "consumer_id" in X.columns
        for _, row in X.iterrows():
            cid = str(row["consumer_id"]) if has_id else str(row.name)
            score, contributors, warnings = self.score_consumer(row)

            results.append({
                "consumer_id": cid,
                "source_dataset": source_dataset,
                "anomaly_score": score,
                "detection_window": detection_window,
                "contributing_features": "; ".join(contributors) if contributors else "Nominal usage pattern",
                "data_quality_warnings": "; ".join(warnings) if warnings else "None",
                "model_version": self.version,
            })

        df_out = pd.DataFrame(results)
        # Compute 1-based ranks (1 = most anomalous)
        df_out["anomaly_rank"] = df_out["anomaly_score"].rank(ascending=False, method="min").astype(int)

        ordered_cols = [
            "consumer_id",
            "source_dataset",
            "anomaly_score",
            "anomaly_rank",
            "detection_window",
            "contributing_features",
            "data_quality_warnings",
            "model_version",
        ]
        return df_out[ordered_cols].sort_values("anomaly_rank")
