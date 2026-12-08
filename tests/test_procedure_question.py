from copy import deepcopy
import unittest

from awlp import open_language, logic, procedure_question
from experiments.language_progress import audit_current, logic_progress
from experiments.procedure_cases import CASES
from experiments.question_checkpoint import active_cases
from experiments.reason_checkpoint import scoped_signature


class ProcedureQuestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.cases = active_cases(cls.audit)

    def test_matching_procedure_can_change_with_receiver_evidence(self):
        case = self.cases["11-14"]
        first, other = case["domains"]["plans"]
        for label, wanted in (("first-has-evidence", first), ("alternative-has-evidence", other),
                              ("no-matching-constraint", None), ("both-applicable", None), ("sources-disagree", None)):
            with self.subTest(label=label):
                reply = case["trials"][label]["reply"]
                result = procedure_question.supported_plan({"kind": "ack", "fields": reply}, reply["context"])
                self.assertEqual(result, wanted)

    def test_step_order_must_be_complete_unambiguous_and_plan_specific(self):
        options = self.cases["05-14"]["step_followups"]
        fixture = next(iter(options.values()))
        for name, reading in fixture["trials"].items():
            with self.subTest(name=name):
                reply = reading["reply"]
                parsed = procedure_question.confirmed_order({"kind": "ack", "fields": reply}, reply["context"], [1, 2])
                expected = tuple(reading["expected"]) if reading["expected"] else None
                self.assertEqual(parsed, expected)

    def test_other_context_or_duplicate_binding_rows_cannot_choose_plan(self):
        fields = self.cases["01-14"]["trials"]["first-has-evidence"]["reply"]
        reply = {"kind": "ack", "fields": deepcopy(fields)}
        with self.assertRaisesRegex(ValueError, "does not answer"):
            procedure_question.supported_plan(reply, fields["context"] + 1)
        reply["fields"]["value"]["rows"].append(reply["fields"]["value"]["rows"][0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            procedure_question.supported_plan(reply, fields["context"])

    def test_step_scope_must_include_the_same_ordinals(self):
        body = procedure_question.step_order("预约方案")
        shared = {"steps": ["提交预约", "查收回执"], "positions": [1, 2]}
        sent = open_language.packet(body, 6, domains=shared)
        receiver = logic.Language({"domains": {**shared, "positions": [1, 3]}}, lexicon=open_language.lexicon())
        got = open_language.answer(sent, receiver)
        self.assertEqual(got["fields"], {"context": 6, "detail": "domain-mismatch"})

    def test_method_cases_are_new_frozen_signatures(self):
        self.assertEqual(len(CASES), 12)
        self.assertEqual(len({scoped_signature(case) for case in self.cases.values()}), self.audit["counted"])
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:4], [10, 20, 30, 40])
