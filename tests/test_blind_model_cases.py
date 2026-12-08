from collections import Counter
import json
import unittest

from awlp import open_language
from awlp.logic import Language
from experiments.blind_model_cases import build_cases, parse_substitute_definition


class BlindModelCasesTests(unittest.TestCase):
    def test_seeded_cases_are_distinct_balanced_and_isolated(self):
        cases = build_cases(seed=1)
        self.assertEqual(cases, build_cases(seed=1))
        self.assertNotEqual(cases, build_cases(seed=2))
        self.assertEqual(len({case["topic"] for case in cases}), 12)
        self.assertEqual(len({case["id"] for case in cases}), 12)
        self.assertEqual(Counter(case["gold"]["expected"] for case in cases),
                         {"true": 3, "false": 3, "unknown": 3, "both": 3})
        combinations = set()
        for case in cases:
            with self.subTest(case=case["id"]):
                gold = case["gold"]
                branch = gold["definition"]["body"][2]
                combinations.add((branch[0], branch[1][0] == "not", gold["expected"]))
                start, answer = (case["roles"][role] for role in ("start", "answer"))
                self.assertEqual(set(start), {"intent", "facts", "withheld"})
                self.assertEqual(set(answer), set(start))
                self.assertIn(gold["first_need"], [fact["literal"] for fact in start["facts"]])
                self.assertIsNot(gold["first_need"], start["facts"][0]["literal"])
                self.assertNotIn(gold["first_need"], [fact["literal"] for fact in answer["facts"]])
                self.assertTrue(answer["facts"])
                self.assertNotIn(gold["definition"]["name"], answer["intent"])
                withheld = start["withheld"] + answer["withheld"]
                markers = [marker for fact in withheld for marker in (fact["id"], *fact["literal"][1:])]
                self.assertEqual(len(markers), len(set(markers)))
                visible = json.dumps([start["intent"], answer["intent"], start["facts"], answer["facts"], gold])
                for marker in markers:
                    self.assertNotIn(marker, visible)
        self.assertEqual(len(combinations), 12)

    def test_substitute_parses_only_the_natural_sender_brief(self):
        cases = build_cases(seed=483)
        bodies = set()
        for case in cases:
            with self.subTest(case=case["id"]):
                gold = case["gold"]["definition"]
                parsed = parse_substitute_definition(case["roles"]["start"]["intent"])
                self.assertEqual(parsed, gold)
                branch = parsed["body"][2]
                bodies.add((branch[0], branch[1][0] == "not"))
                with self.assertRaises(ValueError):
                    parse_substitute_definition(case["roles"]["answer"]["intent"])
        self.assertEqual(bodies, {("and", False), ("or", False), ("and", True)})
        new_brief = ("请定义无参数新词「t_deadbee」。它要求下列两项同时成立。"
                     "第一项是「o_1」通过了检查「schema_1」。"
                     "第二项是「owner_1」拥有「o_1」的所有权，或者从「a_1」可到达「b_1」。")
        self.assertEqual(parse_substitute_definition(new_brief),
                         {"name": "t_deadbee", "params": [],
                          "body": ["and", ["test_passed", "o_1", "schema_1"],
                                   ["or", ["owns", "owner_1", "o_1"], ["reachable", "a_1", "b_1"]]]})

    def test_independent_expectations_match_role_scoped_logic(self):
        for case in build_cases(seed=29):
            with self.subTest(case=case["id"]):
                gold = case["gold"]
                peer = Language({"facts": case["roles"]["answer"]["facts"], "domains": case["domains"]},
                                lexicon=open_language.lexicon())
                self.assertEqual(peer.query(gold["first_need"])["state"], "unknown")
                name = [gold["definition"]["name"]]
                askable = peer.ground_atoms(gold["basis"], field="askable")
                result = peer.query(name, premises=[gold["first_need"]], definitions=[gold["definition"]],
                                    askable=askable)
                self.assertEqual(result["state"], gold["expected"])
                self.assertEqual(result.get("need", []), gold["unresolved"])
                for atom in gold["unresolved"]:
                    self.assertEqual(peer.query(atom)["state"], "unknown")

    def test_size_validation_and_repeat_blocks(self):
        for invalid in (0, -1, True, 1.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                build_cases(seed=1, n=invalid)
        cases = build_cases(seed=1, n=24)
        self.assertEqual(len({case["id"] for case in cases}), 24)
        self.assertEqual(len({case["gold"]["definition"]["name"] for case in cases}), 24)
        self.assertEqual(cases[:2], build_cases(seed=1, n=2))
        self.assertEqual(Counter(case["gold"]["expected"] for case in cases),
                         {"true": 6, "false": 6, "unknown": 6, "both": 6})
