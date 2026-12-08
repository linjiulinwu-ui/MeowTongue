from itertools import product
import unittest

from awlp import cat_script, codec, condition_language, logic, open_language


class ConditionalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rule = {"if": ["available", "?item"], "then": ["ready", "?item", "出库"], "bind": {"?item": "items"}}

    def answer(self, mode, items, assertions, *, receiver_items=None):
        domains = {"items": items}
        body = condition_language.counterexample_question(self.rule, domains, mode=mode)
        original = open_language.packet(body, 71, domains=domains)
        restored = cat_script.decode(cat_script.encode(codec.decode(codec.encode(original))))
        facts = [{"id": f"obs:{i}", "literal": literal} for i, literal in enumerate(assertions)]
        local_scope = domains if receiver_items is None else {"items": receiver_items}
        program = logic.Language({"domains": local_scope, "facts": facts}, lexicon=open_language.lexicon())
        return open_language.answer(restored, program)

    def test_rows_require_evidence_for_the_same_item_and_leave_unobserved_unknown(self):
        facts = [["available", "甲"], ["not", ["ready", "甲", "出库"]],
                 ["available", "乙"], ["ready", "乙", "出库"], ["not", ["ready", "乙", "出库"]],
                 ["available", "丙"], ["not", ["ready", "丁", "出库"]],
                 ["not", ["available", "戊"]], ["not", ["ready", "戊", "出库"]],
                 ["ready", "己", "出库"]]
        reply = self.answer("rows", ["甲", "乙", "丙", "丁", "戊", "己"], facts)
        rows = {row["bind"]["?item"]: row for row in reply["fields"]["value"]["rows"]}
        self.assertEqual({item: row["state"] for item, row in rows.items()},
                         {"甲": "true", "乙": "both", "丙": "unknown", "丁": "unknown", "戊": "false", "己": "false"})
        self.assertEqual(set(rows["甲"]["support"]), {"obs:0", "obs:1"})
        self.assertEqual(set(rows["乙"]["support"]), {"obs:2", "obs:4"})
        self.assertEqual(rows["乙"]["refute"], ["obs:3"])

    def test_existential_audit_distinguishes_proved_clear_from_missing(self):
        ready = ["ready", "甲", "出库"]
        check = ["available", "甲"]
        for literals, expected in (([check, ready], "false"), ([check], "unknown"),
                                   ([check, ["not", ready]], "true"), ([check, ready, ["not", ready]], "both")):
            with self.subTest(expected=expected):
                result = self.answer("any", ["甲"], literals)
                self.assertEqual(result["fields"]["value"]["state"], expected)
        self.assertEqual(self.answer("any", ["甲"], [], receiver_items=["乙"])["kind"], "error")
        with self.assertRaises(ValueError):
            condition_language.counterexample_question({"if": ["available", "?item"], "then": ["available", "甲"]})

    def test_ground_counterexample_preserves_all_combinations_of_evidence(self):
        antecedent, consequence = ["available", "甲"], ["ready", "甲", "出库"]
        body = condition_language.counterexample_question({"if": antecedent, "then": consequence})
        packet = open_language.packet(body, 71)
        names = {(False, False): "unknown", (True, False): "true",
                 (False, True): "false", (True, True): "both"}
        for p_yes, p_no, q_yes, q_no in product((False, True), repeat=4):
            literals = (antecedent, ["not", antecedent], consequence, ["not", consequence])
            present = (p_yes, p_no, q_yes, q_no)
            facts = [{"id": f"f:{i}", "literal": term} for i, term in enumerate(literals) if present[i]]
            world = logic.Language({"facts": facts}, lexicon=open_language.lexicon())
            state = open_language.answer(packet, world)["fields"]["value"]["state"]
            self.assertEqual(state, names[(p_yes and q_no, p_no or q_yes)])
