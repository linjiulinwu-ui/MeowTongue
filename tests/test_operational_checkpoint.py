from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec
from experiments.language_progress import _received, audit_current, logic_progress
from experiments.operational_checkpoint import IDS, MEDIA, REVIEW, SHARED, eighth_checkpoint
from experiments.question_checkpoint import active_cases


class OperationalCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_night_only_requires_audited_absence_at_every_daytime_slot(self):
        case = self.active["12-15"]
        positive = case["trials"]["fits-agreed-definition"]["facts"]
        self.assertEqual(case["trials"]["last-required-evidence-missing"]["expected"], "unknown")
        self.assertEqual(case["trials"]["different-context-only"]["expected"], "unknown")
        conflicting = {"id": "day-appearance", "literal": ["participant_in", "本窗前识别的甲猫", "本轮窗前日查乙"]}
        self.assertEqual(_received(case["question"], [*positive, conflicting], case["domains"])["state"], "both")
        self.assertEqual(_received(case["question"], [*positive[:-1], conflicting], case["domains"])["state"], "false")

    def test_weekly_exact_count_rejects_two_jobs_in_one_week(self):
        case = self.active["11-15"]
        facts = case["trials"]["fits-agreed-definition"]["facts"]
        extra = {"id": "same-week-extra", "literal": ["during", "乙周整理", "甲周"]}
        self.assertEqual(_received(case["question"], [*facts, extra], case["domains"])["state"], "both")
        self.assertEqual(_received(case["question"], [*facts[:-1], extra], case["domains"])["state"], "false")

    def test_triggers_execution_and_permission_have_independent_evidence(self):
        case = self.active["07-04"]
        self.assertEqual(case["trials"]["guard-without-execution"]["expected"], "unknown")
        self.assertEqual(case["trigger_trials"]["executed-without-trigger-proof"]["expected"], "unknown")
        self.assertEqual(case["trigger_trials"]["lookalike-only"]["expected"], "unknown")
        bonus = self.active["08-19"]
        self.assertEqual(bonus["trials"]["complete-qualified-compliance"]["expected"], "true")
        self.assertEqual(bonus["trials"]["other-result"]["expected"], "unknown")

    def test_false_definition_receipt_cannot_close_gate(self):
        report = json.loads(MEDIA.read_bytes())
        case = next(row for row in report["exchanges"] if row["id"] == "09-15")
        trace = case["receipt"]
        trace["decoded"]["fields"]["state"] = "received"
        trace["canonical_packet_bytes"] = len(codec.encode(trace["decoded"]))
        with TemporaryDirectory() as path:
            edited = Path(path) / "wrong-receipt.json"
            edited.write_text(json.dumps(report), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "receipt changed"):
                eighth_checkpoint(self.audit, media=edited)

    def test_shared_word_must_be_used_without_repeating_its_definition(self):
        report = json.loads(SHARED.read_bytes())
        row = report["sessions"]["02-15/fits-agreed-definition"]
        row["history"][-1]["act"]["define"] = row["catalog"]["definitions"]
        with TemporaryDirectory() as path:
            edited = Path(path) / "inline-definition.json"
            edited.write_text(json.dumps(report), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "learned definition"):
                eighth_checkpoint(self.audit, shared=edited)

    def test_duplicate_normalized_request_fails(self):
        modified = deepcopy(self.audit)
        rows = {row["id"]: row for row in modified["requalified"]}
        for key in ("statement", "question", "domains"):
            rows["08-08"][key] = rows["02-08"][key]
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            eighth_checkpoint(modified)

    def test_renaming_an_existing_definition_does_not_add_a_distinct_meaning(self):
        modified = deepcopy(self.audit)
        rows = {row["id"]: row for row in modified["requalified"]}
        original = rows["02-15"]["statement"]["define"][0]
        current = rows["03-15"]["statement"]["define"][0]
        current["body"] = original["body"]
        with self.assertRaisesRegex(ValueError, "share a normalized definition"):
            eighth_checkpoint(modified)

    def test_complete_evidence_closes_eighth_gate(self):
        gate = eighth_checkpoint(self.audit)
        self.assertEqual(len(IDS), 24)
        self.assertEqual((gate["examined_count"], gate["definition_receipts"], gate["request_receipts"]), (192, 9, 15))
        self.assertEqual((gate["guard_replies"], gate["scope_refusals"], gate["shared_learning_sessions"]), (15, 6, 14))
        ids = set(REVIEW.read_text(encoding="utf-8").splitlines())
        original = {**self.audit, "counted": len(ids),
                    "requalified": [row for row in self.audit["requalified"] if row["id"] in ids]}
        self.assertEqual(logic_progress(original)["audited_gates"], list(range(10, 81, 10)))
