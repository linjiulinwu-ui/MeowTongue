from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import commitment
from experiments.commitment_cases import ACTION, PROMISE, TRIGGER
from experiments.commitment_checkpoint import PROMISE_MEDIA, fifth_checkpoint, normalized_expression
from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import active_cases


class CommitmentCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_promise_and_trigger_do_not_certify_completion(self):
        case = self.active["02-09"]
        for name, expected in (
                ("promise-only", {PROMISE: "true", ACTION: "unknown", TRIGGER: "unknown"}),
                ("trigger-without-action", {PROMISE: "true", ACTION: "unknown", TRIGGER: "true"}),
                ("trigger-ruled-out", {PROMISE: "true", ACTION: "unknown", TRIGGER: "false"}),
                ("action-without-promise-record", {PROMISE: "unknown", ACTION: "true", TRIGGER: "unknown"}),
        ):
            with self.subTest(name=name):
                self.assertEqual(dict(case["trials"][name]["expected"]), expected)

    def test_silence_cannot_establish_nondisclosure(self):
        case = self.active["09-09"]
        self.assertEqual(dict(case["trials"]["missing-action-scope"]["expected"])[ACTION], "unknown")
        self.assertEqual(dict(case["trials"]["action-explicitly-ruled-out"]["expected"])[ACTION], "false")
        self.assertEqual(dict(case["trials"]["action-disputed"]["expected"])[ACTION], "both")

    def test_reordering_a_quoted_conjunction_does_not_hide_a_duplicate(self):
        original = self.active["01-09"]
        parts = commitment.read_assertion(original["statement"])
        permuted = commitment.assertion(parts["speaker"], parts["recipient"], ["and", *parts["goal"][1:][::-1]])
        self.assertNotEqual(original["statement"], permuted)
        self.assertEqual(normalized_expression(original), normalized_expression({**original, "statement": permuted}))
        forged = deepcopy(self.audit)
        next(row for row in forged["requalified"] if row["id"] == "11-09")["statement"] = permuted
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            fifth_checkpoint(forged)

    def test_mutated_acoustic_receipt_cannot_close_checkpoint(self):
        report = json.loads(PROMISE_MEDIA.read_bytes())
        report["exchanges"][0]["statement_receipt"]["decoded"]["fields"]["state"] = "completed"
        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "modified.json"
            fixture.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "acknowledgement"):
                fifth_checkpoint(self.audit, promises=fixture)

    def test_cohort_and_original_recordings_close_gate(self):
        result = fifth_checkpoint(self.audit)
        self.assertEqual(result["examined_count"], 120)
        self.assertEqual((result["duplicate_expressions"], result["duplicate_texts"]), (0, 0))
        self.assertEqual((result["commitment_replies"], result["procedure_step_replies"]), (129, 28))
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:5], [10, 20, 30, 40, 50])
