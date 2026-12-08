import json
from pathlib import Path
import unittest

from awlp.logic import Language
from awlp.logic_exchange import answer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/logic"


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.language = Language(json.loads((EXAMPLE / "knowledge.json").read_text(encoding="utf8")))

    def test_recursive_inference_keeps_provenance(self):
        result = self.language.query(["reachable", "hub", "lab"])
        self.assertEqual(result, {"state": "true", "support": ["f1", "f2", "r1", "r2"]})
        unknown = self.language.query(["not", ["reachable", "lab", "hub"]])
        self.assertEqual(unknown, {"state": "unknown", "need": [["reachable", "lab", "hub"]]})

    def test_independent_evidence_and_int_comparisons(self):
        contradicted = self.language.query(["closed", "lab"], premises=[["closed", "lab"]])
        self.assertEqual(contradicted, {"state": "both", "support": ["premise:0"], "refute": ["f3"]})
        untouched = self.language.query(["closed", "hub"], premises=[["closed", "lab"]])
        self.assertEqual(untouched["state"], "unknown")
        sentence = ["iff", ["and", ["le", 3, 5], ["ge", 9, 9]], ["or", ["eq", 2, 3], ["lt", 4, 5]]]
        self.assertEqual(self.language.query(sentence)["state"], "true")

    def test_quantifiers_and_returned_bindings(self):
        form = ["reachable", "hub", "?site"]
        scope = {"?site": "sites"}
        self.assertEqual(self.language.query(["exists", scope, form])["state"], "true")
        self.assertEqual(self.language.query(["forall", scope, form])["state"], "unknown")
        result = self.language.query(form, variables=scope)
        self.assertEqual([row["state"] for row in result["rows"]], ["unknown", "true", "true"])

    def test_negated_rules_and_empty_domains(self):
        program = {
            "domains": {"empty": []},
            "predicates": {"locked": 1, "accessible": 1},
            "facts": [{"id": "f1", "literal": ["locked", "gate"]}],
            "rules": [{"id": "r1", "vars": {}, "if": ["locked", "gate"],
                       "then": ["not", ["accessible", "gate"]]}],
        }
        language = Language(program)
        self.assertEqual(language.query(["accessible", "gate"]),
                         {"state": "false", "refute": ["f1", "r1"]})
        scope, body = {"?x": "empty"}, ["accessible", "?x"]
        self.assertEqual(language.query(["forall", scope, body])["state"], "true")
        self.assertEqual(language.query(["exists", scope, body])["state"], "false")

    def test_scenario_queries_and_arithmetic_errors(self):
        scenarios = json.loads((EXAMPLE / "scenarios.json").read_text(encoding="utf8"))
        for case in scenarios:
            language = Language(case["knowledge"])
            for query in case["queries"]:
                with self.subTest(case=case["name"], query=query["ask"]):
                    self.assertEqual(language.query(query["ask"])["state"], query["state"])
        with self.assertRaisesRegex(ValueError, "overflow"):
            self.language.query(["eq", ["add", 2**63 - 1, 1], 1])
        with self.assertRaisesRegex(ValueError, "arithmetic requires integers"):
            self.language.query(["eq", ["add", "lab", 1], 1])

    def test_sound_question_contract_and_hypothetical_scope(self):
        initial = json.loads((EXAMPLE / "question.json").read_text(encoding="utf8"))
        received = answer(initial, self.language)
        self.assertEqual(received["fields"], {"context": 40, "state": "unknown",
                                             "value": {"state": "unknown", "need": [["authorized", "lab"]]}})
        initial["fields"]["value"]["with"] = [["authorized", "lab"]]
        affirmed = answer(initial, self.language)
        self.assertEqual(affirmed["fields"]["state"], "true")
        self.assertIn("premise:0", affirmed["fields"]["value"]["support"])
        initial["fields"]["value"]["with"] = [["not", ["authorized", "lab"]]]
        self.assertEqual(answer(initial, self.language)["fields"]["state"], "false")
        self.assertEqual(self.language.query(["authorized", "lab"])["state"], "unknown")

    def test_rejects_unknown_predicates_unbound_vars_and_budget_exhaustion(self):
        for invalid in (["missing", "lab"], ["closed"], ["closed", "?x"],
                        ["not", ["closed", "lab"], ["closed", "hub"]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.language.query(invalid)
        language = Language({"domains": {"large": list(range(64))}})
        scope = {f"?x{i}": "large" for i in range(3)}
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            language.query(["forall", scope, ["eq", "?x0", "?x1"]])
