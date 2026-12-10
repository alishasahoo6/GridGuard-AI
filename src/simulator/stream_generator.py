"""Virtual smart-meter telemetry stream generator for GridGuard AI.

Generates realistic timestamped electricity consumption readings across multiple
simulated consumers using documented baseline profiles, diurnal variations, and
controllable random seeds.
"""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class StreamReading:
    """Individual incoming smart-meter telemetry reading.

    Attributes:
        consumer_id: Unique identifier string for the simulated consumer.
        timestamp: Measurement date string in YYYY-MM-DD format.
        consumption_value: Measured energy consumption in kWh (None if missing/blackout).
        consumer_type: Consumer category ('RESIDENTIAL' or 'COMMERCIAL').
        feeder_id: Parent distribution feeder circuit.
        is_simulated: Always True to clearly distinguish synthetic data.
        data_quality_flags: Comma-delimited quality tags (e.g. 'VALID', 'MISSING_VALUE').
    """
    consumer_id: str
    timestamp: str
    consumption_value: Optional[float]
    consumer_type: str = "RESIDENTIAL"
    feeder_id: str = "FEEDER_NORTH_01"
    is_simulated: bool = True
    data_quality_flags: str = "VALID"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class VirtualStreamGenerator:
    """Configurable synthetic smart-meter stream generator.

    Produces realistic daily load streams with weekday/weekend cycles,
    weather-correlated seasonal shifts, and random baseline load variations.
    """

    def __init__(
        self,
        num_consumers: int = 5,
        start_date: str = "2026-01-01",
        feeder_id: str = "FEEDER_NORTH_01",
        random_seed: int = 42,
    ) -> None:
        self.num_consumers = num_consumers
        self.start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
        self.feeder_id = feeder_id
        self.random_seed = random_seed
        self.current_step = 0

        # Deterministically initialize baseline parameters per consumer
        rng = np.random.RandomState(random_seed)
        self.consumer_profiles: Dict[str, Dict[str, Any]] = {}

        for i in range(1, num_consumers + 1):
            cid = f"SIM_CONS_{i:03d}"
            c_type = "COMMERCIAL" if (i % 4 == 0) else "RESIDENTIAL"
            base_mean = rng.uniform(25.0, 50.0) if c_type == "COMMERCIAL" else rng.uniform(8.0, 22.0)
            base_std = base_mean * rng.uniform(0.12, 0.25)
            weekend_factor = 0.55 if c_type == "COMMERCIAL" else 1.25

            self.consumer_profiles[cid] = {
                "consumer_id": cid,
                "consumer_type": c_type,
                "base_mean": base_mean,
                "base_std": base_std,
                "weekend_factor": weekend_factor,
                "seed": random_seed + i * 100,
            }

    def generate_reading(
        self,
        consumer_id: str,
        step_index: Optional[int] = None,
    ) -> StreamReading:
        """Generate a single baseline reading for a specific consumer at a given step.

        Args:
            consumer_id: Identifier of the simulated consumer.
            step_index: Sequential day step (defaults to generator current_step).

        Returns:
            StreamReading dataclass instance.
        """
        if consumer_id not in self.consumer_profiles:
            raise KeyError(f"Unknown consumer_id: {consumer_id}")

        step = self.current_step if step_index is None else step_index
        reading_date = self.start_date + timedelta(days=step)
        prof = self.consumer_profiles[consumer_id]

        # Deterministic pseudo-randomness for this consumer and step
        step_rng = np.random.RandomState(prof["seed"] + step)

        # Baseline calculation with day-of-week modulation
        is_weekend = reading_date.weekday() >= 5
        day_factor = prof["weekend_factor"] if is_weekend else 1.0

        raw_val = step_rng.normal(prof["base_mean"] * day_factor, prof["base_std"])
        clean_val = round(max(0.05, float(raw_val)), 3)

        return StreamReading(
            consumer_id=consumer_id,
            timestamp=reading_date.strftime("%Y-%m-%d"),
            consumption_value=clean_val,
            consumer_type=prof["consumer_type"],
            feeder_id=self.feeder_id,
            is_simulated=True,
            data_quality_flags="VALID",
        )

    def generate_step(self) -> List[StreamReading]:
        """Generate readings for all simulated consumers for the current step and advance by 1 day."""
        readings = [
            self.generate_reading(cid, self.current_step)
            for cid in self.consumer_profiles
        ]
        self.current_step += 1
        return readings

    def generate_history(self, days: int) -> List[StreamReading]:
        """Generate a multi-day continuous baseline stream history for all consumers."""
        all_readings: List[StreamReading] = []
        for _ in range(days):
            all_readings.extend(self.generate_step())
        return all_readings

    def reset(self) -> None:
        """Reset the generator back to step 0."""
        self.current_step = 0

