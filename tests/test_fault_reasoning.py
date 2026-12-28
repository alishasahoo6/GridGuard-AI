"""Rule behavior and evidence separation. No private data required."""
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
from unittest import TestCase
from unittest.mock import patch

from src.electrical.quality_snapshot import SYNTHETIC
from src.fault_reasoning.engine import QUALITY_POLICY, reason
from src.fault_reasoning.model import FIELD, NETWORK, Packet, Scope, canonical
from src.fault_reasoning.scenarios import network_cases, quality_cases
from src.simulator.distribution_study import build_study
from src.simulator.power_quality_study import build_scenarios


START = datetime(2019, 7, 1)
FIELD_SCOPE = Scope(FIELD["bareilly"], "bareilly", "B001", "a" * 64, START, START + timedelta(minutes=3))
NET = Scope(NETWORK, "fixture", "test-feeder/test-tx", "b" * 64,
            START.replace(tzinfo=timezone.utc), START.replace(tzinfo=timezone.utc) + timedelta(hours=1))
QUALITY = Scope(SYNTHETIC, "fixture", "fixture/fixture", "c" * 64)


def field(v=230, i=1, f=50, e=.01, **other):
    return reason(canonical(FIELD_SCOPE, observed=1, voltage_min=v, voltage_max=v, current_min=i,
                            current_max=i, frequency_min=f, frequency_max=f, energy=e, **other))


def kinds(case):
    return {h["hypothesis"] for h in case["hypotheses"]}


class EvidenceContractTests(TestCase):
    def test_rejects_identity_clock_and_provenance_mismatch(self):
        a = canonical(FIELD_SCOPE, voltage_min=230)
        for b in (replace(FIELD_SCOPE, equipment="B002"), replace(FIELD_SCOPE, provenance="d" * 64),
                  replace(FIELD_SCOPE, end=START + timedelta(minutes=6)),
                  replace(FIELD_SCOPE, source=FIELD["mathura"], run="mathura", equipment="M001"),
                  NET, QUALITY):
            with self.assertRaises(ValueError):
                reason(a, canonical(b))

    def test_reused_devices_cannot_join_scenarios_or_undated_captures(self):
        with self.assertRaises(ValueError):
            reason(canonical(NET, loading=90), canonical(replace(NET, run="other"), peak_phase=120))
        with self.assertRaises(ValueError):
            reason(canonical(QUALITY, true_pf=.7), canonical(QUALITY, apparent=10))

    def test_rejects_spoofed_or_unsupported_sources(self):
        for change in (dict(source="sgcc"), dict(equipment="M001"), dict(provenance=""),
                       dict(start=START + timedelta(seconds=2)), dict(end=START)):
            with self.assertRaises(ValueError):
                replace(FIELD_SCOPE, **change)
        with self.assertRaises(ValueError):
            replace(QUALITY, start=START)
        with self.assertRaises(ValueError):
            replace(NET, start=START, end=START + timedelta(hours=1))

    def test_units_unknown_keys_duplicates_and_missing_are_distinct(self):
        for entry in ({"voltage_min": (30, "kV")}, {"anomaly_score": (.99, "1")},
                      {"current_max": (float("nan"), "A")}, {"energy": (-1, "kWh")},
                      {"observed": (True, "slots")}, {"voltage_thd": (5, "%")}):
            with self.assertRaises(ValueError):
                reason(Packet(FIELD_SCOPE, entry))
        a = canonical(FIELD_SCOPE, observed=1)
        with self.assertRaises(ValueError):
            reason(a, a)
        self.assertEqual(reason(canonical(FIELD_SCOPE, observed=None))["outcome"], "insufficient_evidence")

    def test_equivalent_utc_windows_can_combine(self):
        zone = timezone(timedelta(hours=5, minutes=30))
        local = replace(NET, start=NET.start.astimezone(zone), end=NET.end.astimezone(zone))
        case = reason(canonical(NET, phases=3), canonical(local, peak_phase=110))
        self.assertEqual(kinds(case), {"phase_overload"})


