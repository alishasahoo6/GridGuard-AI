import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from src.api.routers import research_evidence as api


class EvidenceTests(unittest.TestCase):
    def test_series_scoped_to_saved_case(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(api, "ROOT", Path(directory)):
            evidence = api.ROOT / api.EVIDENCE
            evidence.mkdir()
            (evidence / "ceew_cases.json").write_text(json.dumps([dict(track="a", meter="m")]))
            (evidence / "ceew_telemetry_gaps.json").write_text("[]")
            source = api.ROOT / "phase-6-4c-baselines"
            source.mkdir()
            (source / "a_validation_predictions.csv").write_text(
                "meter,date,complete_energy_kwh,ridge\nm,2021-01-01,0,1\nx,2021-01-01,3,2\n")
            self.assertEqual(api.series("a","m"), [dict(date="2021-01-01", actual=0, ridge=1)])
            with self.assertRaises(HTTPException) as exc:
                api.series("../outside","m")
            self.assertEqual(exc.exception.status_code,404)

    def test_missing_artifact_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(api,"ROOT",Path(directory)):
            with self.assertRaises(HTTPException) as exc:
                api.sgcc()
            self.assertEqual(exc.exception.status_code,503)
