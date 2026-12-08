from copy import deepcopy
import unittest

from awlp import codec, logic_indexed_wire, logic_wire
from awlp.logic import Language
from awlp.logic_dialogue import (
    ASK_INDEXED, DEFINE, DEFINITION_REF, DEFINITIONS_FIELD, ID_MASK, INDEXED_DEFINITIONS_FIELD, SESSION,
    Initiator, Responder, expand_calls, index_calls,
)
from awlp.logic_exchange import DOMAIN_ACTION, DOMAIN_FIELD, answer, domain_fingerprint
from awlp.logic_syntax import question
from awlp.lexicon import Lexicon


WORDS = Lexicon({"schema": 1, "name": "places", "revision": 1, "words": {
    "closed": {"roles": ["place"], "aliases": ["关闭"], "meaning": "The place is closed."},
    "authorized": {"roles": ["place"], "aliases": [], "meaning": "Entry is authorized."},
    "located": {"roles": ["item", "place"], "aliases": [], "meaning": "The item is at this place."},
}})
DOMAINS = {"places": ["lab", "hall"], "items": ["sample"]}
DEFINITIONS = [
    {"name": "可进入", "params": ["?p"], "body": ["and", ["authorized", "?p"], ["not", ["closed", "?p"]]]},
    {"name": "可交接", "params": ["?p"], "body": ["and", ["可进入", "?p"],
                                                ["exists", {"?x": "items"}, ["located", "?x", "?p"]]]},
]


def knowledge(*literals):
    return Language({"domains": DOMAINS, "facts": [{"id": f"f{i}", "literal": literal}
                    for i, literal in enumerate(literals, 1)]}, lexicon=WORDS)


class DefinitionTests(unittest.TestCase):
    def test_definitions_are_composable_and_preserve_four_valued_evidence(self):
        common = (["authorized", "lab"], ["located", "sample", "lab"])
        closed = ["closed", "lab"]
        for state, observations, evidence in (
            ("true", (["not", closed],), {"support": ["f1", "f2", "f3"]}),
            ("false", (closed,), {"refute": ["f3"]}),
            ("both", (closed, ["not", closed]), {"support": ["f1", "f2", "f4"], "refute": ["f3"]}),
            ("unknown", (), {"need": [["closed", "lab"]]}),
        ):
            with self.subTest(state=state):
                peer = knowledge(*common, *observations)
                result = peer.query(["可交接", "lab"], definitions=DEFINITIONS)
                self.assertEqual(result, {"state": state, **evidence})
                with self.assertRaisesRegex(ValueError, "unknown predicate"):
                    peer.query(["可交接", "lab"])

    def test_definition_parameter_does_not_capture_a_callers_variable(self):
        peer = knowledge(["authorized", "lab"], ["located", "sample", "lab"], ["not", ["closed", "lab"]])
        rows = peer.query(["可交接", "?x"], variables={"?x": "places"}, definitions=DEFINITIONS)["rows"]
        self.assertEqual({row["bind"]["?x"]: row["state"] for row in rows}, {"lab": "true", "hall": "unknown"})

    def test_invalid_declarations_and_facts_cannot_override_the_receiver(self):
        peer = knowledge()
        for name in ("closed", "关闭", "or", "class"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "conflicts|invalid name"):
                peer.query(["closed", "lab"], definitions=[{"name": name, "params": [], "body": ["and"]}])
        for definitions in ([DEFINITIONS[1], DEFINITIONS[0]], [DEFINITIONS[0], DEFINITIONS[0]],
                            [{"name": "loop", "params": [], "body": ["loop"]}],
                            [{"name": "free_term", "params": [], "body": ["closed", "?p"]}]):
            with self.subTest(definitions=definitions), self.assertRaises(ValueError):
                peer.query(["closed", "lab"], definitions=definitions)
        with self.assertRaisesRegex(ValueError, "cannot assert a defined word"):
            peer.query(["可进入", "lab"], definitions=DEFINITIONS, premises=[["可进入", "lab"]])

    def test_definition_domains_and_compact_frames_are_verified(self):
        message = question("可交接(lab)", 214, lexicon=WORDS, definitions=DEFINITIONS)
        fields = message["fields"]
        fields.update(action=DOMAIN_ACTION, **{DOMAIN_FIELD: domain_fingerprint(fields["value"], DOMAINS)})
        canonical = codec.encode(message)
        for dense in (False, True):
            encoded = logic_wire.encode(message, canonical, dense_words=dense)
            self.assertEqual(codec.encode(logic_wire.decode(encoded, dense_words=dense)), canonical)
            with self.assertRaisesRegex(ValueError, "CRC"):
                logic_wire.decode(encoded[:-1] + bytes((encoded[-1] ^ 1,)), dense_words=dense)
        self.assertEqual(domain_fingerprint(fields["value"], DOMAINS),
                         domain_fingerprint({"ask": ["exists", {"?p": "items"}, ["and"]]}, DOMAINS))
        mismatch = Language({"domains": {"items": ["folder"]}}, lexicon=WORDS)
        self.assertEqual(answer(message, mismatch)["fields"]["detail"], "domain-mismatch")

    def test_dialogue_can_supply_an_underlying_fact_and_declines_undeclared_domains(self):
        peer = Responder(knowledge(["located", "sample", "lab"], ["not", ["closed", "lab"]]))
        client = Initiator(WORDS, "feline", domains=DOMAINS, compact_turns=True)
        client.receive(peer.receive(client.hello()))
        dialogue = client.ask({"ask": ["可交接", "lab"], "define": DEFINITIONS})
        canonical = codec.encode(dialogue)
        native = logic_wire.encode(dialogue, canonical, dense_words=True, compact_turns=True)
        self.assertEqual(codec.encode(logic_wire.decode(native, dense_words=True)), canonical)
        first = client.receive(peer.receive(dialogue))
        self.assertEqual(first["fields"]["value"]["need"], [["authorized", "lab"]])
        reply = client.receive(peer.receive(client.supply([["authorized", "lab"]])))
        self.assertEqual(reply["fields"]["state"], "true")
        new_peer = Responder(knowledge())
        restricted = Initiator(WORDS, "feline", domains={"places": DOMAINS["places"]})
        restricted.receive(new_peer.receive(restricted.hello()))
        with self.assertRaisesRegex(ValueError, "domain-not-negotiated"):
            restricted.ask({"ask": ["可交接", "lab"], "define": DEFINITIONS})


