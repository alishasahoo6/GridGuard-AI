"""Deterministic unit and integration tests for GridGuard AI virtual simulator.

Verifies synthetic smart-meter stream generation, anomaly injection scenarios,
causal sliding-window processing, out-of-order/duplicate handling, zero vs missing
separation, and consumer isolation.
"""

from datetime import datetime
import unittest
import numpy as np
import pandas as pd

from src.simulator.anomaly_injector import AnomalyScenario, StreamAnomalyInjector
from src.simulator.stream_generator import StreamReading, VirtualStreamGenerator
from src.simulator.stream_processor import CausalStreamProcessor, StreamingAssessment


class TestVirtualStreamGenerator(unittest.TestCase):
    """Test suite for synthetic smart-meter stream generation."""

    def setUp(self) -> None:
        self.generator = VirtualStreamGenerator(
            num_consumers=3,
            start_date="2026-01-01",
            random_seed=42,
        )

    def test_deterministic_stream_generation(self) -> None:
        """Verify stream generator produces identical reproducible readings with fixed seed."""
        gen1 = VirtualStreamGenerator(num_consumers=2, random_seed=123)
        gen2 = VirtualStreamGenerator(num_consumers=2, random_seed=123)

        readings1 = gen1.generate_step()
        readings2 = gen2.generate_step()

        self.assertEqual(len(readings1), 2)
        self.assertEqual(readings1[0].consumption_value, readings2[0].consumption_value)
        self.assertEqual(readings1[1].consumption_value, readings2[1].consumption_value)
        self.assertTrue(readings1[0].is_simulated)

    def test_multi_day_continuous_generation(self) -> None:
        """Verify sequential dates advance properly across multi-day history."""
        history = self.generator.generate_history(days=10)
        # 3 consumers * 10 days = 30 readings
        self.assertEqual(len(history), 30)
        c1_readings = [r for r in history if r.consumer_id == "SIM_CONS_001"]
        self.assertEqual(len(c1_readings), 10)
        self.assertEqual(c1_readings[0].timestamp, "2026-01-01")
        self.assertEqual(c1_readings[9].timestamp, "2026-01-10")

    def test_reset_restores_step_zero(self) -> None:
        """Verify generator reset restarts stream from step 0."""
        self.generator.generate_history(days=5)
        self.assertEqual(self.generator.current_step, 5)
        self.generator.reset()
        self.assertEqual(self.generator.current_step, 0)
        first_reading = self.generator.generate_reading("SIM_CONS_001")
        self.assertEqual(first_reading.timestamp, "2026-01-01")


class TestStreamAnomalyInjector(unittest.TestCase):
    """Test suite for anomaly injection scenarios."""

    def setUp(self) -> None:
        self.base_reading = StreamReading(
            consumer_id="SIM_CONS_001",
            timestamp="2026-01-20",
            consumption_value=20.0,
            consumer_type="RESIDENTIAL",
            feeder_id="FEEDER_NORTH_01",
            is_simulated=True,
            data_quality_flags="VALID",
        )

    def test_sustained_drop_injection(self) -> None:
        """Verify 70% sustained drop is applied when step >= start_step."""
        injector = StreamAnomalyInjector(
            scenario=AnomalyScenario.SUSTAINED_DROP,
            target_consumer_id="SIM_CONS_001",
            start_step=10,
            severity=0.70,
        )

        # Before start_step: unchanged
        res_before = injector.transform_reading(self.base_reading, current_step=5)
        self.assertEqual(res_before[0].consumption_value, 20.0)

        # At start_step: 70% drop -> 20.0 * 0.30 = 6.0 kWh
        res_active = injector.transform_reading(self.base_reading, current_step=12)
        self.assertAlmostEqual(res_active[0].consumption_value, 6.0, delta=0.01)

    def test_prolonged_zero_injection(self) -> None:
        """Verify prolonged zero readings are injected with ZERO_READING flag."""
        injector = StreamAnomalyInjector(
            scenario=AnomalyScenario.PROLONGED_ZERO,
            target_consumer_id="SIM_CONS_001",
            start_step=5,
        )

        res = injector.transform_reading(self.base_reading, current_step=6)
        self.assertEqual(res[0].consumption_value, 0.0)
        self.assertEqual(res[0].data_quality_flags, "ZERO_READING")

    def test_communication_blackout_injection(self) -> None:
        """Verify communication blackout sets consumption to None with MISSING_VALUE flag."""
        injector = StreamAnomalyInjector(
            scenario=AnomalyScenario.COMMUNICATION_BLACKOUT,
            target_consumer_id="SIM_CONS_001",
            start_step=5,
        )

        res = injector.transform_reading(self.base_reading, current_step=7)
        self.assertIsNone(res[0].consumption_value)
        self.assertEqual(res[0].data_quality_flags, "MISSING_VALUE")

    def test_meter_malfunction_negative_and_frozen(self) -> None:
        """Verify meter malfunction injects negative readings and frozen values."""
        injector = StreamAnomalyInjector(
            scenario=AnomalyScenario.METER_MALFUNCTION,
            target_consumer_id="SIM_CONS_001",
            start_step=5,
            random_seed=42,
        )

        # Even step -> negative reading
        res_neg = injector.transform_reading(self.base_reading, current_step=6)
        self.assertLess(res_neg[0].consumption_value, 0.0)
        self.assertEqual(res_neg[0].data_quality_flags, "NEGATIVE_READING")

        # Odd step -> frozen constant value
        res_frozen = injector.transform_reading(self.base_reading, current_step=7)
        self.assertEqual(res_frozen[0].consumption_value, 12.345)

    def test_duplicate_readings_injection(self) -> None:
        """Verify duplicate injection returns both conflicting records."""
        injector = StreamAnomalyInjector(
            scenario=AnomalyScenario.DUPLICATE_AND_OUT_OF_ORDER,
            target_consumer_id="SIM_CONS_001",
            start_step=5,
        )

        res = injector.transform_reading(self.base_reading, current_step=5)
        self.assertEqual(len(res), 2)
        self.assertEqual(res[0].data_quality_flags, "DUPLICATE_READING")


