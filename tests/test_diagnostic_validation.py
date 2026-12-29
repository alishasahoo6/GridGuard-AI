"""Test the validation contract on preview data only. Do not generate held-out inputs."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.diagnostic_validation.field import check_ledger
from src.diagnostic_validation.pipeline import infer
from src.diagnostic_validation.protocol import (
    CATALOG, CONDITIONS, HELD_OUT, PREVIEW, Trial, credit, score, summarize, trials,
)
from src.diagnostic_validation.reporting import investigation
from src.diagnostic_validation.signals import generate
from src.diagnostic_validation.study import LOCK, record_hash, run, verify_lock
from src.electrical.diagnostics import MeterTrace
from src.electrical.energy import Source
from src.electrical.telemetry import simulated_interval
from src.evidence_fusion import rank, rank_case
from src.fault_reasoning.engine import reason
from src.fault_reasoning.model import FIELD, METER_DEMO, SOURCES_BY_GROUP, Scope, canonical


def preview(family, scenario, condition="clean", profile=0):
    trial = Trial(family, scenario, PREVIEW[profile], condition)
    case, report = infer(generate(trial, "trial"))
    return case, report, score(trial, case)


class ValidationDesign(unittest.TestCase):
    def test_disjoint_configuration_parameters(self):
        for col in range(len(PREVIEW[0])):
            self.assertTrue({row[col] for row in PREVIEW}.isdisjoint(row[col] for row in HELD_OUT))
        self.assertEqual(len({t for t in trials(HELD_OUT)}), 1344)
        self.assertEqual(len(CONDITIONS), 4)

    def test_lock_change_stops_before_final_generation(self):
        self.assertEqual(len(verify_lock()), 64)
        with patch("src.diagnostic_validation.study.freeze_record", return_value={}), \
                patch("src.diagnostic_validation.study.generate") as generate_input:
            with self.assertRaisesRegex(ValueError, "changed"):
                run(final=True)
            generate_input.assert_not_called()

    def test_changed_record_rejected(self):
        with TemporaryDirectory() as tmp:
            changed = json.loads(LOCK.read_bytes())
            changed["labels"] = "altered"
            path = Path(tmp) / "test.json"
            path.write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                verify_lock(path)

    def test_tie_credit_counts_slots_and_ignores_order(self):
        rows = [dict(rank=r, hypothesis=h) for h, r in zip("abcdef", [1, 1, 2, 2, 2, None])]
        for order in (rows, rows[::-1]):
            self.assertEqual(credit(order, "b", 1), .5)
            self.assertEqual(credit(order, "d", 1), 0)
            self.assertAlmostEqual(credit(order, "e", 3), 1 / 3)
            self.assertEqual(credit(order, "f", 3), 0)
            self.assertEqual(credit(order, "missing", 3), 0)

    def test_positives_controls_and_withheld_denominators(self):
        rows = [preview("meter", name, cond)[2] for name, cond in
                [("sag", "clean"), ("sag", "missing"), ("normal", "clean"), ("blackout_of_data", "clean")]]
        totals = summarize(rows)
        self.assertEqual(totals["positives"], 2)
        self.assertEqual(totals["top1"], .5)
        self.assertEqual(totals["controls"], 1)
        self.assertEqual(totals["correct_abstentions"], 2)
        self.assertIsNone(summarize(rows[2:])["top3"])

    def test_unexpected_claim_counts_even_if_primary_found(self):
        case = preview("meter", "heavy_sag")[0]
        wrong = score(Trial("meter", "sag", PREVIEW[0], "clean"), case)
        self.assertEqual((wrong["primary_found"], wrong["incorrect"], wrong["exact"]), (1, 1, 0))
        control = score(Trial("meter", "normal", PREVIEW[0], "clean"), case)
        self.assertEqual((control["false_alarm"], control["incorrect"]), (1, 2))

    def test_cross_source_scoring_rejected(self):
        q = Trial("meter", "sag", PREVIEW[0], "clean")
        field = dict(scope=dict(is_simulated=False, source=FIELD["bareilly"]))
        for case in (field, preview("wave", "normal")[0]):
            with self.assertRaises(ValueError):
                score(q, case)


class Pipeline(unittest.TestCase):
    def test_no_labels_in_inference_or_reports(self):
        for family in CATALOG:
            block = generate(Trial(family, "normal", PREVIEW[0], "clean"), "opaque")
            self.assertEqual(set(vars(block)), {"family", "run", "payload"})
            case, report = infer(block)
            self.assertIn("Simulation", report)
            self.assertNotIn("normal", report)
            self.assertNotIn("primary", report)
            self.assertEqual(case["outcome"], "no_rule_triggered")

    def test_all_preview_clean_scenarios_replay(self):
        for trial in trials(PREVIEW):
            if trial.condition != "clean":
                continue
            with self.subTest(scenario=trial.scenario):
                block = generate(trial, "x")
                initial = deepcopy(block)
                case, report = infer(block)
                self.assertEqual(block, initial)
                self.assertEqual(record_hash(case, report), record_hash(*infer(generate(trial, "x"))))
                self.assertTrue(score(trial, case)["exact"])
                self.assertIn(case["scope"]["provenance"], report)
                for row in case["hypotheses"]:
                    self.assertIn(row["hypothesis"], report)
                    self.assertIn(row["severity"], report)
                    self.assertIn("Terms", report)
                for step in case["verification"]:
                    self.assertIn(step["action"], report)

    def test_vacancy_zero_is_not_missing_or_interrupted(self):
        vacant, off, gap = [preview("meter", name)[0]
                            for name in ("vacant", "interruption", "blackout_of_data")]
        self.assertEqual(vacant["measurements"]["energy"]["value"], 0)
        self.assertGreater(vacant["measurements"]["voltage_min"]["value"], 0)
        self.assertEqual(vacant["outcome"], "no_rule_triggered")
        self.assertEqual(off["hypotheses"][0]["hypothesis"], "supply_interruption")
        self.assertNotIn("energy", gap["measurements"])
        self.assertEqual(gap["outcome"], "insufficient_evidence")

    def test_meter_provenance_and_source_guards(self):
        sample = simulated_interval("sim/test", datetime(2026, 1, 1), .03, 230, 3, 50)
        self.assertTrue(sample.power.source.simulated)
        self.assertNotIn(METER_DEMO, SOURCES_BY_GROUP.values())
        with self.assertRaises(ValueError):
            MeterTrace.from_samples([sample])
        field = replace(sample, power=replace(sample.power, source=Source.CEEW_BAREILLY))
        with self.assertRaises(ValueError):
            MeterTrace.from_samples([field], simulated=True)
        s = Scope(METER_DEMO, "test", "sim/test", "a" * 64, sample.power.start, sample.power.end)
        with self.assertRaises(ValueError):
            replace(s, equipment="B001")
        with self.assertRaises(ValueError):
            rank(canonical(s, observed=1), canonical(replace(s, end=s.end + timedelta(minutes=3))))
        with self.assertRaises(ValueError):
            rank_case(dict(reason(canonical(s, observed=0)), event_ids={"fake": 1}))

    def test_channel_conflict_weakens_the_voltage_interpretation(self):
        case, report, row = preview("meter", "conflict")
        self.assertEqual(row["ranked"], "1=meter_inconsistency 2=undervoltage")
        self.assertEqual(case["hypotheses"][1]["strength"]["terms"]["contradiction"], -2)
        self.assertIn("Counterevidence", report)

    def test_missing_or_shifted_samples_withhold_dependent_checks(self):
        for condition in ("missing", "skew"):
            for family, name in (("wave", "distorted"), ("meter", "sag")):
                case, _, row = preview(family, name, condition)
                self.assertEqual((row["correct_abstention"], row["top3"]), (1, 0))
                self.assertFalse(case["hypotheses"])
            case, _, row = preview("network", "compound", condition)
            self.assertNotIn("residual", case["measurements"])
            self.assertIn("phase_overload", row["ranked"])
            self.assertEqual(row["incorrect"], 0)

    def test_simultaneous_screens_and_duration(self):
        for profile, expected in ((0, 1), (1, 0)):
            case = preview("meter", "heavy_sag", profile=profile)[0]
            self.assertEqual([h["rank"] for h in case["hypotheses"]], [1, 2])
            self.assertEqual(case["hypotheses"][0]["strength"]["terms"]["persistence"], expected)
        compound = preview("network", "compound")[2]
        self.assertEqual(compound["assertions"], 5)
        self.assertAlmostEqual(compound["top3"], 1 / 3)

    def test_waveform_trace_and_rejected_evidence(self):
        case, report, row = preview("wave", "distorted_lagging")
        self.assertEqual(row["top1"], .5)
        self.assertIn("current_thd", report)
        case["hypotheses"][0]["strength"]["inputs"].append("invented")
        with self.assertRaisesRegex(ValueError, "Untraceable"):
            investigation(case, "fixture")

    def test_field_ledger_integrity_checks_without_real_inputs(self):
        case = preview("meter", "blackout_of_data")[0]
        row = dict(outcome="insufficient_evidence", rank="", hypothesis="")
        check_ledger(case, [row])
        with self.assertRaises(ValueError):
            check_ledger(case, [dict(row, rank="1")])
        with self.assertRaises(ValueError):
            check_ledger(case, [row, row])
