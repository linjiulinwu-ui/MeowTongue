from pathlib import Path
import tempfile
import unittest

import msgspec

from awlp import codec, logic_wire
from awlp.lexicon import Lexicon
from awlp.logic_syntax import question
from awlp.meow_compact import DENSE_ZLIB, GENTLE, PROTECTED, _payload, read_compact, write_compact

WORDS = Path(__file__).resolve().parents[1] / "examples/logic/everyday-lexicon.json"


class WordIdTests(unittest.TestCase):
    def test_word_lookup_preserves_custom_lexical_terms_and_validates_crc(self):
        lexicon = Lexicon.read(WORDS)
        self.assertEqual(logic_wire.PUBLIC_FINGERPRINTS[0].hex(), lexicon.fingerprint)
        message = question('reachable("hub", "北河湾") and not closed("北河湾")', 73, lexicon=lexicon)
        frame = codec.encode(message)
        plain = logic_wire.encode(message, frame)
        indexed = logic_wire.encode(message, frame, word_ids=True)
        self.assertLess(len(indexed), len(plain))
        self.assertEqual(logic_wire.decode(indexed, word_ids=True), message)
        self.assertEqual(logic_wire.decode(plain, word_ids=True), message)
        source = msgspec.msgpack.encode(msgspec.msgpack.Ext(
            logic_wire.WORD_EXT, bytes((logic_wire.WORD_IDS["reachable"],))))
        other = msgspec.msgpack.encode(msgspec.msgpack.Ext(
            logic_wire.WORD_EXT, bytes((logic_wire.WORD_IDS["closed"],))))
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            logic_wire.decode(indexed.replace(source, other, 1), word_ids=True)
        with self.assertRaises(ValueError):
            logic_wire.decode(indexed)

    def test_evidence_slots_do_not_rename_unknown_ids(self):
        evidence = ["f0", "f63", "r0", "r63", "premise:0", "premise:127"]
        message = {"version": 1, "id": 40, "kind": "ack", "fields": {
            "context": 39, "state": "true", "value": {"state": "true", "support": evidence},
        }}
        indexed = logic_wire.encode(message, codec.encode(message), word_ids=True)
        self.assertLess(len(indexed), len(logic_wire.encode(message, codec.encode(message))))
        self.assertEqual(logic_wire.decode(indexed, word_ids=True), message)
        evidence.extend(("f04", "f64", "premise:128", "理由"))
        updated = logic_wire.encode(message, codec.encode(message), word_ids=True)
        self.assertEqual(logic_wire.decode(updated, word_ids=True), message)

    def test_indexed_message_round_trips_with_protected_audio(self):
        message = question("reachable(hub, lab) and authorized(lab) and not closed(lab)", 7)
        with tempfile.TemporaryDirectory() as tmp:
            baseline, indexed = Path(tmp, "baseline.wav"), Path(tmp, "indexed.wav")
            write_compact(message, baseline, profile=PROTECTED)
            write_compact(message, indexed, profile=PROTECTED, word_ids=True)
            self.assertLess(indexed.stat().st_size, baseline.stat().st_size)
            self.assertEqual(read_compact(indexed, profile=PROTECTED), message)
            self.assertEqual(read_compact(baseline, profile=PROTECTED), message)

    def test_dense_tokens_golden_crc_and_negative_literals(self):
        packet = question("ready()", 7)
        golden = bytes.fromhex("93 07 c0 91 ef 27 84 35 cd")
        self.assertEqual(logic_wire.encode(packet, codec.encode(packet), dense_words=True), golden)
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(golden[:4] + b"\xee" + golden[5:], dense_words=True)
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(golden, word_ids=True)
        packet["fields"]["value"]["ask"] = [
            "custom", *logic_wire.DENSE_WORDS, -33, *range(-32, 0),
            ["add", -1, -10], {"ready": -1, "自由词": "猫"},
        ]
        exact = codec.encode(packet)
        dense = logic_wire.encode(packet, exact, dense_words=True)
        self.assertEqual(codec.encode(logic_wire.decode(dense, dense_words=True)), exact)

    def test_dense_zlib_wav_chooses_fewer_recorded_calls(self):
        expression = ["custom", *("room.reserve/1", "quiet", "hour", "time", "location", "lab", "closed") * 8]
        packet = question("ready()", 4294321121)
        packet["fields"]["value"]["ask"] = expression
        self.assertEqual(_payload(packet, True, GENTLE, True, False, True)[0], DENSE_ZLIB)
        with tempfile.TemporaryDirectory() as tmp:
            baseline, dense = Path(tmp, "baseline.wav"), Path(tmp, "dense.wav")
            write_compact(packet, baseline, profile=GENTLE, word_ids=True)
            write_compact(packet, dense, profile=GENTLE, dense_logic=True)
            self.assertLess(dense.stat().st_size, baseline.stat().st_size)
            self.assertEqual(read_compact(dense, profile=GENTLE), packet)
            self.assertEqual(read_compact(baseline, profile=GENTLE), packet)