class TestCausalStreamProcessor(unittest.TestCase):
    """Test suite for causal sliding-window stream processor."""

    def setUp(self) -> None:
        self.processor = CausalStreamProcessor(
            window_size=30,
            min_history_days=5,
        )

    def test_sliding_window_buffer_bound(self) -> None:
        """Verify buffer never exceeds the configured window size."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=3)
        dates = pd.date_range("2026-01-01", periods=25, freq="D").strftime("%Y-%m-%d")

        for d in dates:
            r = StreamReading(
                consumer_id="SIM_CONS_001",
                timestamp=d,
                consumption_value=15.0,
            )
            assessment = processor.ingest_reading(r)

        self.assertEqual(len(processor.buffers["SIM_CONS_001"]), 10)
        self.assertEqual(assessment.window_size, 10)
        self.assertEqual(assessment.timestamp, "2026-01-25")

    def test_zero_vs_missing_distinction(self) -> None:
        """Verify processor maintains strict separation between 0.0 and None."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=3)

        # Day 1: 10.0 (valid)
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-01", consumption_value=10.0))
        # Day 2: 0.0 (zero consumption)
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-02", consumption_value=0.0))
        # Day 3: None (missing telemetry)
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-03", consumption_value=None))
        # Day 4: 15.0 (valid)
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-04", consumption_value=15.0))
        # Day 5: 12.0 (valid)
        asm = processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-05", consumption_value=12.0))

        # Out of 5 days: 4 non-null readings (10.0, 0.0, 15.0, 12.0), 1 missing (None)
        self.assertEqual(asm.valid_days_in_window, 4)
        self.assertEqual(asm.window_size, 5)

    def test_deduplication_keeps_latest(self) -> None:
        """Verify duplicate reading on the same day updates existing record rather than expanding buffer."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=2)

        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-01", consumption_value=10.0))
        # Same timestamp duplicate with updated value
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-01", consumption_value=18.0))

        self.assertEqual(len(processor.buffers["C1"]), 1)
        self.assertEqual(processor.buffers["C1"][0]["consumption_value"], 18.0)

    def test_out_of_order_arrival_sorted(self) -> None:
        """Verify out-of-order readings are maintained in strict chronological order."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=2)

        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-03", consumption_value=15.0))
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-01", consumption_value=10.0))
        processor.ingest_reading(StreamReading(consumer_id="C1", timestamp="2026-01-02", consumption_value=12.0))

        buf = processor.buffers["C1"]
        self.assertEqual(len(buf), 3)
        self.assertEqual(buf[0]["timestamp"], "2026-01-01")
        self.assertEqual(buf[1]["timestamp"], "2026-01-02")
        self.assertEqual(buf[2]["timestamp"], "2026-01-03")

    def test_consumer_isolation(self) -> None:
        """Verify readings for Consumer A never leak into Consumer B's buffer."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=2)

        processor.ingest_reading(StreamReading(consumer_id="CONS_A", timestamp="2026-01-01", consumption_value=10.0))
        processor.ingest_reading(StreamReading(consumer_id="CONS_B", timestamp="2026-01-01", consumption_value=25.0))

        self.assertEqual(len(processor.buffers["CONS_A"]), 1)
        self.assertEqual(len(processor.buffers["CONS_B"]), 1)
        self.assertEqual(processor.buffers["CONS_A"][0]["consumption_value"], 10.0)
        self.assertEqual(processor.buffers["CONS_B"][0]["consumption_value"], 25.0)

    def test_latency_summary_recording(self) -> None:
        """Verify high-resolution execution latency is tracked and reported."""
        processor = CausalStreamProcessor(window_size=10, min_history_days=2)
        for i in range(1, 6):
            processor.ingest_reading(
                StreamReading(consumer_id="C1", timestamp=f"2026-01-{i:02d}", consumption_value=10.0)
            )

        summary = processor.get_latency_summary()
        self.assertEqual(summary["count"], 5)
        self.assertGreater(summary["mean_ms"], 0.0)
        self.assertGreater(summary["p95_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()

