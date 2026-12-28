"""Offline power-quality cases, provenance checks, and protected API behavior."""
import csv
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np

from src.api.app import app
from src.api.routers import power_quality as router
from src.electrical.quality_snapshot import DIRECTORY, FIELD, SCHEMA, SYNTHETIC, read_snapshot
from src.simulator.power_quality_study import COUNT, build_scenarios


BASE = "/api/v1/electrical/power-quality"


def client(peer="127.0.0.1"):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=(peer, 51342),
                      headers={"Authorization": "Bearer test-only"})


class QualitySimulationTests(unittest.TestCase):
    def test_deterministic_validation_and_direction(self):
        cases = build_scenarios()
        self.assertEqual(cases, build_scenarios())
        self.assertEqual(len(cases), 8)
        self.assertTrue(all(c["source"] == SYNTHETIC and c["validated"] for c in cases.values()))
        poor = cases["poor_pf"]["result"]
        self.assertAlmostEqual(poor["displacement_pf"], .7)
        self.assertGreater(poor["correction_kvar"], 0)
        leading = cases["leading_pf"]["result"]
        self.assertLess(leading["fundamental_reactive_kvar"], 0)
        self.assertIsNone(leading["correction_kvar"])

    def test_uncertainty_and_distortion_cases(self):
        cases = build_scenarios()
        inconsistent = cases["inconsistent_measurements"]["result"]
        self.assertIn("power_triangle", inconsistent["outside_bounds"])
        borderline = cases["within_uncertainty"]["result"]
        self.assertTrue(borderline["nominal_flags"])
        self.assertEqual(borderline["outside_bounds"], [])
        self.assertEqual(borderline["true_pf_range"]["high"], 1)
        nonlinear = cases["harmonic_distortion"]["result"]
        self.assertAlmostEqual(nonlinear["displacement_pf"], .98)
        self.assertLess(nonlinear["true_pf"], .9)
        self.assertIsNone(nonlinear["correction_kvar"])

    def test_cross_source_snapshot_and_integrity_rejected(self):
        invalid = dict(schema=SCHEMA, is_simulated=True, source=SYNTHETIC, scenarios={
            "mixed": {"source": FIELD, "validated": True},
        })
        payload = json.dumps(invalid).encode()
        for digest in ("wrong", sha256(payload).hexdigest()):
            with patch.object(Path, "read_bytes", return_value=payload), patch.object(
                    Path, "read_text", return_value=digest):
                with self.assertRaises(ValueError):
                    read_snapshot(SYNTHETIC)


class QualityApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN="test-only"))
        self.client = client()
        self.simulations = dict(source=SYNTHETIC, is_simulated=True, notice="Simulation",
                                scenarios=build_scenarios(), policy={})
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["district", "meter", "kind", "start", "end_exclusive", "minutes", "severity",
                         "repeated", "unit", "nominal", "limit", "extreme", "delta", "delta_pct",
                         "peak_excess", "excess_unit_minutes", "quality_flagged"])
        for n in (0, 6, 12):
            writer.writerow(["bareilly", "B001", "overvoltage", f"2019-08-01T00:{n:02}:00",
                             f"2019-08-01T00:{n + 3:02}:00", 3, "review", False, "V", 230, 253,
                             255, 25, 100 * 25 / 230, 2, 6, False])
        raw = gzip.compress(stream.getvalue().encode())
        self.fields = dict(source=FIELD, is_simulated=False, notice="Three-minute records", policy={},
                           unavailable={"true_pf": "No S"}, events_sha256=sha256(raw).hexdigest(),
                           districts={"bareilly": dict(source="ceew_bareilly_2019", meters={"B001": {}})})
        self.reader = self.enterContext(patch.object(
            router, "read_snapshot", side_effect=lambda source, _: self.fields if source == FIELD
            else self.simulations))
        self.contents = self.enterContext(patch.object(Path, "read_bytes", return_value=raw))

    def test_guarded_get_only(self):
        for path in ("/field/bareilly", "/field/mathura/events", "/simulations", "/simulations/poor_pf"):
            url = BASE + path
            self.assertEqual(self.client.post(url).status_code, 405)
            self.assertEqual(self.client.get(url, headers={"Authorization": ""}).status_code, 401)
            self.assertEqual(client("192.0.2.10").get(url).status_code, 403)
        self.reader.assert_not_called()

    def test_field_and_simulation_are_separate(self):
        response = self.client.get(BASE + "/field/bareilly")
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertFalse(response.json()["is_simulated"])
        self.assertIn("true_pf", response.json()["unavailable"])
        self.assertNotIn("scenarios", response.json())
        sim = self.client.get(BASE + "/simulations/poor_pf").json()
        self.assertTrue(sim["is_simulated"])
        self.assertEqual(sim["evidence"]["source"], SYNTHETIC)
        self.assertNotIn("districts", sim)
        self.assertEqual(self.client.get(BASE + "/simulations/unknown").status_code, 404)
        self.assertEqual(self.client.get(BASE + "/field/other").status_code, 422)

    def test_pagination_filter_and_typed_evidence(self):
        url = BASE + "/field/bareilly/events?kind=overvoltage&meter=B001&limit=2"
        page = self.client.get(url).json()
        self.assertEqual(page["next_offset"], 2)
        self.assertEqual(len(page["events"]), 2)
        event = page["events"][0]
        self.assertIs(event["quality_flagged"], False)
        self.assertEqual(event["minutes"], 3)
        self.assertEqual(event["peak_excess"], 2)
        last = self.client.get(url + "&offset=2").json()
        self.assertEqual(len(last["events"]), 1)
        self.assertIsNone(last["next_offset"])
        self.assertEqual(self.client.get(url + "&severity=high").json()["events"], [])
        self.assertEqual(self.client.get(BASE + "/field/bareilly/events?limit=101").status_code, 422)
        self.assertEqual(self.client.get(BASE + "/field/bareilly/events?meter=M001").status_code, 404)

    def test_no_fallback_when_field_data_is_corrupt(self):
        self.contents.return_value = b"different"
        self.assertEqual(self.client.get(BASE + "/field/bareilly/events").status_code, 503)
        self.assertEqual(self.client.get(BASE + "/simulations").status_code, 200)
        self.reader.side_effect = FileNotFoundError("private path")
        unavailable = self.client.get(BASE + "/field/bareilly")
        self.assertEqual(unavailable.status_code, 503)
        self.assertNotIn("private path", unavailable.text)


class SavedQualityTests(unittest.TestCase):
    @unittest.skipUnless((DIRECTORY / "field.json").exists(), "Local field snapshot unavailable")
    def test_field_event_reconciliation(self):
        data = read_snapshot(FIELD)
        export = DIRECTORY / "deviation_events.csv.gz"
        self.assertEqual(sha256(export.read_bytes()).hexdigest(), data["events_sha256"])
        with gzip.open(export, "rt", encoding="utf-8") as rows:
            self.assertEqual(sum(1 for _ in csv.DictReader(rows)), 49445)
        for name, observed, event_count in (("bareilly", 2919315, 40187), ("mathura", 550560, 9258)):
            district = data["districts"][name]
            self.assertEqual(district["counts"]["observed"], observed)
            self.assertEqual(sum(x["events"] for x in district["deviations"].values()), event_count)
        self.assertIn("current_thd_pct", data["unavailable"])

    @unittest.skipUnless((DIRECTORY / "simulations.json").exists(), "Local simulations unavailable")
    def test_saved_waveforms_reproduce_active_power(self):
        data = read_snapshot(SYNTHETIC)
        path = DIRECTORY / "synthetic_waveforms.csv"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), data["waveform_sha256"])
        with path.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        for name, case in data["scenarios"].items():
            if case["kind"] == "waveform":
                samples = [float(x["voltage_v"]) * float(x["current_a"])
                           for x in rows if x["scenario"] == name]
                self.assertEqual(len(samples), COUNT)
                self.assertAlmostEqual(np.mean(samples) / 1000, case["result"]["active_kw"])
