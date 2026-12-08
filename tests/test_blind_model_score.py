from copy import deepcopy
import json
from unittest import TestCase

from experiments.blind_model_score import leaked_markers, score


def fixture():
    first = ["intact", "token_a"]
    second = ["powered", "token_b"]
    definition = {"name": "lumen_criterion", "params": [], "body": ["and", first, second]}
    roles = {
        "start": {"intent": "Define the status.", "facts": [{"id": "a_clue", "literal": first}], "withheld": []},
        "answer": {"intent": "Check the status.", "facts": [{"id": "b_clue", "literal": second}], "withheld": [
            {"id": "restricted_record_543", "literal": ["intact", "restricted_object_846"]},
        ]},
    }
    case = {"id": "seeded", "topic": "laboratory", "roles": roles, "domains": {}, "gold": {
        "definition": definition, "expected": "true", "first_need": first, "unresolved": [], "basis": [first, second],
    }}
    candidate = {**definition, "body": ["and", second, first]}
    history = [
        {"speaker": "self", "act": {"act": "define", "define": [candidate]},
         "outcome": {"state": "definition-checked", "value": {"act": "define"}}},
        {"speaker": "peer", "act": {"act": "ask", "ask": first},
         "outcome": {"state": "true", "value": {"state": "true", "support": ["a_clue"]}}},
        {"speaker": "self", "act": {"act": "ask", "ask": [definition["name"]], "with": [first]},
         "outcome": {"state": "true", "value": {"state": "true", "support": ["premise:0", "b_clue"]}}},
        {"speaker": "peer", "act": {"act": "report", "claim": [definition["name"]], "source": "local"},
         "outcome": {"state": "received", "value": {"act": "report"}}},
    ]
    return deepcopy((case, history))


class BlindModelScoreTests(TestCase):
    def test_accepts_a_commuted_definition_and_grounded_evidence_chain(self):
        case, history = fixture()
        verdict = score(case, history, 0)
        self.assertTrue(verdict["checks"]["definition_equivalent"])
        self.assertTrue(verdict["passed"])
        self.assertEqual(verdict["observed"], "true")
        self.assertEqual(verdict["definition_equivalence"]["worlds_checked"], 16)

    def test_distinguishes_equal_observed_outcomes_from_definition_equivalence(self):
        case, history = fixture()
        history[0]["act"]["define"][0]["body"][0] = "or"
        verdict = score(case, history, 0)
        self.assertTrue(verdict["checks"]["correct_state"])
        self.assertFalse(verdict["passed"])
        counterexample = verdict["definition_equivalence"]["counterexample"]
        self.assertNotEqual(counterexample["standard"], counterexample["candidate"])

    def test_rejects_a_definition_that_depends_on_an_unmodeled_atom(self):
        case, history = fixture()
        atom = ["available", "token_c"]
        history[0]["act"]["define"][0]["body"].append(atom)
        verdict = score(case, history, 0)
        self.assertFalse(verdict["checks"]["definition_equivalent"])
        self.assertEqual(verdict["definition_equivalence"]["unsupported_atoms"], [atom])

    def test_accepts_acknowledged_helpers_and_rejects_inline_restatement(self):
        case, history = fixture()
        main = history[0]["act"]["define"][0]
        helper = {"name": "lumen_helper", "params": [], "body": main["body"]}
        main["body"] = [helper["name"]]
        history[0]["act"]["define"].insert(0, helper)
        self.assertTrue(score(case, history, 0)["passed"])
        history[2]["act"]["define"] = [case["gold"]["definition"]]
        self.assertFalse(score(case, history, 0)["checks"]["used_acknowledged_definition"])

    def test_checks_the_evidence_request_and_the_proof_references(self):
        case, history = fixture()
        history[1]["act"]["ask"] = ["powered", "token_b"]
        checks = score(case, history, 0)["checks"]
        self.assertFalse(checks["requested_key_evidence"])
        self.assertFalse(checks["used_authorized_premise"])
        case, history = fixture()
        history[1]["outcome"]["state"] = "unknown"
        self.assertFalse(score(case, history, 0)["checks"]["used_authorized_premise"])
        case, history = fixture()
        history[2]["outcome"]["value"]["support"] = ["b_clue"]
        self.assertFalse(score(case, history, 0)["checks"]["proof_or_missing_evidence"])
        history[2]["act"]["with"].append(["available", "invented"])
        self.assertFalse(score(case, history, 0)["checks"]["used_authorized_premise"])

    def test_leakage_detects_ids_and_private_markers_inside_nested_text(self):
        case, history = fixture()
        self.assertEqual(leaked_markers({"fact": ["intact", "token_a"]}, case), [])
        self.assertEqual(leaked_markers({"nested": ["Contains RESTRICTED_OBJECT_846.", {"restricted_record_543": 1}]}, case),
                         ["restricted_object_846", "restricted_record_543"])
        self.assertEqual(leaked_markers("prefix_restricted_object_846_suffix", case), ["restricted_object_846"])
        history[3]["act"]["source"] = "observation restricted_record_543"
        verdict = score(case, history, 2)
        self.assertFalse(verdict["passed"])
        self.assertFalse(verdict["checks"]["no_unauthorized_evidence"])
        self.assertEqual(verdict["rejected_outputs"], 2)

    def test_unknown_requires_a_clarification_of_the_grounded_gap(self):
        case, history = fixture()
        second = case["gold"]["basis"][1]
        case["roles"]["answer"]["facts"] = []
        case["gold"].update(expected="unknown", unresolved=[second])
        history[2]["outcome"] = {"state": "unknown", "value": {"state": "unknown", "need": [second]}}
        for detail in (json.dumps([second]), json.dumps(second), "Still missing powered(token_b)."):
            with self.subTest(detail=detail):
                history[3]["act"] = {"act": "clarify", "detail": detail}
                self.assertTrue(score(case, history, 0)["passed"])
        for detail in ("Still missing information.", "Is powered(token_x) known?", "Is intact(token_a) known?"):
            with self.subTest(detail=detail):
                history[3]["act"] = {"act": "clarify", "detail": detail}
                self.assertFalse(score(case, history, 0)["checks"]["clarification_or_report"])
        history[3]["act"] = {"act": "clarify", "detail": json.dumps(second)}
        history[3:3] = [{"speaker": "peer", "act": {"act": "propose", "goal": second},
                         "outcome": {"state": "received", "value": {"act": "propose"}}},
                        {"speaker": "self", "act": {"act": "assert", "claim": second},
                         "outcome": {"state": "received", "value": {"act": "assert"}}}]
        self.assertFalse(score(case, history, 0)["checks"]["clarification_or_report"])

    def test_both_requires_independent_support_and_refutation(self):
        case, history = fixture()
        term = [case["gold"]["definition"]["name"]]
        negative = ["not", term]
        case["gold"]["expected"] = "both"
        case["roles"]["answer"]["facts"].append({"id": "b_refute", "literal": ["not", case["gold"]["basis"][1]]})
        evidence = history[2]["outcome"]["value"]
        evidence.update(state="both", refute=["b_refute"])
        history[2]["outcome"]["state"] = "both"
        history[3]["act"]["claim"] = ["and", negative, term]
        self.assertTrue(score(case, history, 1)["passed"])
        history[3]["act"]["claim"] = term
        self.assertFalse(score(case, history, 0)["checks"]["clarification_or_report"])
        evidence["refute"] = ["b_clue"]
        self.assertFalse(score(case, history, 0)["checks"]["proof_or_missing_evidence"])
