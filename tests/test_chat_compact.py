from base64 import b64decode, b64encode
from unittest import TestCase

from awlp import codec, logic_session_wire
from awlp.chat_compact import PROTOCOL, Vocabulary
from awlp.lexicon import FIELD
from awlp.open_language import lexicon, packet


class ChatCompactTests(TestCase):
    def test_scoped_word_and_definition_references_restore_exact_canonical_bytes(self):
        domains = {"paths": ["courtyard_walk_after_rain"]}
        body = {"act": "ask", "define": [{"name": "passable_after_rain", "params": ["?x"],
                "body": ["and", ["intact", "?x"], ["not", ["wet", "?x"]]]}],
                "ask": ["and", ["exists", {"?x": "paths"}, ["passable_after_rain", "?x"]],
                        ["passable_after_rain", "courtyard_walk_after_rain"], ["lt", -15, 0]]}
        first = packet(body, 30, domains=domains, context=28)
        sender, peer = Vocabulary(), Vocabulary()
        sent = sender.pack(first)
        self.assertEqual(first, peer.expand(sent))
        sender.confirm(first["fields"]["value"])
        peer.confirm(first["fields"]["value"])
        second = packet(body, 34, domains=domains, context=32)
        packed = sender.pack(second)
        self.assertGreater(len(sent["fields"]["value"]), len(packed["fields"]["value"]))
        acoustic = logic_session_wire.encode(packed, codec.encode(packed), sense_ids=False)
        self.assertEqual(packed, logic_session_wire.decode(acoustic, sense_ids=False))
        self.assertEqual(codec.encode(second), codec.encode(peer.expand(packed)))
        with self.assertRaisesRegex(ValueError, "reference"):
            Vocabulary().expand(packed)

    def test_mismatched_reference_fails_expanded_crc(self):
        first = packet({"act": "ask", "ask": ["wet", "route_alpha"]}, 10, context=8)
        sender, peer = Vocabulary(), Vocabulary()
        sender.confirm(first["fields"]["value"])
        peer.confirm({"act": "ask", "ask": ["wet", "route_different"]})
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            peer.expand(sender.pack(first))

    def test_open_and_close_wrap_sequence_and_check_envelope_crc(self):
        opening = {"version": 1, "id": 0xFFFFFFFF, "kind": "hello", "fields": {
            "sender": PROTOCOL, "versions": [2], "value": 8, FIELD: lexicon().fingerprint}}
        ready = {"version": 1, "id": 0, "kind": "ack", "fields": {
            "state": "ready", "context": opening["id"], "value": 7, FIELD: lexicon().fingerprint}}
        close = {"version": 1, "id": 1, "kind": "close", "fields": {"context": opening["id"]}}
        closed = {"version": 1, "id": 2, "kind": "ack", "fields": {"context": 1, "state": "closed"}}
        for frame in (opening, ready, close, closed):
            acoustic = logic_session_wire.encode(frame, codec.encode(frame), sense_ids=False)
            self.assertLessEqual(len(acoustic), 10)
            self.assertEqual(frame, logic_session_wire.decode(acoustic, sense_ids=False))
            broken = acoustic[:-1] + bytes((acoustic[-1] ^ 1,))
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                logic_session_wire.decode(broken, sense_ids=False)

    def test_rejects_noncanonical_base64_and_preserves_large_acts(self):
        vocab = Vocabulary()
        packet_base = packet({"act": "clarify", "detail": "hello"}, 2, context=0)
        shortened = vocab.pack(packet_base)
        raw = b64decode(shortened["fields"]["value"])
        shortened["fields"]["value"] = b64encode(raw).decode("ascii") + "\n"
        with self.assertRaises(ValueError):
            vocab.expand(shortened)
        large = packet({"act": "clarify", "detail": "长" * 2400}, 2, context=0)
        self.assertEqual(vocab.pack(large), large)
