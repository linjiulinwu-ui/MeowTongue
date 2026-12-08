from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import msgspec

from awlp import codec, logic_wire
from awlp.lexicon import FIELD, Lexicon
from awlp.logic import Language
from awlp.logic_dialogue import (
    BINDINGS_DELTA, COMPACT_OPEN_FIELD, COMPACT_TURN_FIELD, DOMAIN_NAMES, ID_MASK, REVISE, REVISION_FIELD,
    Initiator, Responder,
    SESSION, apply_binding_delta, needed_atoms, serve,
)
from awlp.logic_exchange import DOMAIN_FIELD

WORD_FILE = Path(__file__).resolve().parents[1] / "examples/logic/everyday-lexicon.json"


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.words = Lexicon.read(WORD_FILE)
        self.client = Initiator(self.words, "A")
        self.peer = Responder(Language({}, lexicon=self.words))

    def exchange(self, packet):
        reply = self.peer.receive(packet)
        for message in (packet, reply):
            frame = codec.encode(message)
            compact = logic_wire.encode(message, frame, sense_ids=True)
            self.assertIsNotNone(compact)
            self.assertEqual(logic_wire.decode(compact, sense_ids=True), message)
        return self.client.receive(reply)

    def test_followup_keeps_question_and_limits_scope_of_premise(self):
        self.assertEqual(self.exchange(self.client.hello())["fields"][FIELD], self.words.fingerprint)
        initial = self.client.ask({"ask": ["authorized", "lab"]})
        self.assertEqual(needed_atoms(self.exchange(initial)), {("authorized", "lab")})
        supplied = self.client.supply([["authorized", "lab"]])
        result = self.exchange(supplied)
        self.assertEqual(result["fields"]["value"], {"state": "true", "support": ["premise:0"]})
        self.assertEqual(self.peer.receive(supplied), result)
        new = self.client.ask({"ask": ["authorized", "lab"]})
        self.assertEqual(self.exchange(new)["fields"]["state"], "unknown")
        closing = self.client.close()
        closed = self.exchange(closing)
        self.assertEqual(closed["fields"]["state"], "closed")
        self.assertEqual(self.peer.receive(closing), closed)
        with self.assertRaisesRegex(ValueError, "no open dialogue"):
            self.client.ask({"ask": ["authorized", "lab"]})

    def test_stale_wrong_session_and_duplicate_id_cannot_advance_dialogue(self):
        self.exchange(self.client.hello())
        first = self.client.ask({"ask": ["authorized", "lab"]})
        unknown = self.exchange(first)
        follow_up = self.client.supply([["not", ["authorized", "lab"]]])
        for key, wrong, code in (
            ("context", first["id"], "stale-context"),
            (SESSION, self.client.session ^ 1, "wrong-dialogue"),
        ):
            malformed = deepcopy(follow_up)
            malformed["fields"][key] = wrong
            self.assertEqual(self.peer.receive(malformed)["fields"]["detail"], code)
        wrong_id = {**follow_up, "id": first["id"]}
        self.assertEqual(self.peer.receive(wrong_id)["fields"]["detail"], "id-conflict")
        unrequested = deepcopy(follow_up)
        unrequested["fields"]["value"] = [["closed", "lab"]]
        self.assertEqual(self.peer.receive(unrequested)["fields"]["detail"], "unrequested-premise")
        self.assertEqual(self.peer.receive(first), unknown)
        self.assertEqual(self.exchange(follow_up)["fields"]["state"], "false")

    def test_mismatched_vocabulary_and_fabricated_confirmation(self):
        manifest = json.loads(WORD_FILE.read_text(encoding="utf-8"))
        manifest["revision"] += 1
        alternate = Initiator(Lexicon(manifest), "B")
        rejection = alternate.receive(self.peer.receive(alternate.hello()))
        self.assertEqual(rejection["fields"]["detail"], "lexicon-mismatch")
        self.assertIsNone(self.peer.session)
        hello = self.client.hello()
        confirmed = self.peer.receive(hello)
        invalid = deepcopy(confirmed)
        invalid["fields"][FIELD] = "0" * 32
        with self.assertRaisesRegex(ValueError, "lexicon confirmation"):
            self.client.receive(invalid)
        self.assertEqual(self.client.receive(self.peer.receive(hello)), confirmed)

    def test_recoverable_output_failure_can_retry_the_same_wav(self):
        packet = self.client.hello()
        jobs = StringIO('{"input":"A.wav","output":"B.wav"}\n{"input":"A.wav","output":"B.wav"}\n')
        status = StringIO()
        captured = []

        def write(reply, path):
            captured.append(reply)
            if len(captured) == 1:
                raise OSError("output temporarily unavailable")

        serve(self.peer.knowledge, jobs, status, lambda path: packet, write)
        self.assertEqual([json.loads(line)["ok"] for line in status.getvalue().splitlines()], [False, True])
        self.assertEqual(captured[0], captured[1])

    def test_scoped_handshake_and_multiple_questions(self):
        self.client = Initiator(self.words, "A", domains={"places": ["hub", "lab"]})
        self.peer = Responder(Language({"domains": {"places": ["lab", "hub"], "unused": ["x"]},
                                       "facts": [{"id": "f1", "literal": ["closed", "lab"]}]},
                                       lexicon=self.words))
        hello = self.client.hello()
        received = self.peer.receive(hello)
        forged = deepcopy(received)
        forged["fields"][DOMAIN_FIELD] = "0" * 32
        with self.assertRaisesRegex(ValueError, "domain confirmation"):
            self.client.receive(forged)
        ready = self.exchange(hello)
        self.assertEqual(ready["fields"][DOMAIN_NAMES], ["places"])
        self.assertEqual(ready["fields"][DOMAIN_FIELD], hello["fields"][DOMAIN_FIELD])
        query = {"ask": ["closed", "?room"], "bind": {"?room": "places"}}
        closed = self.exchange(self.client.ask(query))
        self.assertEqual({row["bind"]["?room"]: row["state"] for row in closed["fields"]["value"]["rows"]},
                         {"lab": "true", "hub": "unknown"})
        self.assertEqual(self.exchange(self.client.ask({"ask": ["exists", {"?r": "places"}, ["closed", "?r"]]}))
                         ["fields"]["state"], "true")

    def test_wrong_scope_at_open_and_after_a_successful_turn(self):
        domains = {"places": ["hub", "lab"]}
        self.client = Initiator(self.words, "A", domains=domains)
        self.peer = Responder(Language({"domains": {"places": ["hub"]}}, lexicon=self.words))
        declined = self.client.receive(self.peer.receive(self.client.hello()))
        self.assertEqual(declined["fields"]["detail"], "domain-mismatch")
        self.assertIsNone(self.peer.session)
        self.peer.knowledge.domains["places"] = domains["places"].copy()
        self.exchange(self.client.hello())
        request = self.client.ask({"ask": ["closed", "hub"]})
        reply = self.exchange(request)
        self.peer.knowledge.domains["places"].append("hall")
        self.assertEqual(self.peer.receive(request)["fields"]["detail"], "domain-mismatch")
        follow_up = self.client.supply([["not", ["closed", "hub"]]])
        self.assertEqual(follow_up["fields"]["context"], reply["id"])
        self.assertEqual(self.client.receive(self.peer.receive(follow_up))["fields"]["detail"], "domain-mismatch")
        self.assertEqual(self.exchange(self.client.close())["fields"]["state"], "closed")

    def test_undeclared_domains_are_rejected_on_both_endpoints(self):
        self.client = Initiator(self.words, "A", domains={"places": ["hub"]})
        self.peer = Responder(Language({"domains": {"places": ["hub"], "private": ["lab"]}}, lexicon=self.words))
        self.exchange(self.client.hello())
        private = {"ask": ["exists", {"?r": "private"}, ["closed", "?r"]]}
        with self.assertRaisesRegex(ValueError, "domain-not-negotiated"):
            self.client.ask(private)
        valid = self.client.ask({"ask": ["closed", "?r"], "bind": {"?r": "places"}})
        tampered = deepcopy(valid)
        tampered["fields"]["value"] = private
        self.assertEqual(self.peer.receive(tampered)["fields"]["detail"], "domain-not-negotiated")
        self.assertEqual(self.exchange(valid)["fields"]["state"], "bindings")

    def test_binding_deltas_chain_and_preserve_retry_identity(self):
        domains = {"places": ["hub", "lab", "east_lab", "junction"]}
        self.client = Initiator(self.words, "A", domains=domains)
        self.peer = Responder(Language({"domains": domains,
                                       "facts": [{"id": "f1", "literal": ["located", "sample", "lab"]}]},
                                       lexicon=self.words))
        self.exchange(self.client.hello())
        query = {"ask": ["and", ["located", "sample", "?x"], ["not", ["closed", "?x"]]],
                 "bind": {"?x": "places"}}
        before = self.exchange(self.client.ask(query))
        request = self.client.supply([["not", ["closed", "lab"]]], delta=True)
        update = self.peer.receive(request)
        self.assertEqual(update["fields"]["state"], BINDINGS_DELTA)
        self.assertEqual(update["fields"]["value"]["base"], before["id"])
        self.assertEqual(len(update["fields"]["value"]["rows"]), 1)
        for message in (request, update):
            native = logic_wire.encode(message, codec.encode(message), dense_words=True)
            self.assertEqual(logic_wire.decode(native, dense_words=True), message)
        for key, value, error in (("base", before["id"] ^ 1, "unmatched"),
                                  ("crc32", "z" * 8, "CRC"),
                                  ("rows", update["fields"]["value"]["rows"] * 2, "row")):
            tampered = deepcopy(update)
            tampered["fields"]["value"][key] = value
            with self.assertRaisesRegex(ValueError, error):
                self.client.receive(tampered)
        full = self.client.receive(update)
        self.assertEqual(full, apply_binding_delta(before, update))
        self.assertEqual(codec.encode(self.peer.receive(request)), codec.encode(update))
        next_request = self.client.supply([["located", "sample", "hub"], ["not", ["closed", "hub"]]], delta=True)
        next_delta = self.peer.receive(next_request)
        self.assertEqual(next_delta["fields"]["value"]["base"], full["id"])
        chained = self.client.receive(next_delta)
        confirmed = {row["bind"]["?x"] for row in chained["fields"]["value"]["rows"] if row["state"] == "true"}
        self.assertEqual(confirmed, {"hub", "lab"})

    def test_delta_request_falls_back_to_a_full_scalar_answer(self):
        self.exchange(self.client.hello())
        self.exchange(self.client.ask({"ask": ["authorized", "lab"]}))
        reply = self.exchange(self.client.supply([["authorized", "lab"]], delta=True))
        self.assertEqual(reply["fields"]["value"], {"state": "true", "support": ["premise:0"]})

    def test_retraction_and_reversal_are_exact_replayable_and_question_scoped(self):
        self.client = Initiator(self.words, "A", revision=True)
        hello = self.client.hello()
        self.assertEqual(hello["fields"][REVISION_FIELD], 1)
        self.assertIsNone(logic_wire.encode(hello, codec.encode(hello)))
        ready = self.peer.receive(hello)
        native = logic_wire.encode(ready, codec.encode(ready), dense_words=True)
        self.assertEqual(logic_wire.decode(native, dense_words=True), ready)
        self.client.receive(ready)
        self.assertTrue(self.client.can_revise)
        atom = ["authorized", "lab"]
        query = {"ask": atom}
        self.assertEqual(self.exchange(self.client.ask(query))["fields"]["state"], "unknown")
        positive = self.exchange(self.client.supply([atom]))
        correction = self.client.revise([atom], add=[["not", atom]])
        self.assertEqual(correction["fields"]["context"], positive["id"])
        negative = self.exchange(correction)
        self.assertEqual(negative["fields"]["value"], {"state": "false", "refute": ["premise:0"]})
        self.assertEqual(codec.encode(self.peer.receive(correction)), codec.encode(negative))
        fresh = deepcopy(correction)
        fresh["id"] ^= 1 << 31
        self.assertEqual(self.peer.receive(fresh)["fields"]["detail"], "stale-context")
        unknown = self.exchange(self.client.revise([["not", atom]]))
        self.assertEqual(needed_atoms(unknown), {tuple(atom)})
        self.exchange(self.client.supply([atom]))
        self.assertEqual(self.exchange(self.client.ask(query))["fields"]["state"], "unknown")

    def test_failed_revision_does_not_remove_any_evidence_or_edit_private_facts(self):
        domains = {"places": ["lab"]}
        self.client = Initiator(self.words, "A", domains=domains, revision=True)
        private = ["closed", "lab"]
        atom = ["authorized", "lab"]
        self.peer = Responder(Language({"domains": domains,
                                       "facts": [{"id": "sensor", "literal": private}]}, lexicon=self.words))
        ready = self.peer.receive(self.client.hello())
        self.assertEqual(logic_wire.decode(logic_wire.encode(ready, codec.encode(ready))), ready)
        self.client.receive(ready)
        self.exchange(self.client.ask({"ask": ["and", atom, private], "with": [atom]}))
        with self.assertRaisesRegex(ValueError, "reverse"):
            self.client.revise([atom], add=[["not", private]])
        invalid = self.client.revise([atom, private])
        denied = self.client.receive(self.peer.receive(invalid))
        self.assertEqual(denied["fields"]["detail"], "premise-not-active")
        after = self.exchange(self.client.revise([atom]))
        self.assertEqual(needed_atoms(after), {tuple(atom)})
        private_result = self.exchange(self.client.ask({"ask": private}))
        self.assertEqual(private_result["fields"]["value"], {"state": "true", "support": ["sensor"]})

    def test_unconfirmed_revision_never_leaves_the_initiator(self):
        client = Initiator(self.words, "A", revision=True)
        hello = client.hello()
        compatible_hello = deepcopy(hello)
        del compatible_hello["fields"][REVISION_FIELD]
        ready = self.peer.receive(compatible_hello)
        invalid = deepcopy(ready)
        invalid["fields"][REVISION_FIELD] = True
        with self.assertRaisesRegex(ValueError, "revision confirmation"):
            client.receive(invalid)
        client.receive(ready)
        self.assertFalse(client.can_revise)
        with self.assertRaisesRegex(ValueError, "revision-not-negotiated"):
            client.revise([["authorized", "lab"]])
        request = client.ask({"ask": ["authorized", "lab"]})
        forged = deepcopy(request)
        forged["fields"].update(action=REVISE, value={"remove": [["authorized", "lab"]], "add": []})
        self.assertEqual(self.peer.receive(forged)["fields"]["detail"], "revision-not-negotiated")
        self.assertEqual(client.receive(self.peer.receive(request))["fields"]["state"], "unknown")

    def test_compact_turns_wrap_and_keep_the_last_successful_context_after_an_error(self):
        client = Initiator(self.words, "A", revision=True, compact_turns=True)
        with patch("awlp.logic_dialogue.secrets.randbits", return_value=ID_MASK - 1):
            hello = client.hello()
        self.assertIsNone(logic_wire.encode(hello, codec.encode(hello)))
        ready = self.peer.receive(hello)
        self.assertEqual(ready["id"], ID_MASK)
        self.assertEqual(ready["fields"][COMPACT_TURN_FIELD], 1)
        self.assertEqual(ready["fields"][REVISION_FIELD], 1)
        ready_payload = logic_wire.encode(ready, codec.encode(ready))
        self.assertEqual(logic_wire.decode(ready_payload), ready)
        client.receive(ready)
        initial = client.ask({"ask": ["authorized", "lab"]})
        self.assertEqual(initial["id"], 0)
        self.assertEqual(initial["fields"]["context"], ID_MASK)
        reply = client.receive(self.peer.receive(initial))
        self.assertEqual(reply["id"], 1)
        invalid = client.ask({"ask": ["missing", "lab"]})
        self.assertEqual(client.receive(self.peer.receive(invalid))["kind"], "error")
        correction = client.supply([["authorized", "lab"]])
        self.assertEqual(correction["id"], 4)
        self.assertEqual(correction["fields"]["context"], 1)
        for message, token in ((initial, logic_wire.TURN_ADJACENT_TOKEN + 2),
                               (correction, logic_wire.TURN_OFFSET_TOKEN + 3)):
            canonical = codec.encode(message)
            payload = logic_wire.encode(message, canonical, dense_words=True, compact_turns=True)
            self.assertEqual(msgspec.msgpack.decode(payload[:-4])[1], token)
            self.assertEqual(codec.encode(logic_wire.decode(payload, dense_words=True)), canonical)
            invalid_crc = payload[:-1] + bytes((payload[-1] ^ 1,))
            with self.assertRaisesRegex(ValueError, "CRC"):
                logic_wire.decode(invalid_crc, dense_words=True)
        self.assertEqual(client.receive(self.peer.receive(correction))["id"], 5)
        client._next_offset = 256
        larger = client.close()
        self.assertGreater((larger["id"] - client.session) & ID_MASK, 255)
        self.assertIsNone(logic_wire.encode(larger, codec.encode(larger), compact_turns=True))
        self.assertEqual(client.receive(self.peer.receive(larger))["fields"]["state"], "closed")

    def test_compact_turns_require_an_echo_and_valid_offsets(self):
        client = Initiator(self.words, "A", compact_turns=True)
        hello = client.hello()
        offered = deepcopy(hello)
        del offered["fields"][COMPACT_TURN_FIELD]
        ready = self.peer.receive(offered)
        client.receive(ready)
        self.assertFalse(client.compact_turns)
        self.assertFalse(self.peer.compact_turns)
        token = logic_wire.TURN_OFFSET_TOKEN + 5
        for offset, anchor in ((0, 0), (256, 1), (1, 2), (1, True)):
            payload = msgspec.msgpack.encode([-3, token, 123, offset, anchor]) + b"\0" * 4
            with self.assertRaisesRegex(ValueError, "compact-turn"):
                logic_wire.decode(payload)

    def test_compact_open_uses_public_numbers_only_for_exact_fingerprints(self):
        manifest = json.loads(WORD_FILE.read_text(encoding="utf-8"))
        manifest["revision"] += 1
        custom = Lexicon(manifest)
        cases = ((self.words, None, None, False),
                 (self.words, {"places": list(logic_wire.PUBLIC_DOMAINS["places"])}, 4, True),
                 (custom, {"places": ["lab"]}, ["places"], True))
        for lexicon, domains, scope, advanced in cases:
            with self.subTest(lexicon=lexicon.fingerprint, domains=domains):
                client = Initiator(lexicon, "A", domains=domains, revision=advanced,
                                   compact_turns=advanced, compact_open=True)
                peer = Responder(Language({"domains": domains or {}}, lexicon=lexicon))
                hello = client.hello()
                ready = peer.receive(hello)
                self.assertEqual(ready["fields"][COMPACT_OPEN_FIELD], 1)
                for message, token in ((hello, logic_wire.FAST_OPEN_TOKEN), (ready, logic_wire.FAST_READY_TOKEN)):
                    canonical = codec.encode(message)
                    self.assertIsNone(logic_wire.encode(message, canonical))
                    compressed = logic_wire.encode(message, canonical, compact_open=True)
                    layout = msgspec.msgpack.decode(compressed[:-4])
                    self.assertEqual(layout[1], token)
                    self.assertEqual(layout[3], 3 if advanced else 0)
                    self.assertEqual(layout[5], 0 if lexicon is self.words else bytes.fromhex(custom.fingerprint))
                    if isinstance(scope, list):
                        self.assertEqual(layout[6][0], scope)
                        self.assertEqual(layout[6][1], bytes.fromhex(hello["fields"][DOMAIN_FIELD]))
                    elif scope is not None:
                        self.assertEqual(layout[6], scope)
                    else:
                        self.assertEqual(len(layout), 6)
                    self.assertEqual(codec.encode(logic_wire.decode(compressed)), canonical)
                client.receive(ready)
                self.assertEqual(client.can_revise, advanced)
                self.assertEqual(client.compact_turns, advanced)

    def test_compact_open_rejects_bad_tokens_and_changed_canonical_crc(self):
        body = [-3, logic_wire.FAST_OPEN_TOKEN, 21, 0, "agent", 0, 4]
        for index, malformed in ((3, 1 << len(logic_wire.OPEN_CAPABILITIES)), (3, True),
                                 (5, 2), (6, 0), (6, 16), (6, [[]])):
            values = body.copy()
            values[index] = malformed
            invalid = msgspec.msgpack.encode(values) + b"\0" * 4
            with self.assertRaisesRegex(ValueError, "compact opening|public opening"):
                logic_wire.decode(invalid)
        hello = Initiator(self.words, "agent", compact_open=True).hello()
        correct = logic_wire.encode(hello, codec.encode(hello), compact_open=True)
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(correct[:-1] + bytes((correct[-1] ^ 1,)))