class DialogueDefinitionTests(unittest.TestCase):
    def setUp(self):
        self.peer = Responder(knowledge(["located", "sample", "lab"], ["not", ["closed", "lab"]]))
        self.client = Initiator(WORDS, "feline", domains=DOMAINS,
                                definitions=True, compact_open=True, compact_turns=True)
        hello = self.client.hello()
        ready = self.peer.receive(hello)
        for packet in (hello, ready):
            wire = codec.encode(packet)
            native = logic_wire.encode(packet, wire, compact_open=True)
            self.assertEqual(codec.encode(logic_wire.decode(native)), wire)
        self.assertEqual(self.client.receive(ready)["fields"][DEFINITIONS_FIELD], 1)

    def check_wire(self, message):
        for relative in (False, True):
            with self.subTest(relative=relative):
                wire = codec.encode(message)
                native = logic_wire.encode(message, wire, dense_words=True, compact_turns=relative)
                self.assertIsNotNone(native)
                self.assertEqual(codec.encode(logic_wire.decode(native, dense_words=True)), wire)
                corrupt = native[:-1] + bytes((native[-1] ^ 1,))
                with self.assertRaisesRegex(ValueError, "CRC"):
                    logic_wire.decode(corrupt, dense_words=True)

    def test_reuses_verified_definition_and_keeps_evidence_local_to_each_question(self):
        with self.assertRaisesRegex(ValueError, "no confirmed"):
            self.client.ask_defined({"ask": ["可交接", "lab"]})
        declare = self.client.define(DEFINITIONS)
        confirmed = self.peer.receive(declare)
        for frame in (declare, confirmed):
            self.check_wire(frame)
        forged = deepcopy(confirmed)
        forged["fields"]["value"] = "0" * 32
        with self.assertRaisesRegex(ValueError, "unexpected definition confirmation"):
            self.client.receive(forged)
        self.assertEqual(self.peer.receive(declare), confirmed)
        self.client.receive(confirmed)
        first = self.client.ask_defined({"ask": ["可交接", "lab"]})
        self.assertEqual(first["fields"][DEFINITION_REF], confirmed["id"])
        self.assertNotIn("define", first["fields"]["value"])
        self.check_wire(first)
        missing = self.client.receive(self.peer.receive(first))
        self.assertEqual(missing["fields"]["value"]["need"], [["authorized", "lab"]])
        proven = self.client.receive(self.peer.receive(self.client.supply([["authorized", "lab"]])))
        self.assertEqual(proven["fields"]["value"], {"state": "true", "support": ["f1", "f2", "premise:0"]})
        second = self.client.ask_defined({"ask": ["可进入", "lab"]})
        self.check_wire(second)
        self.assertEqual(second["fields"][DEFINITION_REF], confirmed["id"])
        self.assertEqual(self.client.receive(self.peer.receive(second))["fields"]["state"], "unknown")
        self.assertEqual(self.peer.receive(first), missing)
        ordinary = self.client.ask({"ask": ["可进入", "lab"]})
        self.assertIn("unknown predicate", self.client.receive(self.peer.receive(ordinary))["fields"]["detail"])

    def test_replacement_rejects_stale_reference_and_retains_catalog_on_invalid_request(self):
        first = self.client.define(DEFINITIONS)
        old_confirm = self.client.receive(self.peer.receive(first))
        malformed = self.client.define([DEFINITIONS[1], DEFINITIONS[0]])
        self.assertEqual(self.client.receive(self.peer.receive(malformed))["kind"], "error")
        ask = self.client.ask_defined({"ask": ["可交接", "lab"]})
        self.assertEqual(ask["fields"][DEFINITION_REF], old_confirm["id"])
        self.assertEqual(self.client.receive(self.peer.receive(ask))["fields"]["state"], "unknown")
        changed = [{**DEFINITIONS[0], "body": ["closed", "?p"]}, DEFINITIONS[1]]
        new = self.client.receive(self.peer.receive(self.client.define(changed)))
        self.assertNotEqual(new["fields"]["value"], old_confirm["fields"]["value"])
        self.assertEqual(self.peer.receive(first), old_confirm)
        question = {"ask": ["可交接", "lab"]}
        request = self.client.ask_defined(question)
        stale = deepcopy(request)
        stale["fields"][DEFINITION_REF] = old_confirm["id"]
        self.assertEqual(self.peer.receive(stale)["fields"]["detail"], "definition-reference-mismatch")
        self.assertEqual(self.client.receive(self.peer.receive(request))["fields"]["state"], "false")

    def test_negotiation_and_domain_scope_are_required_on_both_sides(self):
        peer = Responder(knowledge())
        scoped = Initiator(WORDS, "feline", domains={"places": DOMAINS["places"]}, definitions=True)
        scoped.receive(peer.receive(scoped.hello()))
        with self.assertRaisesRegex(ValueError, "domain-not-negotiated"):
            scoped.define(DEFINITIONS)
        request = scoped.define(DEFINITIONS[:1])
        request["fields"]["value"] = DEFINITIONS
        self.assertEqual(peer.receive(request)["fields"]["detail"], "domain-not-negotiated")
        peer = Responder(knowledge())
        older = Initiator(WORDS, "feline")
        older.receive(peer.receive(older.hello()))
        with self.assertRaisesRegex(ValueError, "definitions-not-negotiated"):
            older.define(DEFINITIONS[:1])
        forged = older.ask({"ask": ["closed", "lab"]})
        forged["fields"].update(action=DEFINE, value=DEFINITIONS[:1])
        self.assertEqual(peer.receive(forged)["fields"]["detail"], "definitions-not-negotiated")


