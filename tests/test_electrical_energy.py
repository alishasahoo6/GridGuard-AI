"""Window, provenance and coverage checks for the offline energy balance."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from src.electrical.energy import EnergyWindow, PowerInterval, Source, energy_balance, integrate_active_power
from src.electrical.physics import resistive_loss_kw


START = datetime(2026, 1, 1)
END = START + timedelta(hours=1)
NET = Source.METERED_NETWORK


def interval(left, right, kw):
    return PowerInterval(NET, "x", START + timedelta(minutes=left), START + timedelta(minutes=right), kw)


def integrate(*rows):
    return integrate_active_power(rows, source=NET, point="x", start=START, end=END)


def total(name, kwh):
    return EnergyWindow(NET, name, START, END, kwh, 3600 if kwh is not None else 0)


class IntegrationTests(unittest.TestCase):
    def test_irregular_lengths_and_explicit_export(self):
        result = integrate(interval(0, 15, -2), interval(15, 60, 4))
        self.assertEqual(result.complete_kwh, 2.5)
        self.assertEqual(result.coverage, 1)

    def test_gaps_nulls_and_observed_zero(self):
        result = integrate(interval(0, 5, 0), interval(5, 15, None), interval(30, 55, 12))
        self.assertEqual(result.observed_kwh, 5)
        self.assertEqual(result.coverage, .5)
        self.assertIsNone(result.complete_kwh)
        self.assertEqual(integrate(interval(0, 60, 0)).complete_kwh, 0)
        self.assertIsNone(integrate(interval(0, 60, None)).observed_kwh)
        self.assertIsNone(integrate().observed_kwh)

    def test_square_current_before_integrating(self):
        def loss(amps):
            return resistive_loss_kw(amps, .1, equal_conductors=1)
        kwh = integrate(interval(0, 30, loss(0)), interval(30, 60, loss(20))).complete_kwh
        self.assertAlmostEqual(kwh, .02)
        self.assertGreater(kwh, loss(10) * 1.0)

    def test_duplicate_overlap_order_and_bounds(self):
        for rows in [(interval(0, 30, 1), interval(0, 30, 1)),
                     (interval(0, 30, 1), interval(29, 60, 1)),
                     (interval(30, 60, 1), interval(0, 30, 1)),
                     (interval(0, 61, 1),), (interval(-1, 30, 1),)]:
            with self.assertRaises(ValueError):
                integrate(*rows)
        with self.assertRaises(ValueError):
            interval(5, 5, 0)

    def test_source_and_meter_isolation(self):
        row = interval(0, 60, 1)
        for other in (replace(row, point="y"), replace(row, source=Source.CEEW_MATHURA),
                      replace(row, source=Source.VIRTUAL_IOT)):
            with self.assertRaises(ValueError):
                integrate(other)
        with self.assertRaises(ValueError):
            replace(row, source="SGCC")

    def test_utc_elapsed_and_naive_mismatch(self):
        a = START.replace(tzinfo=timezone.utc)
        b = (END + timedelta(hours=2)).replace(tzinfo=timezone(timedelta(hours=2)))
        row = PowerInterval(NET, "x", a, b, 2)
        self.assertEqual(integrate_active_power([row], source=NET, point="x", start=a, end=b).complete_kwh, 2)
        with self.assertRaises(ValueError):
            integrate(row)
        with self.assertRaises(ValueError):
            replace(row, end=END)

    def test_invalid_coverage(self):
        for value, seconds in [(0, 0), (1, 3601), (None, 300), (2, -5), (float("nan"), 3600)]:
            with self.assertRaises(ValueError):
                EnergyWindow(NET, "x", START, END, value, seconds)


class BalanceTests(unittest.TestCase):
    def test_known_totals_and_loss(self):
        result = energy_balance(total("tx", 200), [total("a", 100), total("b", 80)],
                                expected_points=["a", "b"], technical_loss=total("loss", 6))
        self.assertEqual(result.discrepancy_kwh, 20)
        self.assertEqual(result.discrepancy_pct, 10)
        self.assertEqual(result.residual_kwh, 14)
        self.assertAlmostEqual(result.residual_pct, 7)
        self.assertFalse(result.flags)

    def test_partial_downstream_or_missing_meter_withholds_balance(self):
        for rows in [[total("a", 4)], [total("a", 4), total("b", None)],
                     [total("a", 4), replace(total("b", 0), covered_s=3599)]]:
            result = energy_balance(total("tx", 10), rows, expected_points=["a", "b"])
            self.assertIsNone(result.discrepancy_kwh)
            self.assertIsNone(result.downstream_kwh)
            self.assertIn("incomplete_downstream", result.flags)
        self.assertIsNone(energy_balance(total("tx", None), [total("a", 0)],
                                         expected_points=["a"]).discrepancy_kwh)

    def test_missing_loss_and_known_zero_loss_are_different(self):
        for loss in [None, replace(total("loss", 1), covered_s=100)]:
            result = energy_balance(total("tx", 10), [total("a", 9)], expected_points=["a"], technical_loss=loss)
            self.assertEqual(result.discrepancy_kwh, 1)
            self.assertIsNone(result.residual_kwh)
        result = energy_balance(total("tx", 0), [total("a", 0)], expected_points=["a"], technical_loss=total("loss", 0))
        self.assertEqual(result.residual_kwh, 0)
        self.assertIsNone(result.discrepancy_pct)
        self.assertIsNone(result.residual_pct)

    def test_anomalous_balance_keeps_sign_and_does_not_clip(self):
        result = energy_balance(total("tx", 10), [total("a", 12)], expected_points=["a"],
                                technical_loss=total("loss", 11))
        self.assertEqual(result.discrepancy_pct, -20)
        self.assertEqual(result.residual_kwh, -13)
        self.assertEqual(result.technical_loss_kwh, 11)
        self.assertIn("technical_loss_exceeds_input", result.flags)
        self.assertIn("negative_residual", result.flags)

    def test_reject_unmapped_unaligned_and_incompatible_totals(self):
        a = total("a", 1)
        for rows in [[a, a], [total("z", 5)], [replace(a, source=Source.TRANSFORMER_DEMO)],
                     [replace(a, end=END + timedelta(minutes=5))], [total("a", -1)]]:
            with self.assertRaises(ValueError):
                energy_balance(total("tx", 10), rows, expected_points=["a"])
        for points in ([], ["a", "a"], ["tx"], "a"):
            with self.assertRaises(ValueError):
                energy_balance(total("tx", 10), [a], expected_points=points)
        with self.assertRaises(ValueError):
            energy_balance(total("tx", 10), [a], expected_points=["a"],
                           technical_loss=replace(total("loss", 1), source=Source.TRANSFORMER_DEMO))

    def test_demo_boundary_remains_synthetic_and_ceew_has_no_topology(self):
        tx, a = total("tx", 100), total("a", 95)
        demo = Source.TRANSFORMER_DEMO
        balance = energy_balance(replace(tx, source=demo), [replace(a, source=demo)], expected_points=["a"])
        self.assertTrue(balance.source.simulated)
        with self.assertRaises(ValueError):
            energy_balance(replace(tx, source=Source.CEEW_BAREILLY),
                           [replace(a, source=Source.CEEW_BAREILLY)], expected_points=["a"])
