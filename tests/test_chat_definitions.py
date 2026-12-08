import json
from unittest import TestCase

from awlp import codec, logic_session_wire
from awlp.chat_compact import SHARED_PROTOCOL, VERSION_FIELD, Vocabulary
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from awlp.lexicon import FIELD
from awlp.live_chat import model_policy
from awlp.logic import Language
from awlp.logic_exchange import DOMAIN_FIELD, fingerprint_domains
from awlp.open_language import answer, lexicon, packet


class ChatDefinitionsTests(TestCase):
    domains = {"stops": ["gate"]}
    base = {"name": "usable_route", "params": ["?route"],
            "body": ["exists", {"?point": "stops"}, ["connects", "?route", "?point", "meeting"]]}
    derived = {"name": "confirmed_route", "params": ["?route"],
               "body": ["and", ["usable_route", "?route"], ["verified_by", "?route", "survey"]]}

    def shared(self):
        definitions = Definitions()
        for ident, definition in enumerate((self.base, self.derived), 20):
            act = {"act": "define", "define": [definition]}
            packet(act, ident, domains=self.domains, shared_definitions=definitions.required(act))
            definitions.confirm(act)
        return definitions

    def test_earlier_terms_expand_transitively_with_only_relevant_public_domains(self):
        definitions = self.shared()
        act = {"act": "ask", "ask": ["confirmed_route", "ramp"]}
        needed = definitions.required(act)
        self.assertEqual(needed, [self.base, self.derived])
        request = packet(act, 7, domains=self.domains, shared_definitions=needed)
        self.assertEqual(request["fields"][DOMAIN_FIELD], fingerprint_domains(self.domains))
        self.assertNotIn("define", request["fields"]["value"])
        program = Language({"domains": self.domains, "facts": [
            {"id": "map", "literal": ["connects", "ramp", "gate", "meeting"]},
            {"id": "inspection", "literal": ["verified_by", "ramp", "survey"]},
        ]}, lexicon=lexicon())
        reply = answer(request, program, shared_definitions=needed)["fields"]
        self.assertEqual(reply["state"], "true")
        self.assertEqual(reply["value"]["support"], ["inspection", "map"])
        simple = {"act": "ask", "ask": ["wet", "ramp"]}
        self.assertEqual(definitions.required(simple), [])
        self.assertNotIn(DOMAIN_FIELD, packet(simple, 8, domains=self.domains)["fields"])
        with self.assertRaisesRegex(ValueError, "domain"):
            packet(act, 9, shared_definitions=needed)

    def test_no_shadowing_or_installing_inline_terms_as_shared_facts(self):
        definitions = self.shared()
        with self.assertRaisesRegex(ValueError, "already has a definition"):
            definitions.required({"act": "define", "define": [self.base]})
        inline = {"name": "unshared", "params": [], "body": ["wet", "ramp"]}
        act = {"act": "ask", "ask": ["unshared"], "define": [inline]}
        definitions.confirm(act)
        self.assertEqual(definitions.snapshot()["definitions"], [self.base, self.derived])
        with self.assertRaisesRegex(ValueError, "temporary premises"):
            act = {"act": "ask", "ask": ["wet", "ramp"], "with": [["confirmed_route", "ramp"]]}
            packet(act, 17, domains=self.domains, shared_definitions=definitions.required(act))

    def test_open_witness_resolves_shared_body_and_transitive_domains(self):
        definitions = self.shared()
        nested = {"name": "meeting_access", "params": ["?venue"],
                  "body": ["exists.open", "?r", ["located", "?r", "?venue"], ["confirmed_route", "?r"]]}
        declaration = {"act": "define", "define": [nested]}
        dependencies = definitions.required(declaration)
        self.assertEqual(dependencies, [self.base, self.derived])
        packet(declaration, 10, domains=self.domains, shared_definitions=dependencies)
        definitions.confirm(declaration)
        query = {"act": "ask", "ask": ["meeting_access", "hall"]}
        dependencies = definitions.required(query)
        self.assertEqual(dependencies, [self.base, self.derived, nested])
        frame = packet(query, 12, domains=self.domains, shared_definitions=dependencies)
        self.assertEqual(frame["fields"][DOMAIN_FIELD], fingerprint_domains(self.domains))
        world = Language({"domains": self.domains, "facts": [
            {"id": "map", "literal": ["connects", "ramp", "gate", "meeting"]},
            {"id": "inspection", "literal": ["verified_by", "ramp", "survey"]},
            {"id": "place", "literal": ["located", "ramp", "hall"]},
        ]}, lexicon=lexicon())
        reply = answer(frame, world, shared_definitions=dependencies)["fields"]
        self.assertEqual(reply["state"], "true")

    def test_compact_crc_pins_the_acknowledged_catalog(self):
        definitions = self.shared()
        act = {"act": "ask", "ask": ["confirmed_route", "ramp"]}
        request = packet(act, 14, domains=self.domains, context=12, shared_definitions=definitions.required(act))
        request["fields"][CATALOG_FIELD] = definitions.fingerprint
        vocabulary = Vocabulary()
        wrapped = vocabulary.pack(request)
        self.assertNotIn(CATALOG_FIELD, wrapped["fields"])
        self.assertEqual(vocabulary.expand(wrapped, catalog_id=definitions.fingerprint), request)
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            vocabulary.expand(wrapped, catalog_id="0" * 32)

    def test_model_keeps_catalog_after_definition_leaves_recent_history(self):
        definitions = self.shared()
        events = [{"id": ident, "act": "unrelated"} for ident in range(10)]
        events.insert(0, {"id": -1, "act": "define"})

        def model(_, payload):
            context = json.loads(payload)
            self.assertEqual(context["history"], events[-8:])
            self.assertEqual(context["catalog"]["definitions"], [self.base, self.derived])
            return '{"say":{"act":"ask","ask":["confirmed_route","ramp"]}}'

        act = model_policy("Check the route.", self.domains, model=model)(events, definitions.snapshot())
        self.assertEqual(definitions.required(act), [self.base, self.derived])

    def test_v3_opening_and_versioned_ready_round_trip_as_short_frames(self):
        for frame in (
            {"version": 1, "id": 8, "kind": "hello", "fields": {
                "sender": SHARED_PROTOCOL, "versions": [3], "value": 5, FIELD: lexicon().fingerprint}},
            {"version": 1, "id": 9, "kind": "ack", "fields": {
                "context": 8, "state": "ready", "value": 5, FIELD: lexicon().fingerprint, VERSION_FIELD: 3}},
        ):
            raw = logic_session_wire.encode(frame, codec.encode(frame), sense_ids=False)
            self.assertEqual(len(raw), 10)
            self.assertEqual(logic_session_wire.decode(raw, sense_ids=False), frame)

        frame = {"version": 1, "id": 11, "kind": "ack", "fields": {
            "context": 10, "state": "definition-checked", VERSION_FIELD: 3,
            "value": {"act": "define", "definition_digest": "21" * 32}}}
        raw = logic_session_wire.encode(frame, codec.encode(frame), sense_ids=False)
        self.assertEqual(len(raw), 41)
        self.assertEqual(logic_session_wire.decode(raw, sense_ids=False), frame)
