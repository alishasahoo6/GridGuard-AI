"""Independent transformer examples and guard rails for the radial feeder model."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from math import sqrt
import unittest

from src.electrical.energy import EnergyWindow, PowerInterval, Source
from src.energy_accounting.feeder import (
    BoundedEnergy, Feeder, Secondary, analyse_interval, reconcile_feeder,
)
from src.energy_accounting.feeder_events import EventPolicy, detect_events
from src.energy_accounting.transformer import (
    Transformer, assess_transformer, copper_loss_kw, core_loss_kw, efficiency_pct,
    feeder_loss_kw, phase_imbalance_pct,
)


SOURCE = Source.TRANSFORMER_DEMO
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
TX = Transformer(SOURCE, "test-transformer", 1, 23, 230, .5, .1, "unit test")
THREE = replace(TX, phases=3, rated_secondary_v=400, rated_kva=40 * sqrt(3), rated_copper_kw=1.5)
MAP = Feeder("test-feeder", TX, "head", ("a", "b"), (.02, .02), "test path")


def meter(point, kwh, bound=.1, start=START, duration=900):
    window = EnergyWindow(SOURCE, point, start, start + timedelta(seconds=duration),
                          kwh, duration if kwh is not None else 0)
    return BoundedEnergy(window, bound)


def slot(minutes, duration=15, amps=110, missing=False):
    start = START + timedelta(minutes=minutes)
    energy = meter("head", 25 * duration / 60, .1, start, duration * 60)
    active = PowerInterval(SOURCE, TX.point, start, energy.window.end, 20)
    downstream = [meter("a", 20 * duration / 60, .1, start, duration * 60)]
    if not missing:
        downstream.append(meter("b", 0, .1, start, duration * 60))
    return analyse_interval(MAP, inlet=energy, consumers=downstream,
                            secondary=Secondary(active, (230,), (amps,), amps, True),
                            loss_error_kwh=.01)


class TransformerTests(unittest.TestCase):
    def test_single_phase_rating_loss_and_efficiency(self):
        unit = assess_transformer(TX, voltages_v=(230,), currents_a=(50,), output_kw=10, energized=True)
        self.assertEqual((unit.apparent_kva, unit.rated_line_a, unit.loading_pct), (11.5, 100, 50))
        self.assertEqual(unit.copper_kw, .125)
        self.assertAlmostEqual(unit.efficiency_pct, 1000 / 10.225)
        self.assertIsNone(unit.current_imbalance_pct)
        self.assertFalse(unit.overloaded)

    def test_balanced_line_voltage_matches_three_phase_to_neutral_pairs(self):
        balanced = assess_transformer(THREE, voltages_v=(400,), currents_a=(100,),
                                      output_kw=65, energized=True, balanced=True)
        phases = assess_transformer(THREE, voltages_v=(400 / sqrt(3),) * 3, currents_a=(100,) * 3,
                                    output_kw=65, energized=True)
        self.assertAlmostEqual(balanced.apparent_kva, 40 * sqrt(3))
        self.assertAlmostEqual(phases.apparent_kva, balanced.apparent_kva)
        self.assertAlmostEqual(phases.copper_kw, 1.5)
        self.assertAlmostEqual(balanced.loading_pct, 100)
        self.assertFalse(balanced.overloaded or phases.overloaded)
        self.assertIsNone(balanced.current_imbalance_pct)
        self.assertEqual(phases.current_imbalance_pct, 0)

    def test_overloaded_winding_below_total_kva(self):
        result = assess_transformer(THREE, voltages_v=(225, 230, 235), currents_a=(120, 60, 30),
                                    output_kw=40, energized=True)
        self.assertAlmostEqual(result.apparent_kva, 47.85)
        self.assertTrue(result.current_overload and result.overloaded)
        self.assertFalse(result.kva_overload)
        self.assertAlmostEqual(result.copper_kw, .5 * (1.2 ** 2 + .6 ** 2 + .3 ** 2))
        self.assertAlmostEqual(result.current_imbalance_pct, 100 * 50 / 70)
        self.assertAlmostEqual(result.voltage_imbalance_pct, 100 * 5 / 230)

    def test_observed_zero_phase_versus_unknown(self):
        self.assertIsNone(phase_imbalance_pct([None, 5, 5]))
        self.assertIsNone(phase_imbalance_pct([0, 0, 0]))
        self.assertEqual(phase_imbalance_pct([0, 5, 5]), 100)
        self.assertIsNone(copper_loss_kw([0, None, 0], 100, 1.5))
        self.assertEqual(copper_loss_kw([0, 0, 0], 100, 1.5), 0)

    def test_absent_ratings_do_not_invent_loading(self):
        unit = replace(TX, rated_kva=None, rated_secondary_v=None)
        result = assess_transformer(unit, voltages_v=(230,), currents_a=(50,), output_kw=9, energized=True)
        self.assertEqual(result.apparent_kva, 11.5)
        for value in (result.overloaded, result.copper_kw, result.efficiency_pct, result.loading_pct):
            self.assertIsNone(value)

    def test_per_conductor_and_loop_resistance(self):
        self.assertAlmostEqual(feeder_loss_kw([50, 50], [.04, .04]), .2)
        self.assertAlmostEqual(feeder_loss_kw([50], [.08]), .2)
        self.assertAlmostEqual(feeder_loss_kw([10, 10, 20, 10], [.1, .1, .1, .2]), .08)
        self.assertIsNone(feeder_loss_kw([10, None], [.1, .1]))

    def test_core_and_idle_state(self):
        self.assertEqual(core_loss_kw(.1, True), .1)
        self.assertEqual(core_loss_kw(None, False), 0)
        self.assertIsNone(core_loss_kw(.1, None))
        self.assertIsNone(core_loss_kw(None, True))
        self.assertIsNone(efficiency_pct(0, 0))
        self.assertEqual(efficiency_pct(0, .1), 0)
        self.assertEqual(efficiency_pct(12, 0), 100)
        self.assertIsNone(efficiency_pct(12, None))

    def test_reject_impossible_inputs(self):
        for bad in (dict(phases=2), dict(rated_kva=0), dict(no_load_kw=-1),
                    dict(rated_copper_kw=float("nan")), dict(source=Source.CEEW_MATHURA)):
            with self.assertRaises(ValueError):
                replace(TX, **bad)
        for kwargs in (dict(output_kw=30, energized=True), dict(output_kw=1, energized=False)):
            with self.assertRaises(ValueError):
                assess_transformer(TX, voltages_v=(230,), currents_a=(100,), **kwargs)
        with self.assertRaises(ValueError):
            feeder_loss_kw([1, 1], [.1])
        with self.assertRaises(ValueError):
            assess_transformer(THREE, voltages_v=(400,), currents_a=(100,), output_kw=45, energized=True)


class SynchronizedBalanceTests(unittest.TestCase):
    def setUp(self):
        self.head = meter("head", 10, .2)
        self.meters = [meter("a", 5), meter("b", 3)]
        self.loss = meter(MAP.loss_point, 1, .1)

    def test_worst_case_error_interval(self):
        result = reconcile_feeder(MAP, self.head, self.meters, self.loss)
        self.assertEqual(result.balance.discrepancy_kwh, 2)
        self.assertEqual(result.balance.residual_kwh, 1)
        self.assertAlmostEqual(result.measurement_bound_kwh, .4)
        self.assertAlmostEqual(result.residual_low_kwh, .5)
        self.assertAlmostEqual(result.residual_high_kwh, 1.5)
        self.assertEqual(result.status, "positive_residual")

    def test_signed_bounds_and_equality(self):
        for value, status in ((4.5, "within_bounds"), (5, "negative_residual"), (3.5, "within_bounds")):
            result = reconcile_feeder(MAP, self.head, [meter("a", 5), meter("b", value)], self.loss)
            self.assertAlmostEqual(result.balance.residual_kwh, 4 - value)
            self.assertEqual(result.status, status)

    def test_missing_loss_or_uncertainty_does_not_imply_zero(self):
        no_model = reconcile_feeder(MAP, self.head, self.meters, None)
        self.assertEqual(no_model.status, "technical_loss_unavailable")
        self.assertIsNone(no_model.balance.residual_kwh)
        self.assertEqual(no_model.balance.discrepancy_kwh, 2)
        for head, loss in ((replace(self.head, error_kwh=None), self.loss),
                           (self.head, replace(self.loss, error_kwh=None))):
            result = reconcile_feeder(MAP, head, self.meters, loss)
            self.assertEqual(result.status, "uncertainty_unavailable")
            self.assertEqual(result.balance.residual_kwh, 1)
            self.assertIsNone(result.residual_bound_kwh)

    def test_missing_partial_and_observed_zero(self):
        partial = replace(self.meters[1], window=replace(self.meters[1].window, covered_s=899))
        for rows in (self.meters[:1], [self.meters[0], meter("b", None)], [self.meters[0], partial]):
            result = reconcile_feeder(MAP, self.head, rows, self.loss)
            self.assertEqual(result.status, "incomplete_telemetry")
            self.assertIsNone(result.balance.downstream_kwh)
            self.assertIsNone(result.balance.residual_kwh)
        result = reconcile_feeder(MAP, meter("head", 0), [meter("a", 0), meter("b", 0)],
                                  meter(MAP.loss_point, 0))
        self.assertEqual(result.balance.residual_kwh, 0)
        self.assertIsNone(result.balance.residual_pct)
        self.assertEqual(result.status, "within_bounds")

    def test_mismatched_timestamps_and_equivalent_timezones(self):
        for extra in (meter("b", 3, start=START + timedelta(seconds=1)), meter("b", 3, duration=899)):
            result = reconcile_feeder(MAP, self.head, [self.meters[0], extra], self.loss)
            self.assertEqual(result.status, "timestamp_mismatch")
            self.assertIsNone(result.balance)
        local = START.astimezone(timezone(timedelta(hours=5, minutes=30)))
        aligned = reconcile_feeder(MAP, meter("head", 10, start=local), self.meters, self.loss)
        self.assertEqual(aligned.balance.residual_kwh, 1)

    def test_topology_source_and_uncertainty_guards(self):
        mixed = replace(self.head, window=replace(self.head.window, source=Source.METERED_NETWORK))
        for head, rows in ((mixed, self.meters), (self.head, self.meters * 2),
                           (self.head, [meter("other", 10)])):
            with self.assertRaises(ValueError):
                reconcile_feeder(MAP, head, rows, self.loss)
        for points in ((), ("a", "a"), ("head", "a")):
            with self.assertRaises(ValueError):
                replace(MAP, consumers=points)
        with self.assertRaises(ValueError):
            replace(self.loss, error_kwh=-.1)
        with self.assertRaises(ValueError):
            meter("a", -1)

    def test_misaligned_secondary_has_no_transformer_or_residual(self):
        output = PowerInterval(SOURCE, TX.point, START, START + timedelta(seconds=899), 20)
        row = analyse_interval(MAP, inlet=self.head, consumers=self.meters,
                               secondary=Secondary(output, (230,), (100,), 100, True), loss_error_kwh=.01)
        self.assertIsNone(row.transformer)
        self.assertIsNone(row.accounting.balance)
        self.assertEqual(row.accounting.status, "timestamp_mismatch")


class FeederEventTests(unittest.TestCase):
    def test_sustained_uses_elapsed_time_and_splits_at_gap(self):
        self.assertFalse(detect_events([slot(0), slot(30)]))
        events = detect_events([slot(0, 10), slot(10, 20)])
        self.assertEqual({e["kind"] for e in events}, {"sustained_overload", "positive_residual"})
        self.assertEqual({e["minutes"] for e in events}, {30})
        self.assertFalse(detect_events([slot(0), slot(15)], EventPolicy(overload_minutes=31, loss_minutes=31)))

    def test_incomplete_consumer_breaks_residual_but_not_independent_loading(self):
        events = detect_events([slot(0), slot(15, missing=True), slot(30)])
        self.assertEqual({e["kind"]: e["minutes"] for e in events},
                         {"sustained_overload": 45, "incomplete_telemetry": 15})

    def test_rejects_overlap_mixed_configuration_and_bad_thresholds(self):
        with self.assertRaises(ValueError):
            detect_events([slot(0), slot(10)])
        with self.assertRaises(ValueError):
            detect_events([slot(0), replace(slot(15), network=replace(MAP, feeder_id="other"))])
        with self.assertRaises(ValueError):
            EventPolicy(loss_minutes=0)
