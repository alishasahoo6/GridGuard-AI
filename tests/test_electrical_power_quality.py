"""Power-quality calculations using numeric fixtures only."""
from dataclasses import replace
from datetime import datetime, timedelta
from math import sqrt
import unittest

import numpy as np

from src.electrical.diagnostics import MeterTrace, Policy
from src.electrical.energy import Source
from src.electrical.limits import CEEW_SCREEN, GRID_FREQUENCY_REFERENCE
from src.electrical.power_quality import (
    PowerErrors, QualityPolicy, assess_power, band_check, correction_requirement, phase_quality,
    true_pf_range,
)
from src.electrical.quality_field import deviation_events, meter_inventory, summarize
from src.electrical.telemetry import ceew_interval
from src.electrical.waveform import harmonic_spectrum, waveform_quality


def reading(n, voltage=230, frequency=50, current=1, energy=.01):
    return ceew_interval(source=Source.CEEW_BAREILLY, meter="BR03",
                         timestamp=datetime(2019, 8, 1) + timedelta(minutes=3 * n),
                         energy_kwh=energy, mean_voltage_v=voltage, mean_current_a=current,
                         frequency_hz=frequency, energy_semantics_verified=True)


class DeviationTests(unittest.TestCase):
    def test_signed_magnitude_duration_and_excess(self):
        trace = MeterTrace.from_samples([reading(0, 200), reading(1, 204), reading(3, 206),
                                         reading(4, 253), reading(5, 258)])
        first, second, high = list(deviation_events(trace))
        self.assertEqual((first["minutes"], second["minutes"]), (6, 3))
        self.assertEqual(first["delta"], -30)
        self.assertAlmostEqual(first["delta_pct"], -3000 / 230)
        self.assertEqual(first["excess_unit_minutes"], 30)
        self.assertEqual(high["peak_excess"], 5)
        self.assertEqual(high["delta"], 28)
        stats = summarize([dict(first, meter="B001"), dict(second, meter="B001")], eligible=5)
        self.assertEqual(stats["meters"], 1)
        self.assertEqual(stats["share_of_positive_slots_pct"], 60)

    def test_zeros_and_gaps_have_no_deviation(self):
        trace = MeterTrace.from_samples([reading(0, 0, 0, 0, 0), reading(2, None, None), reading(3)])
        self.assertFalse(list(deviation_events(trace)))
        totals = meter_inventory(trace)["counts"]
        self.assertEqual(totals["gaps"], 1)
        self.assertEqual(totals["candidate_interruption"], 1)
        self.assertEqual(totals["unusable_channel_rows"], 1)
        self.assertEqual(totals["voltage_zero"], 1)
        self.assertEqual(totals["voltage_usable"], 2)

    def test_frequency_limit_priority_and_quality(self):
        trace = MeterTrace.from_samples(reading(n, frequency=49.8, current=0) for n in range(5))
        self.assertFalse(list(deviation_events(trace)))
        limits = replace(CEEW_SCREEN, frequency_hz=GRID_FREQUENCY_REFERENCE)
        event, = deviation_events(trace, Policy(limits=limits))
        self.assertEqual(event["severity"], "elevated")
        self.assertEqual(event["kind"], "low_frequency")
        self.assertEqual(event["unit"], "Hz")
        self.assertTrue(event["quality_flagged"])
        self.assertAlmostEqual(event["excess_unit_minutes"], 1.5)

    def test_uncertain_band_crossing_is_not_a_definite_excursion(self):
        band = CEEW_SCREEN.voltage_v
        self.assertEqual(band_check(254, band, absolute_error=1)["bounded"], "overlaps_limit")
        self.assertEqual(band_check(254, band, absolute_error=.1)["bounded"], "high")
        self.assertEqual(band_check(253, band, absolute_error=0)["bounded"], "within")
        self.assertEqual(band_check(0, band)["bounded"], "zero")
        self.assertEqual(band_check(None, band)["bounded"], "missing")
        self.assertEqual(band_check(100, band)["bounded"], "uncertainty_unavailable")


