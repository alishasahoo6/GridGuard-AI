"""Ranking invariants on small, explicit fixtures. No private data or model required."""
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.evidence_fusion import Policy, archive, rank, rank_case, study
from src.fault_reasoning.engine import QUALITY_POLICY, reason
from src.fault_reasoning.model import FIELD, NETWORK, QUALITY, Packet, Scope, canonical
from src.fault_reasoning.scenarios import network_cases, quality_cases
from src.simulator.distribution_study import build_study
from src.simulator.power_quality_study import build_scenarios


START = datetime(2019, 7, 1)
METER = Scope(FIELD["bareilly"], "bareilly", "B001", "1" * 64, START, START + timedelta(minutes=3))
UTC = START.replace(tzinfo=timezone.utc)
NET = Scope(NETWORK, "demo", "F/T", "2" * 64, UTC, UTC + timedelta(hours=1))
PQ = Scope(QUALITY, "demo", "fixture/demo", "3" * 64)


def meter(slots=1, **changes):
    values = dict(observed=slots, voltage_min=190, voltage_max=190, frequency_min=50,
                  frequency_max=50, current_min=1, current_max=1, energy=.003)
    values.update(changes)
    return canonical(replace(METER, end=START + timedelta(minutes=3 * slots)), **values)


def network(**changes):
    values = dict(time_mismatch=False, missing_consumers=0, reporting_consumers=3,
                  residual=2, error_bound=.5)
    values.update(changes)
    return canonical(NET, **values)


def rows(case):
    return {h["hypothesis"]: h for h in case["hypotheses"]}


def scores(case):
    return {name: (h["rank"], h["strength"]["points"]) for name, h in rows(case).items()}


class Boundaries(unittest.TestCase):
    def test_split_inputs_are_order_independent_and_do_not_mutate(self):
        base = meter()
        before = deepcopy(base.readings)
        extra = canonical(METER, current_fence=.5)
        result = rank(base, extra)
        self.assertEqual(result, rank(extra, base))
        self.assertEqual(result, rank_case(reason(base, extra)))
        self.assertEqual(base.readings, before)
        self.assertEqual(scores(result), {"undervoltage": (1, 3), "abnormal_loading": (2, 2)})
        self.assertEqual([step["priority"] for step in result["verification"]], [1, 2])

    def test_cross_boundary_evidence_and_duplicate_measurements_are_rejected(self):
        for scope in (replace(METER, equipment="B002"), replace(METER, provenance="4" * 64),
                      replace(METER, end=METER.end + timedelta(minutes=3)),
                      replace(METER, source=FIELD["mathura"], equipment="M001", run="mathura"),
                      NET, PQ):
            with self.assertRaises(ValueError):
                rank(meter(), canonical(scope))
        with self.assertRaises(ValueError):
            rank(meter(), meter())
        with self.assertRaises(ValueError):
            rank(network(), canonical(replace(NET, run="other"), loading=120))
        with self.assertRaises(ValueError):
            rank(canonical(PQ, true_pf=.6), canonical(PQ, displacement_pf=.6))

    def test_bad_units_predictions_and_nonfinite_values_cannot_enter(self):
        for reading in ({"voltage_min": (1, "kV")}, {"energy": (1, "kW")},
                        {"prediction": (.9, "1")}, {"current_max": (float("nan"), "A")},
                        {"observed": (True, "slots")}):
            with self.assertRaises(ValueError):
                rank(Packet(METER, reading))
        with self.assertRaises(ValueError):
            replace(METER, source="sgcc")
        with self.assertRaises(ValueError):
            rank(canonical(NET, phases=2, peak_phase=120))

    def test_stored_claims_are_never_accepted_in_place_of_measurements(self):
        for key in ("unit", "severity", "simulated", "metadata"):
            case = reason(meter())
            if key == "unit":
                case["measurements"]["voltage_max"]["unit"] = "kV"
            elif key == "severity":
                case["hypotheses"][0]["severity"] = "high"
            elif key == "simulated":
                case["scope"]["is_simulated"] = True
            else:
                case["events"] = []
            with self.assertRaises(ValueError):
                rank_case(case)

    def test_observed_zeros_and_absent_slots_remain_distinct(self):
        zero = meter(voltage_min=0, voltage_max=0, frequency_min=0, frequency_max=0,
                     current_min=0, current_max=0, energy=0)
        self.assertEqual(scores(rank(zero)), {"supply_interruption": (1, 2)})
        for packet in (canonical(METER, observed=0), canonical(METER, observed=None),
                       meter(voltage_min=None, voltage_max=None)):
            case = rank(packet)
            self.assertEqual(case["outcome"], "insufficient_evidence")
            self.assertFalse(case["hypotheses"])
            self.assertTrue(case["verification"])
        clean = rank(meter(voltage_min=230, voltage_max=230))
        self.assertEqual(clean["outcome"], "no_rule_triggered")
        self.assertFalse(clean["verification"])


