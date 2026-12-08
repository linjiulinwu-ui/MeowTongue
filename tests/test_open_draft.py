import json
import unittest
from unittest.mock import patch

from awlp.open_draft import PLAN_SCHEMA, SCHEMA, draft, open_goal


class DraftTests(unittest.TestCase):
    def test_domain_snapshot_rechecked_against_sender_knowledge(self):
        text = "Are at least two prints verified?"
        goal = {"ask": ["count.atleast", 2, {"?p": "prints"}, ["verified_by", "?p", "Q1"]]}

        def model(instructions, question):
            self.assertEqual(question, text)
            context = json.loads(instructions.split("Shared codebook and public finite domains: ", 1)[1])
            self.assertEqual(context["relations"]["verified_by"]["roles"], ["claim", "verifier"])
            self.assertEqual(context["domains"], {"prints": ["P1", "P2"]})
            return json.dumps({"goal": goal})

        envelope = draft(text, domains={"prints": ["P1", "P2"]}, model=model)
        self.assertEqual(envelope["schema"], SCHEMA)
        self.assertEqual(open_goal(envelope, domains={"prints": ["P2", "P1"], "extra": [1]}), goal)
        with self.assertRaisesRegex(ValueError, "domains differ"):
            open_goal(envelope, domains={"prints": ["P1"]})
        with self.assertRaisesRegex(ValueError, "installed open codebook"):
            open_goal({**envelope, "lexicon": "0" * 32}, domains={"prints": ["P1", "P2"]})

    def test_preserves_ordered_definitions_negation_and_temporary_facts(self):
        goal = {
            "ask": ["可复核", "事项甲"],
            "with": [["verified_by", "事项甲", "审阅者乙"]],
            "define": [
                {"name": "已核验", "params": ["?x"], "body": ["verified_by", "?x", "审阅者乙"]},
                {"name": "可复核", "params": ["?x"],
                 "body": ["and", ["已核验", "?x"], ["not", ["valid_for", "?x", "立即放行"]]]},
            ],
        }
        answer = draft("假设事项甲已经经乙核验，按这个新定义能复核吗？",
                       model=lambda *_: json.dumps({"goal": goal}))
        self.assertEqual(open_goal(answer, domains={}), goal)

    def test_ambiguity_cannot_open_a_session(self):
        answer = draft("Is there ready?", model=lambda *_: '{"clarify":"Which place?"}')
        self.assertEqual(answer["status"], "clarify")
        self.assertEqual(answer["question"], "Which place?")
        with self.assertRaisesRegex(ValueError, "expected a ready"):
            open_goal(answer, domains={})

    def test_rejects_invalid_or_ambiguous_model_structure(self):
        answers = [
            ('{"goal":{"ask":["wet","cover"],"ask":["closed","lab"]}}', "duplicate"),
            ('{"goal":{"ask":["authorized","person","device"]}}', "arity"),
            ('{"goal":{"ask":["wet","?x"]}}', "unbound"),
            ('{"goal":{"ask":["unknown_word","cover"]}}', "unknown predicate"),
            ('{"goal":{"ask":["forall",{"?x":"made_up"},["wet","?x"]]}}', "finite domains"),
            ('{"goal":{"ask":["wet","cover"],"execute":true}}', "draft goal"),
            ('{"goal":{"ask":["wet","cover"]},"clarify":"Where?"}', "exactly one"),
            ('{"clarify":"  "}', "clarification"),
            ('```json\n{"goal":{"ask":["wet","cover"]}}\n```', "JSON object"),
        ]
        for raw, reason in answers:
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, reason):
                draft("question", model=lambda *_: raw)
        with self.assertRaisesRegex(ValueError, "unknown predicate"):
            draft("cyclic definition", model=lambda *_: json.dumps({"goal": {
                "ask": ["自引", "a"], "define": [{"name": "自引", "params": ["?x"], "body": ["自引", "?x"]}],
            }}))

    def test_public_scope_is_checked_locally_and_provider_setup_has_diagnostic(self):
        with patch("awlp.open_draft.agents.llm_chat", side_effect=KeyError("AWLP_LLM_URL")) as model:
            with self.assertRaisesRegex(ValueError, "invalid finite domain"):
                draft("question", domains={"p": [None]})
            model.assert_not_called()
            with self.assertRaisesRegex(ValueError, "AWLP_LLM_URL and AWLP_LLM_MODEL"):
                draft("question")

    def test_plan_keeps_its_separate_schema_and_fingerprints_optional_branches(self):
        plan = {"questions": [
            {"id": "first", "ask": ["closed", "hall"]},
            {"id": "on-conflict", "ask": ["exists", {"?x": "stations"}, ["powered", "?x"]],
             "when": {"id": "first", "states": ["both"]}},
        ]}
        model = lambda *_: json.dumps({"plan": plan})
        envelope = draft("check the hall and check stations in case of conflicting evidence",
                         domains={"stations": ["A", "B"]}, model=model)
        self.assertEqual(envelope["schema"], PLAN_SCHEMA)
        self.assertEqual(open_goal(envelope, domains={"stations": ["B", "A"]}), plan)
        with self.assertRaisesRegex(ValueError, "domains differ"):
            open_goal(envelope, domains={"stations": ["A"]})
        with self.assertRaisesRegex(ValueError, "draft goal"):
            open_goal({**envelope, "schema": SCHEMA}, domains={"stations": ["A", "B"]})

    def test_rejects_unsupported_plan_conditions_and_skipped_branch_formula_errors(self):
        first = {"id": "first", "ask": ["wet", "coat"]}
        for second, detail in (
            ({"id": "second", "ask": ["wet", "coat"], "when": {"id": "second", "states": ["true"]}},
             "earlier question"),
            ({"id": "second", "ask": ["wet", "coat"], "when": {"id": "first", "states": ["skipped"]}},
             "accepted result states"),
            ({"id": "second", "ask": ["not_a_relation", "coat"], "when": {"id": "first", "states": ["true"]}},
             "unknown predicate"),
        ):
            with self.subTest(second=second), self.assertRaisesRegex(ValueError, detail):
                draft("check two things", model=lambda *_: json.dumps({"plan": {"questions": [first, second]}}))
