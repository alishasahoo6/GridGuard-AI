"""Causal sliding-window streaming ingestion and anomaly scoring engine for GridGuard AI.

Maintains strictly causal rolling observation buffers per consumer, handles duplicates
and out-of-order readings, extracts incremental profile features, and evaluates
statistical and ML anomaly detectors in real time with high-resolution latency tracking.
"""

from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from src.classification.cause_assessment import BaselineConfig, assess_probable_cause
from src.classification.inspection_priority import assign_inspection_priority
from src.detection.statistical_detector import StatisticalAnomalyDetector
from src.features.consumer_profiles import calculate_profile_for_series
from src.simulator.stream_generator import StreamReading

logger = logging.getLogger(__name__)


@dataclass
class StreamingAssessment:
    """Real-time forensic evaluation for an individual incoming smart-meter reading.

    Attributes:
        consumer_id: Unique consumer identifier string.
        timestamp: Measurement date string (YYYY-MM-DD).
        consumption_value: Measured energy in kWh (None if missing/telecom drop).
        window_size: Effective number of observations in causal sliding buffer.
        valid_days_in_window: Number of valid positive measurements in buffer.
        anomaly_score: Anomaly severity on [0, 1] continuum.
        review_priority: Operational inspection priority tier ('CRITICAL', 'HIGH', etc.).
        priority_score: Composite 0.0 to 1.0 prioritization score.
        probable_cause: Domain hypothesis or 'REQUIRES_REVIEW'.
        cause_confidence: Confidence level or 'NOT_AVAILABLE'.
        contributing_signals: Key feature deviations triggering the score.
        data_quality_warnings: Specific telemetry alerts (negative readings, blackout streaks).
        latency_ms: Processing and inference execution latency in milliseconds.
        is_simulated: Always True to clearly distinguish synthetic stream data.
    """
    consumer_id: str
    timestamp: str
    consumption_value: Optional[float]
    window_size: int
    valid_days_in_window: int
    anomaly_score: float
    review_priority: str
    priority_score: float
    probable_cause: str
    cause_confidence: str
    contributing_signals: List[str] = field(default_factory=list)
    data_quality_warnings: List[str] = field(default_factory=list)
    latency_ms: float = 0.0
    is_simulated: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CausalStreamProcessor:
    """Maintains causal rolling windows and evaluates streaming smart-meter telemetry."""

    def __init__(
        self,
        window_size: int = 30,
        detector: Optional[Any] = None,
        min_history_days: int = 5,
        baseline_config: Optional[BaselineConfig] = None,
    ) -> None:
        self.window_size = window_size
        self.min_history_days = min_history_days
        
        # Detector instance (defaults to StatisticalAnomalyDetector)
        if detector is None:
            self.detector = StatisticalAnomalyDetector(
                version="stream_statistical_v1.0",
                min_history_days=min_history_days,
            )
            self.detector.is_fitted = True
        else:
            self.detector = detector

        # Streaming baseline configuration (defaults to streaming context adapted to window size)
        if baseline_config is None:
            self.baseline_config = BaselineConfig.streaming(
                window_size=window_size,
                min_history_days=window_size,
                min_baseline_valid_days=window_size,
            )
        else:
            self.baseline_config = baseline_config

        # Per-consumer sliding window buffer: consumer_id -> List of dicts
        self.buffers: Dict[str, List[Dict[str, Any]]] = {}

        # High-resolution latency history (milliseconds)
        self.latency_records: List[float] = []

    def ingest_reading(self, reading: StreamReading) -> StreamingAssessment:
        """Process a single incoming reading through the causal streaming pipeline.

        GUARANTEES:
          1. Strictly causal: features evaluate observations with tau <= current reading timestamp.
          2. Deduplication: duplicate readings for the same consumer-day update existing records.
          3. Out-of-order tolerance: maintains internal buffers strictly sorted by timestamp.
          4. Zero vs Missing distinction: None is preserved as missing; 0.0 is zero consumption.
        """
        t0 = time.perf_counter()
        cid = reading.consumer_id

        if cid not in self.buffers:
            self.buffers[cid] = []

        buf = self.buffers[cid]

        # 1. Deduplication & Ingestion
        reading_date = reading.timestamp[:10]
        c_val = reading.consumption_value

        existing_idx = next((i for i, r in enumerate(buf) if r["timestamp"] == reading_date), None)
        if existing_idx is not None:
            # Update duplicate reading
            buf[existing_idx] = {
                "timestamp": reading_date,
                "consumption_value": c_val,
                "flags": reading.data_quality_flags,
            }
        else:
            buf.append({
                "timestamp": reading_date,
                "consumption_value": c_val,
                "flags": reading.data_quality_flags,
            })

        # 2. Sort buffer by timestamp to handle out-of-order arrivals
        buf.sort(key=lambda r: r["timestamp"])

        # 3. Maintain sliding window size (keep only most recent W observations)
        if len(buf) > self.window_size:
            self.buffers[cid] = buf[-self.window_size:]
            buf = self.buffers[cid]

        # 4. Extract arrays for feature engineering
        timestamps = [r["timestamp"] for r in buf]
        val_list = [r["consumption_value"] for r in buf]
        
        # Explicit distinction between missing (NaN) and zero consumption (0.0)
        readings_arr = np.array(
            [np.nan if v is None else float(v) for v in val_list],
            dtype=float,
        )

        dates = [datetime.strptime(t, "%Y-%m-%d") for t in timestamps]

        # 5. Incremental feature extraction over causal sliding window
        feature_dict = calculate_profile_for_series(
            readings=readings_arr,
            dates=dates,
        )
        feature_dict["total_days"] = len(buf)
        feature_dict["consumer_id"] = cid
        # Measure the outage at this reading, excluding older gaps and future readings.
        expected_date = datetime.strptime(reading_date, "%Y-%m-%d")
        trailing_missing_days = 0
        for date, value in zip(reversed(dates), reversed(readings_arr)):
            if date > expected_date:
                continue
            if date != expected_date or not np.isnan(value):
                break
            trailing_missing_days += 1
            expected_date -= timedelta(days=1)
        feature_dict["trailing_missing_days"] = trailing_missing_days
        feat_series = pd.Series(feature_dict)

        # 6. Incremental Anomaly Scoring
        valid_days = int(feat_series.get("valid_days_count", 0))

        if valid_days < self.min_history_days:
            anomaly_score = 0.0
            signals = []
            warnings = [f"INSUFFICIENT_HISTORY: {valid_days} valid days in buffer (min: {self.min_history_days})"]
        else:
            if hasattr(self.detector, "score_consumer"):
                anomaly_score, signals, warnings = self.detector.score_consumer(feat_series)
            else:
                # Scikit-learn style detector (e.g. IsolationForestDetector)
                df_single = pd.DataFrame([feat_series])
                scores_df = self.detector.predict_scores(df_single, source_dataset="VIRTUAL_SIMULATOR")
                anomaly_score = float(scores_df["anomaly_score"].iloc[0])
                signals = scores_df["contributing_features"].iloc[0] if "contributing_features" in scores_df else []
                warnings = scores_df["warnings"].iloc[0] if "warnings" in scores_df else []

        # 7. Root-Cause Assessment & Operational Priority
        cause_res = assess_probable_cause(
            consumer_id=cid,
            feature_row=feat_series,
            anomaly_score=anomaly_score,
            threshold=0.50,
            baseline_config=self.baseline_config,
        )

        priority_res = assign_inspection_priority(
            consumer_id=cid,
            anomaly_score=anomaly_score,
            feature_row=feat_series,
            cause_assessment=cause_res,
        )

        t1 = time.perf_counter()
        latency_ms = round((t1 - t0) * 1000.0, 3)
        self.latency_records.append(latency_ms)

        # Combine warnings
        all_warnings = list(set(warnings + priority_res.data_quality_concerns))

        return StreamingAssessment(
            consumer_id=cid,
            timestamp=reading_date,
            consumption_value=c_val,
            window_size=len(buf),
            valid_days_in_window=valid_days,
            anomaly_score=anomaly_score,
            review_priority=priority_res.priority.value,
            priority_score=priority_res.priority_score,
            probable_cause=cause_res.probable_cause.value,
            cause_confidence=cause_res.cause_confidence,
            contributing_signals=signals,
            data_quality_warnings=all_warnings,
            latency_ms=latency_ms,
            is_simulated=True,
        )

    def ingest_batch(self, readings: List[StreamReading]) -> List[StreamingAssessment]:
        """Ingest a batch of readings sequentially."""
        return [self.ingest_reading(r) for r in readings]

    def get_latency_summary(self) -> Dict[str, float]:
        """Calculate processing latency statistics in milliseconds."""
        if not self.latency_records:
            return {"count": 0, "mean_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}

        arr = np.array(self.latency_records)
        return {
            "count": len(arr),
            "mean_ms": round(float(np.mean(arr)), 3),
            "p50_ms": round(float(np.median(arr)), 3),
            "p95_ms": round(float(np.percentile(arr, 95)), 3),
            "max_ms": round(float(np.max(arr)), 3),
        }

    def reset(self) -> None:
        """Clear all sliding window buffers and latency records."""
        self.buffers.clear()
        self.latency_records.clear()

