from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from src.api.app import app
from src.api.routers import reviews


class ReviewApiTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(reviews, "db_path", return_value=Path(tmp.name)/"reviews.db"))
        self.enterContext(patch.object(reviews.research_evidence, "ceew", return_value=[
            dict(track="mathura_chronological",meter="MH01",date="2021-02-01")]))
        self.client = TestClient(app)
        self.url = "/reviews/ceew/mathura_chronological:MH01:2021-02-01/"
        self.body = dict(revision=0,reviewer="Test reviewer",notes="Synthetic test",outcome="pending")

    def test_append_reload_conflict_and_separation(self):
        url = self.url+"demonstration"
        self.assertEqual(self.client.post(url,json=self.body).status_code,201)
        self.assertEqual(self.client.post(url,json=self.body).status_code,409)
        self.assertEqual(self.client.post(url,json=dict(self.body,revision=1,notes="Follow up")).status_code,201)
        history = self.client.get(url).json()
        self.assertEqual([r["notes"] for r in history],["Synthetic test","Follow up"])
        self.assertIn("+00:00",history[0]["reviewed_at"])
        for other in (self.url+"inspection", url.replace("/ceew/","/sgcc/")):
            self.assertEqual(self.client.get(other).json(),[])

    def test_evidence_and_attestation(self):
        payload = dict(self.body,outcome="confirmed electrical issue")
        url = self.url+"inspection"
        self.assertEqual(self.client.post(url,json=payload).status_code,422)
        payload.update(inspection_date="2020-01-03",evidence="Synthetic test fixture")
        self.assertEqual(self.client.post(url,json=payload).status_code,422)
        payload["independently_verified"]=True
        self.assertEqual(self.client.post(self.url+"demonstration",json=payload).status_code,422)
        self.assertEqual(self.client.post(url,json=payload).status_code,201)
        self.assertEqual(self.client.post(url.replace("MH01","unknown"),json=payload).status_code,404)