class Ranking(unittest.TestCase):
    def test_tied_first_dense_ranks_and_equal_priority(self):
        case = rank(meter(frequency_min=44, frequency_max=44, current_fence=.5))
        self.assertEqual(scores(case), {"frequency_deviation": (1, 3), "undervoltage": (1, 3),
                                        "abnormal_loading": (2, 2)})
        self.assertEqual([step["priority"] for step in case["verification"]], [1, 1, 2])
        self.assertEqual(rows(case)["undervoltage"]["strength"]["shared_with"], ["frequency_deviation"])

    def test_summed_excess_and_repeated_flag_are_not_extra_support(self):
        first = rank(meter())
        extended = rank(meter(voltage_excess=51, repeated=True))
        self.assertEqual(scores(first), scores(extended))
        self.assertIn("voltage_excess", rows(extended)["undervoltage"]["strength"]["inputs"])

    def test_persistence_threshold_and_severity_are_independent(self):
        for slots, points in ((4, 3), (5, 4), (20, 4)):
            self.assertEqual(scores(rank(meter(slots))), {"undervoltage": (1, points)})
        disabled = Policy(persistence_minutes=None)
        a = rows(rank(meter(), policy=disabled))["undervoltage"]
        b = rows(rank(meter(20), policy=disabled))["undervoltage"]
        self.assertNotEqual(a["severity"], b["severity"])
        self.assertEqual(a["strength"]["points"], b["strength"]["points"])
        self.assertEqual(scores(rank(meter(5), policy=Policy(persistence_minutes=60))),
                         {"undervoltage": (1, 3)})

    def test_sparse_conflict_does_not_inherit_duration_from_voltage(self):
        packet = meter(20, supply_conflicts=1, frequency_min=0)
        case = rank(packet)
        self.assertEqual(scores(case), {"meter_inconsistency": (1, 3), "undervoltage": (2, 2)})
        self.assertIsNone(rows(case)["meter_inconsistency"]["strength"]["persistence_minutes"])
        self.assertEqual(scores(rank(packet, policy=Policy(contradiction_cost=0)))["undervoltage"], (1, 4))
        constant = rank(meter(20, supply_conflicts=20, frequency_min=0, frequency_max=0))
        self.assertEqual(scores(constant)["meter_inconsistency"], (1, 4))

    def test_missing_context_is_charged_once_and_can_withhold(self):
        packet = meter(current_max=None, current_min=None, invalid_channels=1)
        self.assertEqual(scores(rank(packet))["undervoltage"], (2, 2))
        self.assertEqual(scores(rank(packet, policy=Policy(missing_cost=0)))["undervoltage"], (1, 3))
        case = rank(meter(current_max=None), policy=Policy(missing_cost=3))
        self.assertEqual(case["outcome"], "insufficient_evidence")
        self.assertIsNone(case["hypotheses"][0]["rank"])
        self.assertTrue(case["verification"])

    def test_signed_bound_stress_and_missing_boundary(self):
        for sign in (-1, 1):
            for magnitude, points in ((.51, 2), (1, 2), (1.01, 3)):
                case = rank(network(residual=sign * magnitude))
                self.assertEqual(scores(case), {"unexplained_energy_imbalance": (1, points)})
            self.assertEqual(rank(network(residual=sign * .5))["outcome"], "no_rule_triggered")
        for packet in (network(error_bound=None), network(time_mismatch=True),
                       network(time_mismatch=None), network(reporting_consumers=None)):
            case = rank(packet)
            self.assertEqual(case["outcome"], "insufficient_evidence")
            self.assertFalse(any(h["rank"] for h in case["hypotheses"]))
        self.assertTrue(rows(rank(network(error_bound=0))))

    def test_incomplete_network_inputs_cannot_clear_a_screen(self):
        for packet in (network(time_mismatch=None, residual=.1),
                       network(reporting_consumers=None, residual=.1),
                       network(missing_consumers=None, residual=0),
                       canonical(NET, peak_phase=120),
                       canonical(NET, current_imbalance=2, phases=1)):
            result = rank(packet)
            self.assertEqual(result["outcome"], "insufficient_evidence")
            self.assertFalse(result["hypotheses"])
            self.assertTrue(result["verification"])
        self.assertEqual(rank(network(residual=.1))["outcome"], "no_rule_triggered")

    def test_blocked_balance_does_not_suppress_an_independent_loading_check(self):
        result = rank(network(time_mismatch=None, loading=105, phases=3))
        self.assertEqual(result["outcome"], "hypotheses")
        self.assertEqual(scores(result), {"abnormal_loading": (1, 3),
                                         "unexplained_energy_imbalance": (None, 3)})
        self.assertEqual(len(result["verification"]), 2)
        self.assertEqual([s["priority"] for s in result["verification"]], [1, 1])

    def test_verification_distinguishes_missing_channels_from_missing_intervals(self):
        channel = rank(meter(voltage_min=None, voltage_max=None))
        gap = rank(canonical(METER, observed=0))
        self.assertIn("channel", channel["verification"][0]["action"])
        self.assertIn("packet", gap["verification"][0]["action"])
        self.assertIn("signed", rank(network(residual=None))["verification"][0]["action"])

    def test_missing_measurement_cannot_support_waveform_claim(self):
        case = rank(canonical(PQ, voltage_thd=12, waveform_verified=True, voltage_fundamental=None))
        self.assertEqual(case["outcome"], "insufficient_evidence")
        self.assertFalse(case["hypotheses"])

    def test_policy_limits(self):
        for values in (dict(persistence_minutes=0), dict(missing_cost=True), dict(contradiction_cost=-1),
                       dict(residual_multiple=.5), dict(residual_multiple=float("nan"))):
            with self.assertRaises(ValueError):
                Policy(**values)


class ScenarioReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        study = json.loads(json.dumps(build_study(), default=lambda t: t.isoformat()))
        quality = dict(policy=asdict(QUALITY_POLICY), scenarios=json.loads(json.dumps(build_scenarios())))
        with patch("src.fault_reasoning.scenarios.read_study", return_value=study):
            cls.feeders = {c["scope"]["run"]: c for c in network_cases()}
        with patch("src.fault_reasoning.scenarios.read_snapshot", return_value=quality):
            cls.fixtures = {c["scope"]["run"]: c for c in quality_cases()}

    def test_all_twenty_scenarios_have_traceable_terms_and_no_input_mutation(self):
        self.assertEqual((len(self.feeders), len(self.fixtures)), (12, 8))
        for case in [*self.feeders.values(), *self.fixtures.values()]:
            before = deepcopy(case)
            result = rank_case(case)
            self.assertEqual(result, rank_case(case))
            self.assertEqual(case, before)
            self.assertEqual(result["outcome"], case["outcome"])
            for h in result["hypotheses"]:
                s = h["strength"]
                self.assertEqual(s["points"], sum(s["terms"].values()))
                self.assertTrue(s["inputs"])
                self.assertTrue(set(s["inputs"]) <= case["measurements"].keys())
                self.assertNotIn("probability", h)
                self.assertNotIn("confidence", h)

    def test_overload_family_ties_without_duplicate_check_or_unproven_duration(self):
        both = rank_case(self.feeders["overload"])
        self.assertEqual(scores(both), {"abnormal_loading": (1, 3), "phase_overload": (1, 3)})
        self.assertEqual(len(both["verification"]), 1)
        self.assertEqual(both["verification"][0]["hypotheses"], ["abnormal_loading", "phase_overload"])
        self.assertEqual(scores(rank_case(self.feeders["single_phase"])), {"abnormal_loading": (1, 3)})
        uneven = rank_case(self.feeders["phase_imbalance"])
        self.assertEqual(scores(uneven), {"phase_imbalance": (1, 4), "phase_overload": (1, 4)})
        phase = rows(uneven)["phase_overload"]
        self.assertEqual(phase["strength"]["counterevidence"], "context_only")
        self.assertEqual(phase["strength"]["terms"]["contradiction"], 0)

    def test_sustained_model_and_signed_residual_stress(self):
        for run, kind in (("technical_losses", "feeder_technical_loss"),
                          ("winding_stress", "transformer_technical_loss")):
            self.assertEqual(scores(rank_case(self.feeders[run])), {kind: (1, 3)})
        for run, expected in (("meter_error", 3), ("unmetered_consumption", 4)):
            case = self.feeders[run]
            self.assertEqual(scores(rank_case(case)), {"unexplained_energy_imbalance": (1, 4)})
            changed = rank_case(case, Policy(residual_multiple=4))
            self.assertEqual(scores(changed), {"unexplained_energy_imbalance": (1, expected)})
        gap = rank_case(self.feeders["missing_telemetry"])
        self.assertEqual(scores(gap), {"communication_failure": (1, 1)})
        self.assertEqual(rank_case(self.feeders["timestamp_mismatch"])["outcome"], "insufficient_evidence")

    def test_incompatible_event_never_adds_duration(self):
        for change in (dict(transformer_id="other"), dict(source=QUALITY), dict(minutes=300),
                       dict(intervals=1), dict(start="2025-12-31T01:00:00+00:00")):
            case = deepcopy(self.feeders["technical_losses"])
            case["events"][0].update(change)
            with self.assertRaises(ValueError):
                rank_case(case)
        wrong = deepcopy(self.feeders["meter_error"])
        wrong["events"][0]["evidence"]["residual_kwh"] *= -1
        with self.assertRaises(ValueError):
            rank_case(wrong)

    def test_runs_reusing_equipment_and_times_cannot_exchange_peaks(self):
        for destination, origin in (("technical_losses", "winding_stress"),
                                    ("phase_imbalance", "overload"),
                                    ("normal", "phase_imbalance")):
            case = deepcopy(self.feeders[destination])
            other = self.feeders[origin]
            for key in ("equipment", "start", "end_exclusive"):
                self.assertEqual(case["scope"][key], other["scope"][key])
            case["events"] = other["events"]
            with self.assertRaises(ValueError):
                rank_case(case)

    def test_waveform_is_one_sample_and_context_is_not_a_contradiction_of_true_pf(self):
        for run in ("harmonic_distortion", "shared_fifth"):
            result = rank_case(self.fixtures[run])
            self.assertEqual(scores(result), {"poor_power_factor": (1, 3), "harmonic_distortion": (1, 3)})
            pf = rows(result)["poor_power_factor"]["strength"]
            self.assertEqual(pf["shared_with"], ["harmonic_distortion"])
            self.assertEqual(pf["counterevidence"], "context_only")
            self.assertIsNone(pf["persistence_minutes"])
        self.assertEqual(scores(rank_case(self.fixtures["inconsistent_measurements"])),
                         {"meter_inconsistency": (1, 3)})
        self.assertEqual(rank_case(self.fixtures["within_uncertainty"])["outcome"], "insufficient_evidence")


