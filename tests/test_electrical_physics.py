"""Analytic cases for the offline electrical foundation. These are test fixtures only."""
from dataclasses import replace
import math
import unittest

from src.electrical.limits import Band, CEEW_SCREEN, GRID_FREQUENCY_REFERENCE, equipment_loading
from src.electrical.physics import (
    Circuit, active_energy_kwh, active_power_kw, apparent_power_kva, average_active_kw,
    line_current_a, power_consistency, power_factor, reactive_power_kvar, resistive_loss_kw,
)


class PowerTests(unittest.TestCase):
    def test_single_phase_units_and_true_pf(self):
        s = apparent_power_kva(230, 10, circuit=Circuit.SINGLE_PHASE)
        self.assertAlmostEqual(s, 2.3)
        self.assertAlmostEqual(active_power_kw(s, 0.8), 1.84)
        self.assertAlmostEqual(power_factor(1.84, s), 0.8)
        self.assertAlmostEqual(line_current_a(s, 230, circuit=Circuit.SINGLE_PHASE), 10)

    def test_balanced_line_and_phase_voltage_agree(self):
        s = apparent_power_kva(400, 50, circuit=Circuit.THREE_PHASE_LL)
        self.assertAlmostEqual(s, 20 * math.sqrt(3))
        self.assertAlmostEqual(s, apparent_power_kva(400 / math.sqrt(3), 50, circuit=Circuit.THREE_PHASE_LN))
        self.assertAlmostEqual(line_current_a(s, 400, circuit=Circuit.THREE_PHASE_LL), 50)
        self.assertAlmostEqual(line_current_a(s, 400 / math.sqrt(3), circuit=Circuit.THREE_PHASE_LN), 50)
        for bad in (None, "three", 2, 3):
            with self.assertRaises(ValueError):
                apparent_power_kva(400, 10, circuit=bad)

    def test_flow_and_reactive_direction_are_independent(self):
        self.assertEqual(power_factor(-3, 5), -0.6)
        self.assertEqual(active_power_kw(5, -0.6), -3)
        for p in (3, -3):
            for sign, direction in ((1, "absorbing"), (-1, "supplying")):
                self.assertAlmostEqual(reactive_power_kvar(p, 5, sinusoidal=True, direction=direction), sign * 4)
        self.assertEqual(reactive_power_kvar(0, 5, sinusoidal=True, direction="supplying"), -5)
        self.assertEqual(reactive_power_kvar(5, 5, sinusoidal=True), 0)

    def test_reactive_requires_waveform_and_direction(self):
        self.assertIsNone(reactive_power_kvar(3, 5, sinusoidal=True))
        self.assertIsNone(reactive_power_kvar(3, 5, sinusoidal=False, direction="absorbing"))
        self.assertIsNone(reactive_power_kvar(None, 5, sinusoidal=True, direction="supplying"))
        with self.assertRaises(ValueError):
            reactive_power_kvar(3, 5, sinusoidal=True, direction="guess")

    def test_zero_is_not_missing_and_undefined_ratios_stay_absent(self):
        self.assertEqual(apparent_power_kva(230, 0, circuit=Circuit.SINGLE_PHASE), 0)
        self.assertIsNone(apparent_power_kva(230, None, circuit=Circuit.SINGLE_PHASE))
        self.assertEqual(power_factor(0, 5), 0)
        self.assertIsNone(power_factor(0, 0))
        self.assertIsNone(power_factor(None, 0))
        self.assertIsNone(line_current_a(0, 0, circuit=Circuit.SINGLE_PHASE))
        self.assertIsNone(active_power_kw(2, None))
        self.assertIsNone(active_power_kw(None, .9))
        with self.assertRaises(ValueError):
            line_current_a(1, 0, circuit=Circuit.SINGLE_PHASE)

    def test_incompatible_or_invalid_inputs_rejected(self):
        for value in (math.nan, math.inf, -math.inf, -1, True, "230"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                apparent_power_kva(value, 1, circuit=Circuit.SINGLE_PHASE)
        for value in (-1.01, 1.01, math.nan):
            with self.assertRaises(ValueError):
                active_power_kw(1, value)
        for pair in [(1, 0), (-1.1, 1), (1, -1), (3, 2)]:
            with self.assertRaises(ValueError):
                power_factor(*pair)

    def test_consistency_flags_only_apply_to_testable_identities(self):
        self.assertEqual(power_consistency(active_kw=3, apparent_kva=5, reactive_kvar=4,
                                           measured_pf=.6, sinusoidal=True), ())
        self.assertEqual(power_consistency(active_kw=None, apparent_kva=5), ())
        self.assertEqual(power_consistency(active_kw=3, apparent_kva=5, reactive_kvar=1), ())
        errors = power_consistency(active_kw=6, apparent_kva=5, reactive_kvar=7,
                                   measured_pf=1.1, sinusoidal=True)
        self.assertEqual(set(errors), {"power_factor_out_of_range", "active_exceeds_apparent",
                                      "inconsistent_power_factor", "reactive_exceeds_apparent",
                                      "inconsistent_power_triangle"})
        self.assertIn("power_factor_at_zero_kva", power_consistency(active_kw=0, apparent_kva=0, measured_pf=0))

    def test_interval_energy_conversion_and_reverse_flow(self):
        self.assertAlmostEqual(average_active_kw(.021, 180), .42)
        self.assertAlmostEqual(active_energy_kwh(.42, 180), .021)
        self.assertEqual(average_active_kw(-24, 86400), -1)
        self.assertEqual(active_energy_kwh(-1, 86400), -24)
        for convert in (average_active_kw, active_energy_kwh):
            self.assertIsNone(convert(None, 180))
            self.assertIsNone(convert(0, None))
            self.assertEqual(convert(0, 180), 0)
            for seconds in (0, -180, False, math.inf):
                with self.assertRaises(ValueError):
                    convert(1, seconds)

    def test_conductor_loop_and_balanced_three_phase(self):
        self.assertAlmostEqual(resistive_loss_kw(10, .1, equal_conductors=2), .02)
        self.assertAlmostEqual(resistive_loss_kw(10, .2, equal_conductors=1), .02)
        self.assertAlmostEqual(resistive_loss_kw(10, .1, equal_conductors=3), .03)
        self.assertAlmostEqual(resistive_loss_kw(20, .1, equal_conductors=3), .12)
        self.assertIsNone(resistive_loss_kw(10, None, equal_conductors=1))
        self.assertIsNone(resistive_loss_kw(None, 0, equal_conductors=1))
        self.assertEqual(resistive_loss_kw(0, .1, equal_conductors=1), 0)
        for i, r, count in [(1, -1, 1), (-1, .1, 2), (1, .1, 0), (1, .1, True), (1, .1, 1.2)]:
            with self.assertRaises(ValueError):
                resistive_loss_kw(i, r, equal_conductors=count)


class EngineeringScreenTests(unittest.TestCase):
    def test_voltage_and_frequency_deviations(self):
        v = CEEW_SCREEN.voltage_v
        self.assertEqual(v.deviation(207).delta, -23)
        self.assertEqual(v.deviation(207).percent, -10)
        self.assertEqual(v.deviation(253).percent, 10)
        self.assertAlmostEqual(CEEW_SCREEN.frequency_hz.deviation(49.5).delta, -.5)
        self.assertAlmostEqual(CEEW_SCREEN.frequency_hz.deviation(49.5).percent, -1)
        self.assertEqual(v.deviation(0).status, "zero")
        self.assertEqual(v.deviation(0).percent, -100)
        self.assertIsNone(v.deviation(None).percent)
        for band in [v, CEEW_SCREEN.frequency_hz, GRID_FREQUENCY_REFERENCE]:
            self.assertEqual(band.deviation(band.low).status, "within")
            self.assertEqual(band.deviation(band.high).status, "within")
            self.assertEqual(band.deviation(band.low - .01).status, "low")
            self.assertEqual(band.deviation(band.high + .01).status, "high")

    def test_loading_requires_like_nameplates_and_does_not_cap(self):
        result = equipment_loading(limits=CEEW_SCREEN, current_rms_a=15, rated_current_a=10,
                                   apparent_kva=250, rated_kva=250)
        self.assertEqual((result.current_pct, result.apparent_pct), (150, 100))
        self.assertEqual(result.flags, ("current_above_loading_screen",))
        result = equipment_loading(limits=CEEW_SCREEN, current_rms_a=0, rated_current_a=10, apparent_kva=250)
        self.assertEqual(result.current_pct, 0)
        self.assertIsNone(result.apparent_pct)
        with self.assertRaises(ValueError):
            equipment_loading(limits=CEEW_SCREEN, rated_kva=0)

    def test_threshold_overrides_and_bad_configurations(self):
        limits = replace(CEEW_SCREEN, loading_pct=80, loading_source="test policy")
        self.assertIn("apparent_above_loading_screen",
                      equipment_loading(limits=limits, apparent_kva=90, rated_kva=100).flags)
        for args in ((50, 51, 52, "test"), (50, 45, 50, ""), (50, 55, 45, "test"), (0, 1, 2, "test")):
            with self.assertRaises(ValueError):
                Band(*args)
        with self.assertRaises(ValueError):
            replace(CEEW_SCREEN, loading_pct=math.inf)
