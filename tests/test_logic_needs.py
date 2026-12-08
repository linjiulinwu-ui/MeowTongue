import unittest
from unittest.mock import patch

from awlp.logic import Language
from awlp.logic_dialogue import Initiator, Responder
from awlp.open_language import lexicon


def rule(ident, first, then, variables=None):
    return {"id": ident, "vars": variables or {}, "if": first, "then": then}


class EvidenceTraceTests(unittest.TestCase):
    def test_chain_and_cycle_use_only_listed_leaves(self):
        target, middle = ["goal", "A"], ["prepared", "A"]
        sensor, hidden, off = ["sensor", "A"], ["secret", "A"], ["off", "A"]
        peer = Language({
            "predicates": {name: 1 for name in ("goal", "prepared", "sensor", "secret", "off")},
            "facts": [{"id": "power", "literal": ["not", off]}],
            "rules": [rule("goal-rule", middle, target), rule("cycle", target, middle),
                      rule("feasible", sensor, middle), rule("refuted", ["and", off, hidden], target)],
        })
        self.assertEqual(peer.query(target), {"state": "unknown", "need": [target]})
        allowed = peer.ground_atoms([sensor, hidden], field="askable")
        self.assertEqual(peer.query(target, askable=allowed), {"state": "unknown", "need": [sensor]})
        self.assertEqual(peer.query(target, askable=frozenset()), {"state": "unknown"})
        self.assertEqual(peer.query(target, askable=allowed, premises=[sensor]), {
            "state": "true", "support": ["feasible", "goal-rule", "premise:0"],
        })

    def test_bound_heads_preserve_repeat_and_domain_constraints(self):
        peer = Language({
            "domains": {"items": ["A", "B"]}, "predicates": {"target": 2, "sensor": 1},
            "rules": [rule("self", ["sensor", "?x"], ["target", "?x", "?x"], {"?x": "items"})],
        })
        sensor = ["sensor", "A"]
        allowed = peer.ground_atoms([sensor], field="askable")
        self.assertEqual(peer.query(["target", "A", "A"], askable=allowed), {"state": "unknown", "need": [sensor]})
        for args in (("A", "B"), ("C", "C")):
            with self.subTest(args=args):
                self.assertEqual(peer.query(["target", *args], askable=allowed), {"state": "unknown"})
        with patch("awlp.logic.MAX_NEED_STEPS", 0):
            self.assertEqual(peer.query(["target", "A", "A"], askable=allowed), {"state": "unknown"})

    def test_query_bindings_and_negative_rule_use_exact_ground_request(self):
        peer = Language({
            "domains": {"items": [1, 2]}, "predicates": {"target": 1, "sensor": 1},
            "rules": [rule("negative", ["not", ["sensor", "?x"]], ["not", ["target", "?x"]], {"?x": "items"})],
        })
        allowed = peer.ground_atoms([["sensor", 2]], field="askable")
        query = {"variables": {"?x": "items"}, "askable": allowed}
        self.assertEqual(peer.query(["target", "?x"], **query), {"rows": [
            {"bind": {"?x": 1}, "state": "unknown"}, {"bind": {"?x": 2}, "state": "unknown", "need": [["sensor", 2]]},
        ]})
        denied = peer.query(["target", "?x"], premises=[["not", ["sensor", 2]]], **query)
        self.assertEqual(denied["rows"][1], {"bind": {"?x": 2}, "state": "false", "refute": ["negative", "premise:0"]})

    def test_responder_uses_the_newly_requested_evidence(self):
        book = lexicon()
        goal, sensor = ["ready", "press", "polish"], ["intact", "cover"]
        peer = Language({"rules": [rule("ready-if", sensor, goal)]}, lexicon=book)
        responder = Responder(peer, askable=peer.ground_atoms([sensor], field="askable"))
        client = Initiator(book, "A")
        client.receive(responder.receive(client.hello()))
        result = client.receive(responder.receive(client.ask({"ask": goal})))
        self.assertEqual(result["fields"]["value"]["need"], [sensor])
        reply = client.receive(responder.receive(client.supply([sensor])))
        self.assertEqual(reply["fields"]["value"], {"state": "true", "support": ["premise:0", "ready-if"]})