class ScalarTests(unittest.TestCase):
    def test_triangle_direction_loading_and_correction(self):
        result = assess_power(active_kw=3, reactive_kvar=4, apparent_kva=5, rated_kva=8,
                              measured_pf=.6, sinusoidal=True, errors=PowerErrors(0, 0, 0, 0),
                              policy=QualityPolicy(target_displacement_pf=.8))
        self.assertEqual(result["nominal_flags"], [])
        self.assertEqual(result["outside_bounds"], [])
        self.assertEqual(result["displacement_pf"], .6)
        self.assertEqual(result["reactive_share_pct"], 80)
        self.assertEqual(result["reactive_pct_of_rating"], 50)
        self.assertAlmostEqual(result["correction_kvar"], 1.75)

    def test_impossible_reading_cannot_drive_correction(self):
        result = assess_power(active_kw=10, reactive_kvar=1, apparent_kva=9,
                              measured_pf=1.2, sinusoidal=True, errors=PowerErrors(.1, .1, .1, .01))
        self.assertIn("active_within_apparent", result["outside_bounds"])
        self.assertIn("power_triangle", result["outside_bounds"])
        self.assertIn("pf_range", result["outside_bounds"])
        self.assertIsNone(result["correction_kvar"])
        self.assertIsNone(result["true_pf"])
        self.assertIsNone(result["reactive_share_pct"])

    def test_nominal_mismatch_inside_error_box(self):
        result = assess_power(active_kw=3.01, apparent_kva=5, reactive_kvar=4, measured_pf=.6,
                              sinusoidal=True, errors=PowerErrors(.01, 0, 0, 0))
        self.assertIn("inconsistent_power_triangle", result["nominal_flags"])
        self.assertEqual(result["bounded_checks"]["power_triangle"], "compatible")
        self.assertEqual(result["outside_bounds"], [])
        self.assertIsNone(result["correction_kvar"])

    def test_absolute_magnitudes_work_for_export_and_leading_q(self):
        result = assess_power(active_kw=-3, apparent_kva=5, reactive_kvar=-4, measured_pf=-.6,
                              sinusoidal=True, errors=PowerErrors(.1, .1, .1, .01))
        self.assertEqual(result["true_pf"], -.6)
        self.assertEqual(result["outside_bounds"], [])
        self.assertIsNone(result["correction_kvar"])
        self.assertAlmostEqual(result["true_pf_range"]["low"], -3.1 / 4.9)
        self.assertAlmostEqual(result["true_pf_range"]["high"], -2.9 / 5.1)

    def test_unknown_errors_and_zero_apparent_power(self):
        result = assess_power(active_kw=0, apparent_kva=0, measured_pf=0, sinusoidal=True)
        self.assertIsNone(result["true_pf"])
        self.assertIn("power_factor_at_zero_kva", result["nominal_flags"])
        self.assertEqual(result["bounded_checks"]["active_within_apparent"], "uncertainty_unavailable")
        self.assertIsNone(true_pf_range(1, 1, PowerErrors(active_kw=.2, apparent_kva=1)))

    def test_distorted_total_has_no_displacement_or_triangle_inference(self):
        result = assess_power(active_kw=3, apparent_kva=5, reactive_kvar=1, sinusoidal=False)
        self.assertEqual(result["true_pf"], .6)
        self.assertIsNone(result["displacement_pf"])
        self.assertIsNone(result["correction_kvar"])
        self.assertNotIn("power_triangle", result["bounded_checks"])
        self.assertIsNone(result["reactive_pct_of_rating"])

    def test_correction_respects_direction_and_target(self):
        for p, q in ((1, None), (1, -1), (None, 1), (0, 1), (-1, 1)):
            self.assertIsNone(correction_requirement(p, q, target_pf=.95, sinusoidal=True))
        self.assertEqual(correction_requirement(4, 3, target_pf=.8, sinusoidal=True), 0)
        self.assertEqual(correction_requirement(4, 3, target_pf=1, sinusoidal=True), 3)
        self.assertIsNone(correction_requirement(4, 3, target_pf=.9, sinusoidal=False))

    def test_three_magnitudes_and_missing_phase(self):
        result = phase_quality(voltages_v=[207, 230, 253], currents_a=[0, .5, .5])
        self.assertAlmostEqual(result["voltage_imbalance_pct"], 10)
        self.assertTrue(result["high_current_imbalance"])
        partial = phase_quality(currents_a=[.3, None, .5])
        self.assertIsNone(partial["high_current_imbalance"])
        self.assertIsNone(partial["voltage_imbalance_pct"])

    def test_invalid_inputs(self):
        for values in (dict(low_pf=1.1), dict(current_thd_pct=0), dict(target_displacement_pf=-1)):
            with self.assertRaises(ValueError):
                QualityPolicy(**values)
        with self.assertRaises(ValueError):
            PowerErrors(measured_pf=-.01)
        with self.assertRaises(ValueError):
            band_check(220, CEEW_SCREEN.voltage_v, absolute_error=float("nan"))