class RuleTests(TestCase):
    def test_missing_versus_four_zero_and_energized_idle(self):
        gap = reason(canonical(FIELD_SCOPE, observed=0))
        self.assertEqual(gap["outcome"], "insufficient_evidence")
        self.assertEqual(kinds(gap), set())
        self.assertEqual(kinds(field(0, 0, 0, 0)), {"supply_interruption"})
        self.assertEqual(field(i=0, e=0)["outcome"], "no_rule_triggered")
        self.assertNotIn("supply_interruption", kinds(field(0, None, 0, 0)))

    def test_recovery_and_voltage_can_coexist(self):
        self.assertEqual(kinds(field(v=260, previous_all_zero=True)), {"overvoltage", "supply_recovery"})
        self.assertEqual(kinds(field(v=253)), set())
        self.assertEqual(kinds(field(v=207)), set())
        self.assertEqual(kinds(field(v=200)), {"undervoltage"})
        self.assertNotIn("supply_recovery", kinds(field(f=0, previous_all_zero=True)))

    def test_channel_conflict_and_contradictory_evidence(self):
        self.assertEqual(kinds(field(0, 0, 0, .002)), {"meter_inconsistency"})
        result = field(v=195, f=0)
        self.assertEqual(kinds(result), {"meter_inconsistency", "undervoltage"})
        low = next(x for x in result["hypotheses"] if x["hypothesis"] == "undervoltage")
        self.assertTrue(low["contradictory_evidence"])

    def test_statistical_fence_does_not_imply_rating(self):
        result = field(i=6, current_fence=4)
        self.assertEqual(kinds(result), {"abnormal_loading"})
        self.assertIn("rating", str(result["hypotheses"][0]["missing_measurements"]))

    def test_uncertainty_boundary_and_quality_gates(self):
        for value in (-.5, .5):
            self.assertEqual(reason(canonical(NET, residual=value, error_bound=.5))["outcome"],
                             "no_rule_triggered")
        self.assertEqual(reason(canonical(NET, residual=10))["outcome"], "insufficient_evidence")
        self.assertEqual(reason(canonical(NET, residual=10, error_bound=.1, time_mismatch=True))["outcome"],
                         "insufficient_evidence")
        self.assertEqual(kinds(reason(canonical(NET, residual=10, error_bound=.1,
                                                missing_consumers=1, reporting_consumers=2))),
                         {"communication_failure"})

    def test_unverified_waveform_never_supports_harmonics(self):
        for kwargs in (dict(current_thd=80), dict(current_thd=80, waveform_verified=True, current_fundamental=0)):
            result = reason(canonical(QUALITY, **kwargs))
            self.assertEqual(result["outcome"], "insufficient_evidence")

    def test_rule_inputs_are_blind_to_scenario_name_and_predictions(self):
        a = reason(canonical(NET, residual=-1, error_bound=.1))
        b = reason(canonical(replace(NET, run="normal"), residual=-1, error_bound=.1))
        self.assertEqual(a["hypotheses"], b["hypotheses"])
        self.assertEqual(kinds(a), {"unexplained_energy_imbalance"})
        self.assertNotIn("probability", json.dumps(a))


class ScenarioTests(TestCase):
    def test_replay_network_without_ground_truth(self):
        study = json.loads(json.dumps(build_study(), default=lambda t: t.isoformat()))
        for scenario in study["scenarios"].values():
            for row in scenario["intervals"]:
                row.pop("simulation_truth")
        with patch("src.fault_reasoning.scenarios.read_study", return_value=study):
            cases = {x["scope"]["run"]: x for x in network_cases()}
        self.assertEqual(kinds(cases["phase_imbalance"]), {"phase_imbalance", "phase_overload"})
        self.assertEqual(kinds(cases["technical_losses"]), {"feeder_technical_loss"})
        self.assertEqual(kinds(cases["winding_stress"]), {"transformer_technical_loss"})
        self.assertEqual(kinds(cases["meter_error"]), {"unexplained_energy_imbalance"})
        self.assertEqual(kinds(cases["unmetered_consumption"]), {"unexplained_energy_imbalance"})
        self.assertEqual(cases["timestamp_mismatch"]["outcome"], "insufficient_evidence")
        self.assertEqual(cases["normal"]["outcome"], "no_rule_triggered")
        self.assertEqual(cases["small_meter_error"]["outcome"], "no_rule_triggered")
        self.assertEqual(kinds(cases["missing_telemetry"]), {"communication_failure"})

    def test_replay_power_quality_with_no_clock_inference(self):
        saved = dict(policy=asdict(QUALITY_POLICY), scenarios=json.loads(json.dumps(build_scenarios())))
        with patch("src.fault_reasoning.scenarios.read_snapshot", return_value=saved):
            cases = {x["scope"]["run"]: x for x in quality_cases()}
        case = cases["harmonic_distortion"]
        self.assertIsNone(case["scope"]["start"])
        self.assertEqual(kinds(case), {"poor_power_factor", "harmonic_distortion"})
        self.assertEqual(kinds(cases["inconsistent_measurements"]), {"meter_inconsistency"})
        self.assertEqual(cases["within_uncertainty"]["outcome"], "insufficient_evidence")
        for result in cases.values():
            for h in result["hypotheses"]:
                for key in ("supporting_evidence", "missing_measurements", "alternative_explanations",
                            "engineering_verification", "severity"):
                    self.assertTrue(h[key])
                self.assertIn("contradictory_evidence", h)