class StudyTests(unittest.TestCase):
    """Exercise publication and integrity checks without access to local archives."""
    def setUp(self):
        other = replace(METER, source=FIELD["mathura"], run="mathura", equipment="M001")
        self.cases = {
            "bareilly": reason(meter(frequency_min=44, frequency_max=44, current_fence=.5)),
            "mathura": reason(canonical(other, observed=0)),
            "network": reason(network(residual=.1)),
            "power_quality": reason(canonical(PQ, true_pf=.6)),
        }
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        prior = dict(case_sha256="0" * 64, groups={k: dict(cases=1) for k in self.cases})
        self.enterContext(patch.object(study.reasoning, "summary", return_value=prior))
        self.enterContext(patch.object(study, "records", side_effect=lambda: iter(self.cases.items())))
        self.stored = {k: dict(id=i, **deepcopy(c)) for i, (k, c) in enumerate(self.cases.items(), 1)}
        self.enterContext(patch.object(study, "_cases", side_effect=lambda k: [dict(self.stored[k])]))

    def test_reproducible_study_includes_abstentions_ties_and_sensitivity(self):
        report = study.build(self.directory)
        self.assertEqual(archive.summary(self.directory), report)
        self.assertEqual(report, study.build(self.directory))
        groups = report["groups"]
        self.assertEqual(groups["mathura"]["outcomes"], {"insufficient_evidence": 1})
        self.assertEqual(groups["network"]["outcomes"], {"no_rule_triggered": 1})
        self.assertEqual(groups["bareilly"]["tied_first"], 1)
        self.assertEqual(groups["bareilly"]["sensitivity"]["no_missing_cost"]["top_set_changed"], 1)
        self.assertEqual(groups["power_quality"]["sensitivity"]["no_missing_cost"]["top_set_changed"], 0)

    def test_late_mismatch_preserves_published_files_and_corrupt_ledger_is_rejected(self):
        report = study.build(self.directory)
        self.stored["power_quality"]["outcome"] = "no_rule_triggered"
        with self.assertRaisesRegex(ValueError, "replay differs"):
            study.build(self.directory)
        self.assertEqual(archive.summary(self.directory), report)
        (self.directory / "mathura.csv.gz").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "ledger checksum"):
            archive.summary(self.directory)

    def test_truncated_source_replay_stops_before_publication(self):
        with patch.object(study, "records", return_value=iter(())):
            with self.assertRaisesRegex(ValueError, "replay differs"):
                study.build(self.directory)
        self.assertFalse(list(self.directory.iterdir()))
