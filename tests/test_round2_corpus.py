from collections import Counter
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp.logic import Language
from awlp.open_language import lexicon
from experiments.round2 import corpus as c, semantic_probe as probe


class Round2CorpusTests(unittest.TestCase):
    def test_split_isolation_and_private_material(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            summary = c.prepare(root, 23, 453011)
            self.assertNotIn("453011", json.dumps(summary))
            cases = json.loads((root / "evaluator_private/corpus.json").read_bytes())
            public = (root / "role_cards/answer/cards.jsonl").read_text(encoding="utf8")
            self.assertNotIn('"gold"', public)
            self.assertNotIn(cases[0]["gold"]["canary"], public)
            self.assertNotIn(cases[0]["gold"]["definition"]["name"], public)
            with self.assertRaises(ValueError):
                c.prepare(root, 4, 4)
        self.assertEqual(len(cases), 264)
        self.assertEqual(len(set(x["id"] for x in cases)), 264)
        splits = {}
        for case in cases:
            self.assertEqual(splits.setdefault(case["structure"], case["split"]), case["split"])
        formal = [x for x in cases if x["split"] != "pilot"]
        self.assertEqual(Counter(x["gold"]["expected"] for x in formal), dict.fromkeys(c.STATES, 60))
        for category in c.CATEGORIES:
            items = [x for x in formal if x["category"] == category]
            self.assertEqual(Counter(x["split"] for x in items), {"iid": 15, "holdout": 15})
            for flag, count in (("probe", 15), ("control", 3), ("stability", 3)):
                self.assertEqual(sum(x[flag] for x in items), count)
            paired = [x for x in items if "counterfactual" in x]
            self.assertEqual(len(paired), 6)
            for x in paired:
                alt = c.counterfactual(x)
                self.assertEqual(c.card(x, "start"), c.card(alt, "start"))
                self.assertNotEqual(x["gold"]["expected"], alt["gold"]["expected"])
        controls = c.controls(formal)
        self.assertEqual({x["cluster"] for x in controls}, {x["mismatch"] for x in controls})
        self.assertTrue(all(x["cluster"] != x["mismatch"] for x in controls))
        self.assertEqual(sum(x["flatten"] for x in controls), 3)

    def test_count_oracle_exhaustive(self):
        domain = {"d": ["a", "b", "c", "d"]}
        basis = [["intact", x] for x in domain["d"]]
        for states in product(c.STATES, repeat=4):
            world = dict(zip(map(tuple, basis), states))
            facts = c._facts(basis, states, c.random.Random(13))
            engine = Language({"domains": domain, "facts": facts}, lexicon=lexicon())
            for op in ("count.atleast", "count.atmost"):
                form = [op, 2, {"?i": "d"}, ["intact", "?i"]]
                self.assertEqual(c.oracle(form, domain, world), engine.query(form)["state"])
        self.assertEqual(c.oracle(form, domain, {}), "unknown")
        self.assertEqual(c.oracle(form, domain, dict.fromkeys(map(tuple, basis), "both")), "both")

    def test_reference_and_source_errors(self):
        for case in c.pilot():
            history = c.trajectory(case)
            self.assertTrue(c.score(case, history)["passed"])
            if history[-1]["act"]["act"] == "report":
                history[-1]["act"]["source"] = "invented_observer"
                self.assertFalse(c.score(case, history)["passed"])
            if case["category"] == "correction":
                history = c.trajectory(case)
                history[2]["act"]["claim"] = history[1]["act"]["claim"]
                self.assertFalse(c.score(case, history)["passed"])

    def test_probe_cutoff_invalid_sender_and_no_target(self):
        case = next(x for x in c.pilot() if x["category"] == "correction")
        history = c.trajectory(case)
        history[-1]["act"]["detail"] = "downstream answer"
        history[-2]["outcome"]["proof"] = "leaked"
        request = probe.build(case, history, len(history)-2)
        for word in ("outcome", "downstream", "proof", "need", "gold", "leaked"):
            self.assertNotIn(word, json.dumps(request))
        request["messages"][-1]["message"]["ask"] = case["gold"]["basis"][0]
        received = probe._interpret(request)
        result = probe.score(case, request, received)
        self.assertTrue(result["faithful"])
        self.assertFalse(result["end_to_end"])
        missing = probe.score(case, None, None)
        self.assertEqual(missing["assigned"], 1)
        self.assertFalse(missing["end_to_end"])
        self.assertIsNone(missing["faithful"])
        history[-2]["act"] = 'embedded {"proof":"leak"}'
        with self.assertRaises(ValueError):
            probe.build(case, history, len(history)-2)
