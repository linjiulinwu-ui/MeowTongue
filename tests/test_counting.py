from contextlib import closing
from itertools import combinations, product
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import msgspec

from awlp import codec, logic_wire
from awlp.action_exchange import Action, Responder as ActionResponder, request
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_dialogue import Initiator, Responder
from awlp.logic_syntax import sentence

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "logic"


class CountingTests(unittest.TestCase):
    def test_matches_explicit_boolean_expansion_for_every_small_evidence_pattern(self):
        states = ((False, False), (True, False), (False, True), (True, True))
        for size in range(5):
            for evidence in product(states, repeat=size):
                assertions = []
                for member, (positive, negative) in enumerate(evidence):
                    if positive:
                        assertions.append({"id": f"yes:{member}", "literal": ["ready", member]})
                    if negative:
                        assertions.append({"id": f"no:{member}", "literal": ["not", ["ready", member]]})
                knowledge = Language({"domains": {"items": list(range(size))}, "predicates": {"ready": 1},
                                      "facts": assertions})
                atoms = [["ready", item] for item in range(size)]
                expansions = [["or", *(["and", *group] for group in combinations(atoms, count))]
                              for count in range(size + 3)]
                for count in range(size + 2):
                    lower, upper = expansions[count], ["not", expansions[count + 1]]
                    for op, explicit in (("count.atleast", lower), ("count.atmost", upper),
                                         ("count.exactly", ["and", lower, upper])):
                        counted = [op, count, {"?item": "items"}, ["ready", "?item"]]
                        self.assertEqual(knowledge.query(counted)["state"], knowledge.query(explicit)["state"],
                                         (size, evidence, count, op))

    def test_count_can_drive_rules_with_provenance(self):
        domain = {"rooms": ["a", "b", "c"]}
        facts = [{"id": "a-ready", "literal": ["ready", "a"]},
                 {"id": "b-ready", "literal": ["ready", "b"]}]
        form = sentence("atleast(2, room, rooms, ready(room))")
        rules = [{"id": "quorum", "vars": {}, "if": form, "then": ["can_start"]}]
        knowledge = Language({"domains": domain, "predicates": {"ready": 1, "can_start": 0},
                              "facts": facts, "rules": rules})
        self.assertEqual(knowledge.query(["can_start"]), {"state": "true", "support": ["a-ready", "b-ready", "quorum"]})
        self.assertEqual(knowledge.query(sentence("atmost(1, room, rooms, ready(room))")),
                         {"state": "false", "refute": ["a-ready", "b-ready"]})
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            sentence("exactly(-2, room, rooms, ready(room))")
        with self.assertRaisesRegex(ValueError, "one variable"):
            knowledge.query(["count.atleast", 1, {"?x": "rooms", "?y": "rooms"}, ["ready", "?x"]])
        self.assertEqual(sentence("atleast(a, b, c, -4)"), ["atleast", "a", "b", "c", -4])

    def test_bilingual_counts_keep_thresholds_roles_and_exact_wire_semantics(self):
        public = IntentLanguage.read(Lexicon.read(EXAMPLES / "counting-lexicon.json"),
                                    EXAMPLES / "counting-vocabulary.json")
        pairs = (("至少两间房安静且空闲吗？", "At least two rooms are quiet and free?", "count.atleast", 2),
                 ("恰好一台设备就绪吗？", "Exactly one device is ready?", "count.exactly", 1),
                 ("不超过二十一台设备就绪吗？", "At most twenty-one devices are ready?", "count.atmost", 21),
                 ("最多 ０ 台设备就绪吗？", "At most zero devices are ready?", "count.atmost", 0))
        for zh, en, op, count in pairs:
            with self.subTest(zh=zh, en=en):
                packet = public.packet(public.propose(zh), 52)
                self.assertEqual(packet, public.packet(public.propose(en), 52))
                self.assertEqual(packet["fields"]["value"]["ask"][:2], [op, count])
                wire = logic_wire.encode(packet, codec.encode(packet))
                self.assertEqual(logic_wire.decode(wire), packet)
        compound = public.propose("如果至少两间房安静且空闲，那么平板就绪吗？")
        built = public.packet(compound, 52)["fields"]["value"]["ask"]
        self.assertEqual(built, ["implies", public.packet(public.propose(pairs[0][0]), 52)["fields"]["value"]["ask"],
                                 ["ready", "tablet"]])
        self.assertEqual(public.propose("很多台设备就绪吗？")["status"], "clarify")
        raw = json.loads((EXAMPLES / "counting-vocabulary.json").read_text(encoding="utf-8"))
        raw["count_forms"][0]["body"] = "ready(room)"
        with self.assertRaisesRegex(ValueError, "member of devices"):
            IntentLanguage(public.lexicon, raw)

    def test_dialogue_asks_for_needed_evidence_and_updates_a_count(self):
        lexicon = Lexicon.read(EXAMPLES / "counting-lexicon.json")
        knowledge = Language({"domains": {"rooms": ["studio", "lounge"]},
                              "facts": [{"id": "meter", "literal": ["quiet", "studio"]}]}, lexicon=lexicon)
        initiator, responder = Initiator(lexicon, "A"), Responder(knowledge)
        initiator.receive(responder.receive(initiator.hello()))
        query = {"ask": sentence("exactly(2, room, rooms, quiet(room))")}
        first = initiator.receive(responder.receive(initiator.ask(query)))
        self.assertEqual(first["fields"]["value"], {"state": "unknown", "need": [["quiet", "lounge"]]})
        second = initiator.receive(responder.receive(initiator.supply([["quiet", "lounge"]])))
        self.assertEqual(second["fields"]["value"], {"state": "true", "support": ["meter", "premise:0"]})

    def test_count_tokens_do_not_reassign_existing_numeric_literal_heads(self):
        original = {"version": 1, "id": 40, "kind": "request", "fields": {"action": "logic.ask/1", "value": {
            "ask": [15, 2, {"?r": "rooms"}, ["ready", "?r"]],
        }}}
        wire = logic_wire.encode(original, codec.encode(original))
        self.assertEqual(msgspec.msgpack.decode(wire[:-4])[2][0], 15)
        self.assertEqual(logic_wire.decode(wire), original)
        invalid = msgspec.msgpack.encode([40, None, [msgspec.msgpack.Ext(logic_wire.COUNT_OPERATOR_EXT, b"\x03"),
                                                   2, {"?r": "rooms"}, ["ready", "?r"]]])
        with self.assertRaisesRegex(ValueError, "invalid compact count operator"):
            logic_wire.decode(invalid + wire[-4:])

    def test_action_waits_for_a_locally_verified_count(self):
        condition = sentence("atleast(2, device, devices, ready(device))")
        base = {"domains": {"devices": ["tablet", "speaker"]}, "predicates": {"ready": 1}}
        facts = [{"id": device, "literal": ["ready", device]} for device in base["domains"]["devices"]]

        def start(db, _args, ident):
            db.execute("INSERT INTO started VALUES (?)", (ident,))
            return {"started": ident}

        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory, "actions.db")
            with closing(sqlite3.connect(ledger)) as db, db:
                db.execute("CREATE TABLE started (id INTEGER NOT NULL)")
            catalogue = {"event.start/1": Action({}, lambda _args: condition, start)}
            incomplete = ActionResponder(Language({**base, "facts": facts[:1]}), catalogue, ledger)
            first = incomplete.receive(request("event.start/1", {}, 1))
            self.assertEqual(first["fields"]["value"],
                             {"check": "local", "evidence": {"state": "unknown", "need": [["ready", "speaker"]]}})
            verified = ActionResponder(Language({**base, "facts": facts}), catalogue, ledger)
            self.assertEqual(verified.receive(request("event.start/1", {}, 1)), first)
            self.assertEqual(verified.receive(request("event.start/1", {}, 2))["fields"]["state"], "applied")
            with closing(sqlite3.connect(ledger)) as db:
                self.assertEqual(db.execute("SELECT id FROM started").fetchall(), [(2,)])
