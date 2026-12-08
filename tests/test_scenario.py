from dataclasses import replace
import unittest

from awlp import open_language, scenario
from awlp.logic import Language
from experiments.language_progress import audit_current
from experiments.scenario_checkpoint import verify_scenario_exchanges


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.assumption = ["happens", "携带雨伞的行程"]
        self.outcome = ["not", ["wet", "旅程末的衣物"]]
        self.study = scenario.Scenario("携伞假设", "counterfactual", "all", self.assumption, self.outcome)

    def evaluate(self, study, worlds):
        evidence, trace = study.evaluate_worlds(worlds)
        actual = Language(evidence, lexicon=open_language.lexicon())
        return actual.query(study.question()["ask"])["state"], trace

    @staticmethod
    def world(*atoms):
        return {"facts": [{"id": f"e:{i}", "literal": atom} for i, atom in enumerate(atoms)]}

    def test_existential_and_universal_models_differ_on_a_counterexample(self):
        worlds = {"一": self.world(self.assumption, self.outcome), "二": self.world(self.assumption, self.outcome[1])}
        self.assertEqual(self.evaluate(self.study, worlds)[0], "false")
        self.assertEqual(self.evaluate(replace(self.study, strength="some"), worlds)[0], "true")

    def test_refuted_assumption_and_actual_facts_do_not_enter_the_model(self):
        worlds = {"一": self.world(["not", self.assumption], self.outcome), "二": self.world(self.assumption)}
        program, trace = self.study.evaluate_worlds(worlds)
        program["facts"].append({"id": "actual-clothes", "literal": self.outcome})
        actual = Language(program, lexicon=open_language.lexicon())
        self.assertEqual(trace["一"]["assumption"], "false")
        self.assertEqual(actual.query(self.study.question()["ask"])["state"], "unknown")
        self.assertEqual(actual.query(self.assumption)["state"], "unknown")
        self.assertEqual(actual.query(self.outcome)["state"], "true")

    def test_nonempty_and_isolated_roster_checked_by_decoded_v1_formula(self):
        body = self.study.assertion()
        self.assertEqual(scenario.read(body), self.study)
        with self.assertRaisesRegex(ValueError, "one to 64"):
            self.study.domains([])
        program, _ = self.study.evaluate_worlds({"一": self.world(self.assumption, self.outcome)})
        empty = Language({**program, "domains": {scenario.SCOPE: []}}, lexicon=open_language.lexicon())
        self.assertEqual(empty.query(self.study.question()["ask"])["state"], "false")
        self.assertNotEqual(self.study.domains(["一"]), replace(self.study, name="其他研究").domains(["一"]))
        body["claim"][-1][2][1][2] = "其他研究"
        with self.assertRaisesRegex(ValueError, "inconsistent scenario"):
            scenario.read(body)

    def test_five_frozen_readings_have_cat_call_evidence(self):
        report = verify_scenario_exchanges(audit_current())
        self.assertEqual((report["new_readings"], report["new_acoustic_replies"]), (5, 40))
        self.assertEqual((report["actual_world_isolation_checks"], report["scope_refusals"]), (10, 5))