class IndexedDefinitionTests(unittest.TestCase):
    def test_public_formula_and_index_restore_the_same_proof(self):
        private = knowledge(["authorized", "lab"], ["located", "sample", "lab"], ["not", ["closed", "lab"]])
        peer = Responder(private)
        client = Initiator(WORDS, "feline", domains=DOMAINS, indexed_definitions=True, compact_turns=True, compact_open=True)
        opening = client.hello()
        ready = peer.receive(opening)
        for packet in (opening, ready):
            frame = codec.encode(packet)
            body = logic_wire.encode(packet, frame, compact_open=True)
            self.assertEqual(logic_wire.decode(body), packet)
        self.assertEqual(client.receive(ready)["fields"][INDEXED_DEFINITIONS_FIELD], 1)
        registered = client.receive(peer.receive(client.define(DEFINITIONS)))
        question = {"ask": ["and", ["可进入", "lab"], ["可交接", "lab"]]}
        packet = client.ask_defined(question)
        fields = packet["fields"]
        self.assertEqual(fields["action"], ASK_INDEXED)
        self.assertEqual(fields[DEFINITION_REF], registered["id"])
        self.assertEqual(fields["value"]["ask"], ["and", ["$def", 0, "lab"], ["$def", 1, "lab"]])
        frame = codec.encode(packet)
        compact = logic_wire.encode(packet, frame, dense_words=True, compact_turns=True)
        self.assertEqual(compact[0], logic_indexed_wire.MARKER)
        self.assertEqual(codec.encode(logic_wire.decode(compact, dense_words=True)), frame)
        for damaged in (compact[:1] + b"\x04" + compact[2:],
                        compact[:-5] + b"\xff" + compact[-4:],
                        compact[:-4] + b"\0" + compact[-4:],
                        compact[:-1] + bytes((compact[-1] ^ 1,))):
            with self.assertRaises(ValueError):
                logic_wire.decode(damaged, dense_words=True)
        invalid = deepcopy(packet)
        invalid["fields"]["value"]["ask"] = ["$def", 2, "lab"]
        self.assertEqual(peer.receive(invalid)["fields"]["detail"], "invalid-definition-slot")
        received = client.receive(peer.receive(logic_wire.decode(compact, dense_words=True)))
        self.assertEqual(received["fields"]["value"], private.query(question["ask"], definitions=DEFINITIONS))

        quantified = {"ask": ["exists", {"?p": "places"}, ["可交接", "?p"]]}
        packet = client.ask_defined(quantified)
        frame = codec.encode(packet)
        fallback = logic_wire.encode(packet, frame, dense_words=True, compact_turns=True)
        self.assertNotEqual(fallback[0], logic_indexed_wire.MARKER)
        self.assertEqual(codec.encode(logic_wire.decode(fallback, dense_words=True)), frame)
        reply = client.receive(peer.receive(logic_wire.decode(fallback, dense_words=True)))
        self.assertEqual(reply["fields"]["value"], private.query(quantified["ask"], definitions=DEFINITIONS))

    def test_slots_never_rewrite_arithmetic_and_header_ids_wrap(self):
        names = ("add", "可进入")
        formula = ["and", ["eq", ["add", 2, 3], 5], ["可进入", "lab"]]
        coded = index_calls(formula, names)
        self.assertEqual(coded, ["and", ["eq", ["add", 2, 3], 5], ["$def", 1, "lab"]])
        self.assertEqual(expand_calls(coded, names), formula)

        session = ID_MASK - 4
        message = {"version": 1, "id": (session + 10) & ID_MASK, "kind": "request", "fields": {
            SESSION: session, "context": (session + 7) & ID_MASK, DEFINITION_REF: (session + 3) & ID_MASK,
            "action": ASK_INDEXED, "value": {"ask": ["iff", ["$def", 3, -9], ["not", ["closed", "east_lab"]]]},
        }}
        payload = logic_wire.encode(message, codec.encode(message), dense_words=True, compact_turns=True)
        self.assertEqual(payload[:2], bytes((logic_indexed_wire.MARKER, 3)))
        self.assertEqual(logic_wire.decode(payload, dense_words=True), message)

    def test_peer_only_accepts_explicitly_negotiated_indexing(self):
        peer = Responder(knowledge())
        client = Initiator(WORDS, "feline", domains=DOMAINS, definitions=True)
        client.receive(peer.receive(client.hello()))
        client.receive(peer.receive(client.define(DEFINITIONS)))
        normal = client.ask_defined({"ask": ["可进入", "lab"]})
        forged = deepcopy(normal)
        forged["fields"].update(action=ASK_INDEXED, value={"ask": ["$def", 0, "lab"]})
        self.assertEqual(peer.receive(forged)["fields"]["detail"], "indexed-definitions-not-negotiated")
        self.assertEqual(client.receive(peer.receive(normal))["fields"]["state"], "unknown")
