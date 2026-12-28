"""Three-minute event behavior without local pilot files."""
from dataclasses import replace
from datetime import datetime, timedelta
import unittest

from src.electrical.diagnostics import (
    CHANNEL, CONFLICT, GAP, INTERRUPTION, RECOVERY, SUPPLY,
    MeanCurrentRating, MeterTrace, Policy,
)
from src.electrical.energy import Source
from src.electrical.investigation import Investigation, alignment
from src.electrical.limits import CEEW_SCREEN, GRID_FREQUENCY_REFERENCE
from src.electrical.telemetry import ceew_interval


def sample(slot, e=.01, v=230, i=1, f=50, meter="BR01", verified=True):
    return ceew_interval(source=Source.CEEW_BAREILLY, meter=meter,
                         timestamp=datetime(2019, 1, 1, 23, 57) + timedelta(minutes=3 * slot),
                         energy_kwh=e, mean_voltage_v=v, mean_current_a=i, frequency_hz=f,
                         energy_semantics_verified=verified)


def zero(slot):
    return sample(slot, 0, 0, 0, 0)


def by_kind(trace, kind, **kwargs):
    return [x for x in trace.events(**kwargs) if x["kind"] == kind]


class DiagnosticTests(unittest.TestCase):
    def test_unsigned_zero_and_missing_are_distinct_from_deviation(self):
        trace = MeterTrace.from_samples([
            zero(0), zero(1), sample(2, e=0, i=0), sample(5, e=0, i=0), zero(6), sample(8),
        ])
        outages = by_kind(trace, INTERRUPTION)
        self.assertEqual([event["minutes"] for event in outages], [6, 3])
        self.assertEqual(outages[0]["start"], "2019-01-01T23:57:00")
        self.assertEqual(outages[0]["end_exclusive"], "2019-01-02T00:03:00")
        self.assertEqual(outages[0]["evidence"]["voltage_v"]["max"], 0)
        self.assertEqual(outages[0]["evidence"]["next_slot"], RECOVERY)
        self.assertEqual(outages[1]["evidence"]["next_slot"], "gap")
        recovery, = by_kind(trace, RECOVERY)
        self.assertEqual(recovery["start"], outages[0]["end_exclusive"])
        self.assertEqual(recovery["severity"], "info")
        gaps = by_kind(trace, GAP)
        self.assertEqual([x["minutes"] for x in gaps], [6, 3])
        self.assertEqual(gaps[0]["evidence"]["observed_slots"], 0)
        self.assertIsNone(gaps[0]["evidence"]["energy_kwh"])
        self.assertEqual({e["kind"] for e in trace.events()}, {GAP, INTERRUPTION, RECOVERY})

    def test_interruption_censored_at_record_end_or_inconsistent_reading(self):
        trace = MeterTrace.from_samples([zero(0), sample(1, f=0), zero(2)])
        self.assertFalse(by_kind(trace, RECOVERY))
        self.assertEqual([e["evidence"]["next_slot"] for e in by_kind(trace, INTERRUPTION)],
                         ["unresolved", "record_end"])

    def test_inclusive_bands_and_sensitivity(self):
        trace = MeterTrace.from_samples([
            sample(0, v=207, f=45), sample(1, v=253, f=55), sample(2, v=206.99, f=44.99),
            sample(3, v=253.01, f=55.01), sample(4, v=230, f=49.8)
        ])
        self.assertEqual([e["kind"] for e in trace.events()],
                         ["undervoltage", "overvoltage", "low_frequency", "high_frequency"])
        policy = Policy(limits=replace(CEEW_SCREEN, frequency_hz=GRID_FREQUENCY_REFERENCE))
        self.assertEqual(len(by_kind(trace, "low_frequency", policy=policy)), 3)

    def test_grouping_splits_on_gap_and_aggregates_actual_evidence(self):
        trace = MeterTrace.from_samples([sample(0, v=270), sample(1, v=261), sample(3, v=260)])
        first, second = by_kind(trace, "overvoltage")
        self.assertEqual((first["minutes"], second["minutes"]), (6, 3))
        self.assertEqual(first["evidence"]["voltage_v"], dict(min=261, max=270, slots=2))
        self.assertEqual(first["evidence"]["energy_kwh"]["observed_sum"], .02)
        self.assertTrue(first["possible_explanation"] and first["engineering_check"])

    def test_channel_quality_preserves_partial_rows_and_overlapping_flags(self):
        trace = MeterTrace.from_samples([
            sample(0, v=0, f=0, i=0), sample(1, e=None, v=0, f=0, i=0),
            sample(2, v="bad", i=-2, f=57), sample(3, v=0, f=50, i=0)
        ])
        self.assertFalse(by_kind(trace, GAP) or by_kind(trace, INTERRUPTION))
        self.assertEqual(len(by_kind(trace, CONFLICT)), 2)
        self.assertEqual(len(by_kind(trace, SUPPLY)), 2)
        event, = by_kind(trace, CHANNEL)
        evidence = event["evidence"]
        self.assertEqual(evidence["observed_slots"], 2)
        self.assertEqual(evidence["quality_counts"], {
            CHANNEL: 2, "missing_energy": 1, "invalid_voltage": 1, "negative_current": 1,
        })
        self.assertEqual(evidence["energy_kwh"]["slots"], 1)
        self.assertEqual(len(by_kind(trace, "high_frequency")), 1)

    def test_repeat_counts_starts_in_open_left_window_for_each_kind(self):
        trace = MeterTrace.from_samples(
            sample(n, v=260 if n in (0, 2, 4, 20) else 230, f=60 if n == 2 else 50)
            for n in range(21)
        )
        policy = Policy(repeat_hours=1)
        events = by_kind(trace, "overvoltage", policy=policy)
        self.assertEqual([e["starts_in_window"] for e in events], [1, 2, 3, 3])
        self.assertEqual([e["repeated"] for e in events], [False, False, True, True])
        self.assertEqual(events[2]["severity"], "elevated")
        self.assertFalse(by_kind(trace, "high_frequency", policy=policy)[0]["repeated"])

    def test_duration_priorities_are_configurable(self):
        trace = MeterTrace.from_samples(zero(n) for n in range(5))
        self.assertEqual(next(trace.events())["severity"], "elevated")
        policy = Policy(high_minutes=15, elevated_minutes=9)
        self.assertEqual(next(trace.events(policy))["severity"], "high")

    def test_statistical_current_is_independent_of_ratings(self):
        trace = MeterTrace.from_samples(sample(n, i=amps)
                                        for n, amps in enumerate([1, 1, 2, 2] * 30 + [8]))
        self.assertFalse(by_kind(trace, "overcurrent"))
        high, = by_kind(trace, "abnormal_current")
        self.assertEqual(high["evidence"]["cutoff"], 5)
        rating = MeanCurrentRating(trace.source, trace.point, 2, "Test mean-A limit")
        above, = by_kind(trace, "overcurrent", rating=rating)
        self.assertEqual(above["evidence"]["rated_a"], 2)
        self.assertEqual(above["minutes"], 3)
        policy = Policy(limits=replace(CEEW_SCREEN, loading_pct=400))
        self.assertFalse(by_kind(trace, "overcurrent", policy=policy, rating=rating))
        with self.assertRaises(ValueError):
            list(trace.events(rating=replace(rating, point="BR02")))

    def test_current_screen_unavailable_for_sparse_or_flat_reference(self):
        sparse = MeterTrace.from_samples([sample(0), sample(1, i=40)])
        flat = MeterTrace.from_samples(sample(n) for n in range(150))
        for trace in (sparse, flat):
            self.assertIsNone(trace.current_profile(Policy())["upper_a"])
            self.assertNotIn("abnormal_current", trace.screens(Policy())[0])

    def test_decimal_fence_equality_is_not_abnormal(self):
        amps = [.4, .4, 1.38, 1.38] * 30 + [4.32, 4.33]
        trace = MeterTrace.from_samples(sample(n, i=a) for n, a in enumerate(amps))
        event, = by_kind(trace, "abnormal_current")
        self.assertEqual(event["evidence"]["cutoff"], 4.32)
        self.assertEqual(event["minutes"], 3)
        self.assertEqual(event["evidence"]["current_a"]["min"], 4.33)

    def test_rejects_invalid_policy_or_rating(self):
        for kwargs in (dict(current_iqr=float("nan")), dict(min_current_samples=1),
                       dict(high_minutes=15), dict(repeat_starts=1), dict(repeat_hours=0)):
            with self.assertRaises(ValueError):
                Policy(**kwargs)
        with self.assertRaises(ValueError):
            MeanCurrentRating(Source.CEEW_BAREILLY, "BR01", 5, "")

    def test_does_not_mix_sources_points_or_unreconciled_energy(self):
        row = sample(0)
        simulated = replace(row, power=replace(row.power, source=Source.VIRTUAL_IOT))
        for invalid in ([], [simulated], [row, sample(1, meter="BR02")], [row, row],
                        [sample(1), row], [sample(0, verified=False)]):
            with self.assertRaises(ValueError):
                MeterTrace.from_samples(invalid)

    def test_lags_use_same_centers_and_exact_timestamps(self):
        trace = MeterTrace.from_samples(sample(n, i=0 if n in (0, 2, 5, 8) else 1)
                                        for n in range(10) if n != 6)
        study = alignment(trace)
        self.assertEqual(study["eligible_positive_energy"], 2)
        self.assertEqual(study["eligible_conflicts"], 1)
        self.assertEqual(study["positive_a_on_both_sides"], 1)
        self.assertEqual([study[f"zero_a_lag_{n}_min"] for n in (-6, -3, 0, 3, 6)], [1, 1, 1, 0, 1])
        self.assertEqual(alignment(MeterTrace.from_samples([zero(0)]))["eligible_conflicts"], 0)

    def test_quantization_reports_observed_increments_and_persistence(self):
        study = Investigation()
        study.add(MeterTrace.from_samples(sample(n, e=.001, i=0) for n in range(5)), "B001")
        study.add(MeterTrace.from_samples([sample(0, e=.002, i=.03), sample(1, i=.02)]), "B002")
        result = study.result()
        self.assertEqual(result["reporting_step"]["a"], .01)
        self.assertEqual(result["reporting_step"]["kwh"], .001)
        self.assertEqual(result["counts"]["at_001_kwh"], 5)
        self.assertEqual(result["alignment"]["zero_a_all_five"], 1)
        self.assertEqual(result["affected_meters"], 1)
        self.assertEqual(result["meters"][0]["longest_minutes"], 15)

    def test_reported_energy_comparisons_require_same_meter_and_positive_supply(self):
        study = Investigation()
        study.add(MeterTrace.from_samples([sample(0, i=0), sample(1, i=0, v=0),
                                           sample(2, i=.02), sample(3, i=0, e=.005)]), "B001")
        study.add(MeterTrace.from_samples([sample(0, i=1, e=.005, meter="BR02")]), "B002")
        result = study.result()
        self.assertEqual(result["counts"]["live_same_kwh_also_positive_a"], 1)
        self.assertEqual(result["meters"][0]["min_positive_a"], .02)
