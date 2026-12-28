"""Deterministic distribution scenarios, saved evidence isolation and HTTP contracts."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.api.routers import feeder_diagnostics
from src.energy_accounting.feeder import analyse_interval
from src.energy_accounting.feeder_events import EventPolicy, detect_events
from src.energy_accounting.feeder_snapshot import DIRECTORY, SCHEMA, SOURCE, read_study
from src.simulator.distribution import MODEL_FRACTION, SCENARIOS, simulate, topology
from src.simulator.distribution_study import build_study, run_scenario


PREFIX = "/api/v1/electrical/feeders"


def rows(name):
    return [analyse_interval(topology(name), inlet=s.inlet, consumers=s.consumers, secondary=s.secondary,
                             loss_error_fraction=MODEL_FRACTION) for s in simulate(name)]


class DistributionStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studies = build_study()["scenarios"]

    def test_deterministic_and_conservative(self):
        self.assertEqual(len(self.studies), 11)
        for name, study in self.studies.items():
            self.assertEqual(study, run_scenario(name))
            self.assertLess(study["validation"]["max_conservation_error_kwh"], 1e-10)
            self.assertEqual(study["network"]["transformer"]["source"], SOURCE)
            self.assertEqual(study["summary"]["intervals"], 12)

    def test_normal_and_idle_cases(self):
        normal = self.studies["normal"]
        self.assertEqual(normal["summary"]["residual_kwh"], 0)
        self.assertEqual(normal["events"], [])
        self.assertFalse(any(i["accounting"]["quality"] for i in normal["intervals"]))
        self.assertAlmostEqual(normal["summary"]["transformer_efficiency_pct"], 100 * 129.2 / 131.05025)
        idle = self.studies["no_load"]
        self.assertEqual(idle["events"], [])
        self.assertEqual(idle["intervals"][4]["transformer"]["efficiency_pct"], 0)
        self.assertEqual(idle["intervals"][4]["technical_loss_pct"], 100)
        self.assertEqual(idle["intervals"][4]["accounting"]["balance"]["downstream_kwh"], 0)

    def test_technical_and_unexplained_differences_are_distinct(self):
        high = self.studies["technical_losses"]["summary"]
        self.assertGreater(high["feeder_loss_kwh"], self.studies["normal"]["summary"]["feeder_loss_kwh"])
        self.assertEqual(high["residual_kwh"], 0)
        self.assertEqual(high["events"], ["high_technical_loss"])
        extra, = self.studies["unmetered_consumption"]["events"]
        self.assertEqual(extra["kind"], "positive_residual")
        self.assertGreater(extra["evidence"]["residual_kwh"], extra["evidence"]["bound_kwh"])
        self.assertEqual(extra["minutes"], 60)
        self.assertEqual(self.studies["meter_error"]["summary"]["events"], ["negative_residual"])
        small = self.studies["small_meter_error"]["summary"]
        self.assertLess(small["residual_kwh"], 0)
        self.assertEqual(small["events"], [])

    def test_missing_and_offset_preserve_valid_windows(self):
        for name in ("missing_telemetry", "timestamp_mismatch"):
            scenario = self.studies[name]
            self.assertIsNone(scenario["summary"]["residual_kwh"])
            self.assertIsNone(scenario["summary"]["downstream_kwh"])
            self.assertEqual(scenario["summary"]["reconciled_intervals"], 8)
            self.assertEqual(scenario["events"][0]["intervals"], 4)
            self.assertIsNotNone(scenario["intervals"][4]["transformer"]["loading_pct"])

    def test_phase_imbalance_neutral_and_configurable_screens(self):
        case = self.studies["phase_imbalance"]
        self.assertAlmostEqual(case["summary"]["peak_loading_pct"], 65)
        self.assertAlmostEqual(case["summary"]["peak_phase_loading_pct"], 110)
        neutral = case["intervals"][4]["secondary"]["neutral_a"]
        self.assertAlmostEqual(neutral, 97.6281, places=4)
        self.assertEqual(case["summary"]["events"], ["current_imbalance", "sustained_overload"])
        self.assertFalse(detect_events(rows("technical_losses"), EventPolicy(technical_loss_pct=8)))
        self.assertFalse(detect_events(rows("single_phase")))
        brief, = detect_events(rows("single_phase"), EventPolicy(overload_minutes=15))
        self.assertEqual(brief["minutes"], 15)

    def test_voltage_imbalance_requires_three_observations(self):
        sample = next(simulate("normal"))
        for v, kinds in (((210, 230, 250), ["voltage_imbalance"]), ((210, 230, None), [])):
            row = analyse_interval(topology("normal"), inlet=sample.inlet, consumers=sample.consumers,
                                   secondary=replace(sample.secondary, voltages_v=v),
                                   loss_error_fraction=MODEL_FRACTION)
            self.assertEqual([e["kind"] for e in detect_events([row])], kinds)

    def test_model_uncertainty_is_based_on_estimate_without_simulation_truth(self):
        sample = next(simulate("normal"))
        inputs = dict(network=topology("normal"), inlet=sample.inlet,
                      consumers=sample.consumers, secondary=sample.secondary)
        result = analyse_interval(**inputs, loss_error_fraction=.15)
        self.assertAlmostEqual(result.accounting.loss_bound_kwh, result.technical_loss_kw * .25 * .15)
        self.assertEqual(analyse_interval(**inputs).accounting.status, "uncertainty_unavailable")
        with self.assertRaises(ValueError):
            analyse_interval(**inputs, loss_error_fraction=.1, loss_error_kwh=.05)


def client(peer="127.0.0.1"):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=(peer, 51233),
                      headers={"Authorization": "Bearer test-only"})


class FeederEndpointTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        self.reader = self.enterContext(patch.object(feeder_diagnostics, "read_study", return_value=build_study()))
        self.client = client()

    def test_get_only_guarded_before_read(self):
        for path in ("/overview", "/scenarios/normal", "/events"):
            url = PREFIX + path
            self.assertEqual(self.client.post(url).status_code, 405)
            self.assertEqual(self.client.get(url, headers={"Authorization": ""}).status_code, 401)
            self.assertEqual(client("192.0.2.2").get(url).status_code, 403)
        self.reader.assert_not_called()

    def test_simulation_labels_summary_detail_and_filter(self):
        overview = self.client.get(PREFIX + "/overview")
        self.assertIn("no-store", overview.headers["cache-control"])
        self.assertTrue(overview.json()["is_simulated"])
        self.assertEqual(set(overview.json()["scenarios"]), set(SCENARIOS))
        self.assertNotIn("intervals", overview.json()["scenarios"]["normal"])
        details = self.client.get(PREFIX + "/scenarios/unmetered_consumption").json()
        self.assertEqual(details["source"], SOURCE)
        self.assertIn("simulation_truth", details["intervals"][4])
        event, = self.client.get(PREFIX + "/events?scenario=overload").json()["events"]
        self.assertEqual(event["kind"], "sustained_overload")
        self.assertEqual(self.client.get(PREFIX + "/events?scenario=unknown").status_code, 404)
        self.assertEqual(self.client.get(PREFIX + "/scenarios/unknown").status_code, 404)

    def test_unreadable_snapshot_fails_closed(self):
        self.reader.side_effect = ValueError("private path")
        response = self.client.get(PREFIX + "/overview")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private path", response.text)

    def test_refuse_changed_or_mixed_evidence(self):
        study = build_study()
        study["scenarios"]["normal"]["intervals"][0]["inlet"]["window"]["source"] = "verified_metered_network"
        payload = json.dumps(study, default=str).encode()
        for digest in ("wrong", sha256(payload).hexdigest()):
            manifest = dict(schema=SCHEMA, source=SOURCE, sha256=digest,
                            validation={k: v["validation"] for k, v in study["scenarios"].items()})
            with patch.object(Path, "read_bytes", side_effect=[json.dumps(manifest).encode(), payload]):
                with self.assertRaises(ValueError):
                    read_study()


@unittest.skipUnless((DIRECTORY / "study.json").is_file(), "Local simulation artifacts unavailable")
class SavedStudyTests(unittest.TestCase):
    def test_saved_api_data_matches_offline_run(self):
        result = read_study()
        self.assertEqual(set(result["scenarios"]), set(SCENARIOS))
        for name, saved in result["scenarios"].items():
            self.assertEqual(saved["summary"], run_scenario(name)["summary"])
