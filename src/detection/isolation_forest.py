"""Isolation Forest anomaly detection model for GridGuard AI.

Uses Scikit-learn's Isolation Forest with robust feature scaling and imputation
fitted strictly on designated training data.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import RobustScaler


class IsolationForestDetector:
    """Isolation Forest anomaly detector for smart grid consumption profiles.

    Attributes:
        n_estimators: Number of isolation trees (default: 100).
        max_samples: Number of samples to draw to train each tree.
        contamination: Expected proportion of outliers in the data.
        random_state: Seed for reproducible tree construction.
    """

    def __init__(
        self,
        n_estimators: int = 100,
        max_samples: Union[str, int, float] = "auto",
        contamination: Union[str, float] = "auto",
        random_state: int = 42,
        version: str = "iforest_v1.0",
    ) -> None:
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state
        self.version = version

        # Preprocessors
        self.imputer = SimpleImputer(strategy="median")
        self.scaler = RobustScaler()
        self.model = IsolationForest(
            n_estimators=self.n_estimators,
            max_samples=self.max_samples,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=-1,
        )

        self.feature_columns: List[str] = []
        self.train_score_min: float = 0.0
        self.train_score_max: float = 1.0
        self.feature_medians_: Dict[str, float] = {}
        self.feature_iqrs_: Dict[str, float] = {}
        self.is_fitted: bool = False

    def _select_numeric_features(self, df: pd.DataFrame) -> Tuple[List[str], pd.DataFrame]:
        """Extract purely numeric feature columns, excluding IDs and labels."""
        exclude_cols = {"consumer_id", "source_dataset", "target_label", "FLAG", "CHK_STATE"}
        num_cols = [
            c for c in df.columns
            if c not in exclude_cols and pd.api.types.is_numeric_dtype(df[c])
        ]
        return num_cols, df[num_cols]

    def fit(self, X_train: pd.DataFrame) -> "IsolationForestDetector":
        """Fit imputer, scaler, and isolation forest strictly on training data."""
        self.feature_columns, X_num = self._select_numeric_features(X_train)

        if not self.feature_columns:
            raise ValueError("No numeric features found to train Isolation Forest.")

        # Compute training medians and IQRs for feature attribution explanations
        for col in self.feature_columns:
            col_s = X_num[col].dropna()
            self.feature_medians_[col] = float(col_s.median()) if not col_s.empty else 0.0
            p25 = float(np.percentile(col_s, 25)) if not col_s.empty else 0.0
            p75 = float(np.percentile(col_s, 75)) if not col_s.empty else 0.0
            self.feature_iqrs_[col] = max(1e-4, p75 - p25)

        # Fit preprocessing pipeline on training data ONLY
        X_imputed = self.imputer.fit_transform(X_num)
        X_scaled = self.scaler.fit_transform(X_imputed)

        self.model.fit(X_scaled)

        # Calibrate normalization bounds using raw training decision scores
        raw_train_scores = -self.model.decision_function(X_scaled)
        self.train_score_min = float(np.percentile(raw_train_scores, 1))
        self.train_score_max = float(np.percentile(raw_train_scores, 99))
        if self.train_score_max <= self.train_score_min:
            self.train_score_max = self.train_score_min + 1.0

        self.is_fitted = True
        return self

    def _generate_feature_contributions(self, row: pd.Series) -> List[str]:
        """Identify top contributing feature deviations relative to training medians."""
        deviations = []
        for col in self.feature_columns:
            val = row.get(col)
            if pd.notna(val) and col in self.feature_medians_:
                med = self.feature_medians_[col]
                iqr = self.feature_iqrs_[col]
                # Normalized robust deviation
                z_robust = abs(float(val) - med) / iqr
                deviations.append((col, float(val), z_robust))

        # Sort by largest deviation
        deviations.sort(key=lambda x: x[2], reverse=True)
        top_deviations = deviations[:3]

        reasons = []
        for col, val, z in top_deviations:
            if z >= 2.0:
                reasons.append(f"{col}={val:.2f} (dev: {z:.1f}x IQR)")

        return reasons

    def predict_scores(
        self,
        X: pd.DataFrame,
        source_dataset: str = "unknown",
        detection_window: str = "full_history",
    ) -> pd.DataFrame:
        """Inference pipeline returning standardized detection output."""
        if not self.is_fitted:
            raise RuntimeError("Model is not fitted. Call fit(X_train) first.")

        # Align features to training schema
        missing_in_input = [c for c in self.feature_columns if c not in X.columns]
        X_aligned = X.copy()
        for mc in missing_in_input:
            X_aligned[mc] = self.feature_medians_.get(mc, 0.0)

        X_num = X_aligned[self.feature_columns]

        # Apply training-fitted imputer and scaler
        X_imputed = self.imputer.transform(X_num)
        X_scaled = self.scaler.transform(X_imputed)

        # Raw scores: negative decision_function => higher value means more isolated/anomalous
        raw_scores = -self.model.decision_function(X_scaled)

        # Normalize score to [0, 1] using training distribution bounds
        norm_scores = np.clip(
            (raw_scores - self.train_score_min) / (self.train_score_max - self.train_score_min),
            0.0,
            1.0,
        )

        results = []
        has_id = "consumer_id" in X.columns

        for i, (_, row) in enumerate(X.iterrows()):
            cid = str(row["consumer_id"]) if has_id else str(row.name)
            score = round(float(norm_scores[i]), 4)
            contribs = self._generate_feature_contributions(row)

            warnings = []
            if row.get("valid_days_count", 100) < 30:
                warnings.append("INSUFFICIENT_HISTORY: Under 30 valid readings")
            if row.get("negative_reading_count", 0) > 0:
                warnings.append(f"Contains {int(row['negative_reading_count'])} negative readings")

            results.append({
                "consumer_id": cid,
                "source_dataset": source_dataset,
                "anomaly_score": score,
                "detection_window": detection_window,
                "contributing_features": "; ".join(contribs) if contribs else "Nominal usage",
                "data_quality_warnings": "; ".join(warnings) if warnings else "None",
                "model_version": self.version,
            })

        df_out = pd.DataFrame(results)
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

    def save(self, filepath: Path) -> None:
        """Serialize detector and preprocessing state to disk."""
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, filepath)

    @classmethod
    def load(cls, filepath: Path) -> "IsolationForestDetector":
        """Load serialized detector from disk."""
        return joblib.load(filepath)
