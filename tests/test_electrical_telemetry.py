"""Source boundaries and measurement quality without access to private files."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import math
import unittest

from src.electrical.energy import Source, integrate_active_power
from src.electrical.limits import CEEW_SCREEN, GRID_FREQUENCY_REFERENCE
from src.electrical.telemetry import ceew_interval, simulated_day
from src.simulator.anomaly_injector import AnomalyScenario, StreamAnomalyInjector
from src.simulator.stream_generator import VirtualStreamGenerator


START = datetime(2019, 7, 1)


def sample(**overrides):
    args = dict(source=Source.CEEW_BAREILLY, meter="BR01", timestamp=START,
                energy_kwh=.01, mean_voltage_v=230, mean_current_a=1, frequency_hz=50,
                energy_semantics_verified=True)
    return ceew_interval(**{**args, **overrides})


class TelemetryTests(unittest.TestCase):
    def test_real_source_contract_restricts_derivations(self):
        result = sample(energy_kwh="0.01")
        self.assertFalse(result.power.source.simulated)
        self.assertAlmostEqual(result.power.active_kw, .2)
        self.assertEqual(result.mean_current_a, 1)
        self.assertFalse(result.flags)
        self.assertEqual(result.power.end - result.power.start, timedelta(seconds=180))
        self.assertIsNone(sample(energy_semantics_verified=False).power.active_kw)

    def test_zero_consumption_and_zero_supply_are_distinct(self):
        energized = sample(energy_kwh=0, mean_current_a=0)
        self.assertEqual(energized.power.active_kw, 0)
        self.assertIn("zero_energy_with_voltage", energized.flags)
        self.assertNotIn("candidate_interruption", energized.flags)
        all_zero = sample(energy_kwh=0, mean_voltage_v=0, mean_current_a=0, frequency_hz=0)
        self.assertIn("candidate_interruption", all_zero.flags)
        self.assertNotIn("low_frequency", all_zero.flags)
        self.assertEqual(all_zero.voltage.delta, -230)
        missing = sample(energy_kwh=None, mean_voltage_v=None, mean_current_a=None, frequency_hz=None)
        self.assertIsNone(missing.power.active_kw)
        self.assertIsNone(missing.voltage.delta)
        self.assertNotIn("candidate_interruption", missing.flags)
        self.assertEqual(len(missing.flags), 4)

    def test_invalid_channels_do_not_invalidate_unrelated_observations(self):
        bad = sample(energy_kwh=-.1, mean_current_a="?", mean_voltage_v=math.inf, frequency_hz="NA")
        self.assertIsNone(bad.power.active_kw)
        self.assertEqual(set(bad.flags), {"negative_energy", "invalid_current", "invalid_voltage",
                                         "missing_frequency"})
        for value in (None, "", math.nan, False, -3):
            row = sample(mean_current_a=value)
            self.assertIsNone(row.mean_current_a)
            self.assertAlmostEqual(row.power.active_kw, .2)
        self.assertEqual(sample(energy_kwh=0, frequency_hz=math.nan).power.active_kw, 0)

    def test_consistency_checks_do_not_rewrite_data(self):
        result = sample(mean_voltage_v=0, mean_current_a=0)
        self.assertIn("energy_with_zero_reported_current", result.flags)
        self.assertIn("inconsistent_supply_channels", result.flags)
        self.assertIn("inconsistent_supply_channels", sample(frequency_hz=0).flags)
        self.assertEqual(result.energy_kwh, .01)

    def test_grid_comparison_is_opt_in(self):
        self.assertEqual(sample(frequency_hz=49.8).frequency.status, "within")
        custom = replace(CEEW_SCREEN, frequency_hz=GRID_FREQUENCY_REFERENCE)
        self.assertEqual(sample(frequency_hz=49.8, limits=custom).frequency.status, "low")

    def test_cross_source_off_grid_and_ambiguous_inputs(self):
        for overrides in (dict(meter="MH01"), dict(meter="BR"), dict(source=Source.VIRTUAL_IOT),
                          dict(timestamp=START + timedelta(seconds=1)),
                          dict(timestamp=START.replace(tzinfo=timezone.utc)),
                          dict(energy_semantics_verified="yes")):
            with self.assertRaises(ValueError):
                sample(**overrides)

    def test_a_gap_does_not_extend_the_prior_measurement(self):
        a = sample().power
        b = sample(timestamp=START + timedelta(minutes=6)).power
        result = integrate_active_power([a, b], source=a.source, point=a.point, start=START, end=b.end)
        self.assertAlmostEqual(result.observed_kwh, .02)
        self.assertAlmostEqual(result.coverage, 2 / 3)
        self.assertIsNone(result.complete_kwh)

    def test_simulator_day_is_never_a_reporting_tick(self):
        reading = VirtualStreamGenerator(num_consumers=1).generate_step()[0]
        result = simulated_day(reading)
        self.assertTrue(result.power.source.simulated)
        self.assertAlmostEqual(result.power.active_kw, reading.consumption_value / 24)
        self.assertIsNone(result.mean_voltage_v)
        self.assertIsNone(result.mean_current_a)
        self.assertIsNone(result.frequency_hz)
        with self.assertRaises(ValueError):
            simulated_day(replace(reading, is_simulated=False))

    def test_simulated_zero_blackout_and_ambiguous_negative(self):
        reading = VirtualStreamGenerator(num_consumers=1).generate_step()[0]
        def injected(scenario):
            injector = StreamAnomalyInjector(scenario=scenario, start_step=0)
            return simulated_day(injector.transform_reading(reading, current_step=0)[0])
        self.assertEqual(injected(AnomalyScenario.PROLONGED_ZERO).power.active_kw, 0)
        self.assertIsNone(injected(AnomalyScenario.COMMUNICATION_BLACKOUT).power.active_kw)
        for scenario in [AnomalyScenario.REVERSE_FLOW, AnomalyScenario.METER_MALFUNCTION]:
            sample_day = injected(scenario)
            self.assertIn("negative_energy", sample_day.flags)
            self.assertIsNone(sample_day.power.active_kw)