class WaveformTests(unittest.TestCase):
    def setUp(self):
        self.angle = 2 * np.pi * np.arange(640) / 64
        self.v = 100 * sqrt(2) * np.cos(self.angle)
        self.options = dict(sample_rate_hz=3200, fundamental_hz=50,
                            highest_order=20, verified_sampling=True)

    def test_known_phase_and_rms(self):
        current = 10 * sqrt(2) * np.cos(self.angle - np.pi / 3)
        result = waveform_quality(self.v, current, **self.options, synchronized=True,
                                  sinusoidal_confirmed=True)
        self.assertAlmostEqual(result["apparent_kva"], 1)
        self.assertAlmostEqual(result["active_kw"], .5)
        self.assertAlmostEqual(result["fundamental_reactive_kvar"], sqrt(3) / 2)
        self.assertAlmostEqual(result["displacement_pf"], .5)
        self.assertAlmostEqual(result["true_pf"], .5)
        self.assertGreater(result["correction_kvar"], 0)

    def test_true_pf_and_displacement_pf_differ(self):
        i = sqrt(2) * (4 * np.cos(self.angle) + 3 * np.cos(3 * self.angle))
        result = waveform_quality(self.v, i, synchronized=True, **self.options)
        self.assertAlmostEqual(result["current_a"]["thd_pct"], 75)
        self.assertAlmostEqual(result["displacement_pf"], 1)
        self.assertAlmostEqual(result["true_pf"], .8)
        self.assertTrue(result["low_true_pf"])
        self.assertFalse(result["low_displacement_pf"])
        self.assertIsNone(result["correction_kvar"])
        with self.assertRaises(ValueError):
            waveform_quality(self.v, i, **self.options, synchronized=True, sinusoidal_confirmed=True)

    def test_overlapping_harmonic_contributes_to_active_power(self):
        v = self.v + 10 * sqrt(2) * np.cos(5 * self.angle)
        i = sqrt(2) * (10 * np.cos(self.angle) + 2 * np.cos(5 * self.angle))
        result = waveform_quality(v, i, **self.options, synchronized=True)
        self.assertAlmostEqual(result["active_kw"], 1.02)
        self.assertAlmostEqual(result["fundamental_active_kw"], 1)
        self.assertAlmostEqual(result["voltage_v"]["harmonic_rms"][5], 10)
        self.assertIsNone(result["correction_kvar"])

    def test_dc_and_interharmonics_are_not_thd(self):
        x = self.v + 5 + 2 * sqrt(2) * np.cos(2.5 * self.angle)
        spectrum = harmonic_spectrum(x, **self.options)
        self.assertAlmostEqual(spectrum.dc, 5)
        self.assertAlmostEqual(spectrum.thd_pct, 0)
        self.assertAlmostEqual(spectrum.other_rms, 2)
        self.assertAlmostEqual(spectrum.rms, sqrt(10000 + 25 + 4))

    def test_missing_or_zero_fundamental_has_no_thd(self):
        for x in (np.zeros(640), np.ones(640), np.cos(3 * self.angle)):
            self.assertIsNone(harmonic_spectrum(x, **self.options).thd_pct)
        result = waveform_quality(self.v, np.zeros(640), synchronized=True, **self.options)
        self.assertIsNone(result["true_pf"])
        self.assertIsNone(result["displacement_pf"])

    def test_no_aliasing_incoherent_windows_or_aggregate_input(self):
        for args in (dict(verified_sampling=False), dict(highest_order=32),
                     dict(sample_rate_hz=1 / 180), dict(fundamental_hz=49.9)):
            with self.assertRaises(ValueError):
                harmonic_spectrum(self.v, **{**self.options, **args})
        for bad in (self.v[:-1], np.full(640, np.nan), np.zeros((2, 640)), self.v + 1j):
            with self.assertRaises(ValueError):
                harmonic_spectrum(bad, **self.options)
        with self.assertRaises(ValueError):
            waveform_quality(self.v, self.v, synchronized=False, **self.options)
        with self.assertRaises(ValueError):
            waveform_quality(self.v, self.v[:-64], synchronized=True, **self.options)
