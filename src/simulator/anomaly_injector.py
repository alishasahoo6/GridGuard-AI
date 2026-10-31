"""Configurable smart-meter anomaly injection harness for GridGuard AI.

Applies parameterized physical tampering, communication dropouts, premises vacancy,
meter malfunctions, and data hygiene faults to incoming simulated streams.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
import numpy as np

from src.simulator.stream_generator import StreamReading


class AnomalyScenario(str, Enum):
    """Supported simulation anomaly scenarios."""
    NORMAL = "NORMAL"
    SUSTAINED_DROP = "SUSTAINED_DROP"
    PROLONGED_ZERO = "PROLONGED_ZERO"
    COMMUNICATION_BLACKOUT = "COMMUNICATION_BLACKOUT"
    TEMPORARY_REDUCTION = "TEMPORARY_REDUCTION"
    METER_MALFUNCTION = "METER_MALFUNCTION"
    NOISY_READINGS = "NOISY_READINGS"
    DUPLICATE_READINGS = "DUPLICATE_READINGS"
    OUT_OF_ORDER_READINGS = "OUT_OF_ORDER_READINGS"
    DUPLICATE_AND_OUT_OF_ORDER = "DUPLICATE_AND_OUT_OF_ORDER"
    REVERSE_FLOW = "REVERSE_FLOW"


class StreamAnomalyInjector:
    """Injects parameterized anomalies into simulated smart-meter readings."""

    def __init__(
        self,
        scenario: AnomalyScenario = AnomalyScenario.NORMAL,
        target_consumer_id: Optional[str] = None,
        start_step: int = 15,
        duration_steps: Optional[int] = None,
        severity: float = 0.70,
        random_seed: int = 42,
    ) -> None:
        self.scenario = scenario
        self.target_consumer_id = target_consumer_id
        self.start_step = start_step
        self.duration_steps = duration_steps
        self.severity = severity
        self.random_seed = random_seed
        self.rng = np.random.RandomState(random_seed)

    def is_active(self, step: int) -> bool:
        """Check if the anomaly scenario is active at the given step."""
        if self.scenario == AnomalyScenario.NORMAL:
            return False
        if step < self.start_step:
            return False
        if self.duration_steps is not None and step >= (self.start_step + self.duration_steps):
            return False
        return True

    def transform_reading(
        self,
        reading: StreamReading,
        current_step: int,
    ) -> List[StreamReading]:
        """Apply the active anomaly scenario to an incoming reading.

        Returns:
            A list containing the transformed reading (or multiple readings for duplicates).
        """
        # If this reading is not for the target consumer (or all consumers if target is None), return as is
        if self.target_consumer_id and reading.consumer_id != self.target_consumer_id:
            return [reading]

        if not self.is_active(current_step):
            return [reading]

        # 1. Sustained Drop (e.g. 70% reduction mimicking meter bypass or shunt)
        if self.scenario == AnomalyScenario.SUSTAINED_DROP:
            orig = reading.consumption_value or 0.0
            reduced = round(max(0.1, orig * (1.0 - self.severity)), 3)
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=reduced,
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="VALID",
                )
            ]

        # 2. Prolonged Zero Readings (e.g. premises vacancy or total bypass)
        if self.scenario == AnomalyScenario.PROLONGED_ZERO:
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=0.0,
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="ZERO_READING",
                )
            ]

        # 3. Communication Blackout (AMI gateway drop / missing packets)
        if self.scenario == AnomalyScenario.COMMUNICATION_BLACKOUT:
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=None,
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="MISSING_VALUE",
                )
            ]

        # 4. Temporary Legitimate Reduction (e.g. 10-day vacation)
        if self.scenario == AnomalyScenario.TEMPORARY_REDUCTION:
            orig = reading.consumption_value or 0.0
            reduced = round(max(0.1, orig * 0.35), 3)
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=reduced,
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="VALID",
                )
            ]

        # 5. Meter Malfunction (Negative readings / CT polarity or frozen constant register)
        if self.scenario == AnomalyScenario.METER_MALFUNCTION:
            if current_step % 2 == 0:
                # Negative reading glitch
                return [
                    StreamReading(
                        consumer_id=reading.consumer_id,
                        timestamp=reading.timestamp,
                        consumption_value=-round(self.rng.uniform(5.0, 20.0), 2),
                        consumer_type=reading.consumer_type,
                        feeder_id=reading.feeder_id,
                        is_simulated=True,
                        data_quality_flags="NEGATIVE_READING",
                    )
                ]
            else:
                # Frozen constant non-zero register
                return [
                    StreamReading(
                        consumer_id=reading.consumer_id,
                        timestamp=reading.timestamp,
                        consumption_value=12.345,
                        consumer_type=reading.consumer_type,
                        feeder_id=reading.feeder_id,
                        is_simulated=True,
                        data_quality_flags="VALID",
                    )
                ]

        # 6. Reverse Flow (Explicit unmetered solar injection)
        if self.scenario == AnomalyScenario.REVERSE_FLOW:
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=-round(self.rng.uniform(8.0, 18.0), 2),
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="NEGATIVE_READING",
                )
            ]

        # 7. Noisy Erratic Readings
        if self.scenario == AnomalyScenario.NOISY_READINGS:
            orig = reading.consumption_value or 15.0
            mult = float(self.rng.choice([0.1, 3.5, 0.25, 4.2, 0.05, 2.8]))
            noisy_val = round(max(0.1, orig * mult), 3)
            return [
                StreamReading(
                    consumer_id=reading.consumer_id,
                    timestamp=reading.timestamp,
                    consumption_value=noisy_val,
                    consumer_type=reading.consumer_type,
                    feeder_id=reading.feeder_id,
                    is_simulated=True,
                    data_quality_flags="VALID",
                )
            ]

        # 8. Duplicate Readings Only
        if self.scenario == AnomalyScenario.DUPLICATE_READINGS:
            dup_reading = StreamReading(
                consumer_id=reading.consumer_id,
                timestamp=reading.timestamp,
                consumption_value=reading.consumption_value,
                consumer_type=reading.consumer_type,
                feeder_id=reading.feeder_id,
                is_simulated=True,
                data_quality_flags="DUPLICATE_READING",
            )
            return [reading, dup_reading]

        # 9. Out-of-Order Readings Only
        if self.scenario == AnomalyScenario.OUT_OF_ORDER_READINGS:
            from datetime import datetime, timedelta
            cur_dt = datetime.strptime(reading.timestamp, "%Y-%m-%d")
            past_dt = cur_dt - timedelta(days=2)
            delayed_reading = StreamReading(
                consumer_id=reading.consumer_id,
                timestamp=past_dt.strftime("%Y-%m-%d"),
                consumption_value=reading.consumption_value,
                consumer_type=reading.consumer_type,
                feeder_id=reading.feeder_id,
                is_simulated=True,
                data_quality_flags="VALID",
            )
            # Emit today's reading first, followed by the delayed past reading
            return [reading, delayed_reading]

        # 10. Duplicate and Out-of-Order Readings
        if self.scenario == AnomalyScenario.DUPLICATE_AND_OUT_OF_ORDER:
            # Emit the normal reading PLUS a conflicting duplicate reading for the same timestamp
            dup_reading = StreamReading(
                consumer_id=reading.consumer_id,
                timestamp=reading.timestamp,
                consumption_value=round((reading.consumption_value or 10.0) * 1.5, 3),
                consumer_type=reading.consumer_type,
                feeder_id=reading.feeder_id,
                is_simulated=True,
                data_quality_flags="DUPLICATE_READING",
            )
            # Emit in reverse order to test sorting
            return [dup_reading, reading]

        return [reading]

