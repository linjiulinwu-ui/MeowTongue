from copy import deepcopy
from itertools import product
import unittest

from awlp import cat_script, codec, logic_syntax, open_language as language
from awlp.lexicon import FIELD
from awlp.logic import Language
from awlp.logic_exchange import DOMAIN_FIELD


def knowledge(**kwargs):
    return Language(kwargs, lexicon=language.lexicon())


class OpenCodebookTests(unittest.TestCase):
    def test_catalog_export_is_grouped_complete_and_stable(self):
        catalog = language.export()
        words = catalog["lexicon"]["words"]
        self.assertGreaterEqual(len(words), 120)
        self.assertEqual(len({key for group in catalog["groups"].values() for key in group}), len(words))
        self.assertEqual(sum(map(len, catalog["groups"].values())), len(words))
        self.assertEqual(catalog["lexicon_fingerprint"], language.lexicon().fingerprint)
        self.assertEqual(catalog["lexical_sources"]["english"]["taxonomy_predicate"], "oewn_kind_of")
        words["authorized"]["roles"].clear()
        self.assertEqual(language.export()["lexicon"]["words"]["authorized"]["roles"],
                         ["agent", "operation", "target"])

    def test_open_witness_keeps_an_unspecified_object_unscoped(self):
        formula = logic_syntax.sentence(
            'exists_open(w, contains("clinic", w), instance_of(w, "dispensary"))', lexicon=language.lexicon()
        )
        statement = language.packet({"act": "assert", "claim": formula}, 51)
        question = language.packet({"act": "ask", "ask": formula}, 52)
        self.assertNotIn(DOMAIN_FIELD, statement["fields"])
        self.assertEqual(cat_script.decode(cat_script.encode(codec.decode(codec.encode(statement)))), statement)
        existing = [
            {"id": "outside", "literal": ["contains", "clinic", "room-c"]},
            {"id": "type", "literal": ["instance_of", "room-c", "dispensary"]},
            {"id": "closed-a", "literal": ["not", ["contains", "clinic", "room-a"]]},
            {"id": "closed-b", "literal": ["not", ["contains", "clinic", "room-b"]]},
        ]
        public = {"rooms": ["room-a", "room-b"]}
        bounded = language.packet({"act": "ask", "ask": ["exists", {"?w": "rooms"}, ["and", *formula[2:]]]},
                                  53, domains=public)
        peer = knowledge(domains=public, facts=existing)
        self.assertEqual(language.answer(statement, peer)["fields"]["state"], "received")
        self.assertEqual(language.answer(bounded, peer)["fields"]["state"], "false")
        self.assertEqual(language.answer(question, peer)["fields"]["value"],
                         {"state": "true", "support": ["outside", "type"]})
        self.assertEqual(language.answer(question, knowledge())["fields"]["state"], "unknown")

    def test_open_witness_requires_same_object_and_keeps_negative_evidence_local(self):
        formula = ["exists.open", "?w", ["owns", "cat", "?w"], ["instance_of", "?w", "bicycle"]]
        facts = [{"id": "owner", "literal": ["owns", "cat", "object-a"]},
                 {"id": "different", "literal": ["instance_of", "object-b", "bicycle"]},
                 {"id": "wrong-owner", "literal": ["owns", "dog", "object-b"]}]
        self.assertEqual(knowledge(facts=facts).query(formula),
                         {"state": "unknown", "need": [["instance_of", "object-a", "bicycle"]]})
        facts += [{"id": "wrong-type", "literal": ["not", ["instance_of", "object-a", "bicycle"]]}]
        self.assertEqual(knowledge(facts=facts).query(formula), {"state": "unknown"})
        self.assertEqual(knowledge(facts=facts).query(["not", formula]), {"state": "unknown"})
        facts += [{"id": "right-type", "literal": ["instance_of", "object-a", "bicycle"]}]
        self.assertEqual(knowledge(facts=facts).query(formula), {"state": "true", "support": ["owner", "right-type"]})
        self.assertEqual(knowledge(facts=facts).query(["not", formula]),
                         {"state": "false", "refute": ["owner", "right-type"]})

    def test_open_witness_guards_include_derivations_and_respect_scope(self):
        formula = ["exists.open", "?w", ["contains", "clinic", "?w"],
                   ["exists", {"?t": "types"}, ["instance_of", "?w", "?t"]]]
        world = {"types": ["dispensary"]}
        sent = language.packet({"act": "ask", "ask": formula}, 54, domains=world)
        self.assertIn(DOMAIN_FIELD, sent["fields"])
        facts = [{"id": "room-observed", "literal": ["located", "room", "clinic"]},
                 {"id": "type-observed", "literal": ["instance_of", "room", "dispensary"]}]
        rules = [{"id": "part-rule", "vars": {}, "if": ["located", "room", "clinic"],
                  "then": ["contains", "clinic", "room"]}]
        reply = language.answer(sent, knowledge(domains=world, facts=facts, rules=rules))
        self.assertEqual(reply["fields"]["value"], {"state": "true",
                         "support": ["part-rule", "room-observed", "type-observed"]})
        changed = language.answer(sent, knowledge(domains={"types": ["other"]}, facts=facts, rules=rules))
        self.assertEqual(changed["fields"]["detail"], "domain-mismatch")

    def test_open_witness_rejects_a_nonbinding_or_derived_guard_signature(self):
        for guard in (["owns", "cat", "named"], ["not", ["owns", "cat", "?w"]]):
            formula = ["exists.open", "?w", guard, ["instance_of", "?w", "bicycle"]]
            with self.subTest(guard=guard), self.assertRaises(ValueError):
                knowledge().validate_query(formula)
        definition = {"name": "has_bike", "params": ["?v"], "body": ["owns", "cat", "?v"]}
        formula = ["exists.open", "?w", ["has_bike", "?w"], ["instance_of", "?w", "bicycle"]]
        with self.assertRaisesRegex(ValueError, "primitive fact"):
            knowledge().validate_query(formula, definitions=[definition])

    def test_defined_term_combines_sent_assumption_and_private_evidence(self):
        definition = {"name": "干燥锁", "params": ["?v"],
                      "body": ["and", ["wet", "?v"], ["not", ["authorized", "operator", "start", "?v"]]]}
        body = {"act": "ask", "ask": ["干燥锁", "仪器1"], "define": [definition],
                "with": [["not", ["authorized", "operator", "start", "仪器1"]]]}
        sent = language.packet(body, 44)
        self.assertEqual(codec.decode(codec.encode(sent)), sent)
        peer = knowledge(facts=[{"id": "sensor", "literal": ["wet", "仪器1"]}])
        reply = language.answer(sent, peer)
        self.assertEqual(reply["fields"]["value"], {"state": "true", "support": ["premise:0", "sensor"]})
        follow = language.packet({"act": "ask", "ask": ["authorized", "operator", "start", "仪器1"]}, 45)
        self.assertEqual(language.answer(follow, peer)["fields"]["state"], "unknown")
        with self.assertRaisesRegex(ValueError, "unknown predicate"):
            language.packet({"act": "ask", "ask": ["干燥锁", "仪器1"]}, 46)

    def test_domain_and_codebook_are_pinned_on_wire(self):
        body = {"act": "ask", "ask": ["forall", {"?p": "places"}, ["closed", "?p"]]}
        sent = language.packet(body, 99, domains={"places": ["lab", "hall"]})
        self.assertIn(DOMAIN_FIELD, sent["fields"])
        peer = knowledge(domains={"places": ["hall", "lab"], "unrelated": [1]})
        self.assertEqual(language.answer(sent, peer)["fields"]["state"], "unknown")
        self.assertEqual(language.answer(sent, knowledge(domains={"places": ["lab"]}))["fields"]["detail"],
                         "domain-mismatch")
        bad = deepcopy(sent)
        bad["fields"][FIELD] = "0" * 32
        self.assertEqual(language.answer(bad, peer)["fields"]["detail"], "lexicon-mismatch")

    def test_typed_receipts_do_not_promote_reports_to_facts(self):
        claim = ["ready", "robot", "pickup"]
        acts = {
            "assert": {"claim": claim}, "report": {"source": "peer", "claim": claim},
            "challenge": {"claim": claim}, "correct": {"claim": ["not", claim]},
            "clarify": {"detail": "What is the fixture?"},
            "propose": {"goal": claim, "when": ["powered", "robot"]}, "request": {"goal": claim},
            "define": {"define": [{"name": "可取料", "params": [], "body": claim}], "gloss": {"可取料": "fixture ready"}},
        }
        peer = knowledge()
        for ident, (act, body) in enumerate(acts.items(), 200):
            with self.subTest(act=act):
                context = ident - 1 if act in language.NEEDS_CONTEXT else None
                packet = language.packet({"act": act, **body}, ident, context=context)
                ack = language.answer(packet, peer)["fields"]
                self.assertEqual(ack["context"], ident)
                self.assertEqual(ack["state"], "definition-checked" if act == "define" else "received")
                self.assertEqual(ack["value"]["act"], act)
        question = language.packet({"act": "ask", "ask": claim}, 250)
        self.assertEqual(language.answer(question, peer)["fields"]["state"], "unknown")
        with self.assertRaisesRegex(ValueError, "message reference"):
            language.packet({"act": "correct", "claim": claim}, 251)
        with self.assertRaisesRegex(ValueError, "invalid speech act fields"):
            language.packet({"act": "request", "goal": claim, "execute": True}, 252)

    def test_connectives_match_independent_four_state_truth_tables(self):
        states = {(False, False): "unknown", (True, False): "true", (False, True): "false", (True, True): "both"}
        x, y = ["closed", "hall"], ["closed", "lab"]
        expressions = [["not", x], ["and", x, y], ["or", x, y], ["implies", x, y], ["iff", x, y]]
        requests = [language.packet({"act": "ask", "ask": form}, i) for i, form in enumerate(expressions)]
        for (p, pn), (q, qn) in product(states, repeat=2):
            facts = [{"id": f"f{i}", "literal": literal} for i, (present, literal) in enumerate(
                ((p, x), (pn, ["not", x]), (q, y), (qn, ["not", y]))) if present]
            expected = [(pn, p), (p and q, pn or qn), (p or q, pn and qn),
                        (pn or q, p and qn), ((pn or q) and (qn or p), (p and qn) or (q and pn))]
            peer = knowledge(facts=facts)
            self.assertEqual([language.answer(request, peer)["fields"]["state"] for request in requests],
                             [states[state] for state in expected])
