from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from awlp import codec, logic_packed_question, logic_wire
from awlp.lexicon import FIELD
from awlp.logic_exchange import ACTION, DOMAIN_ACTION, DOMAIN_FIELD, LEXICAL_ACTION
from awlp.meow_compact import QUESTION_RAW, RHYTHM, _payload, read_compact, scan_compact, write_compact
from awlp.meow_live import LiveDecoder


def ownership_question() -> codec.Message:
    return {"version": 1, "id": 42, "kind": "request", "fields": {
        "action": DOMAIN_ACTION,
        FIELD: logic_wire.PUBLIC_FINGERPRINTS[0].hex(),
        DOMAIN_FIELD: logic_wire.PUBLIC_DOMAIN_MASKS[3].hex(),
        "value": {"ask": ["forall", {"?q_scope": "actors"},
                          ["exists", {"?q_scope2": "items"}, ["owns", "?q_scope", "?q_scope2"]]]},
    }}


class PackedQuestionTests(unittest.TestCase):
    def test_public_header_has_a_stable_golden_body(self):
        packet = ownership_question()
        canonical = codec.encode(packet)
        packed = logic_wire.encode(packet, canonical, packed_questions=True)
        self.assertEqual(packed[:-4].hex(), "c1002a010345012521460126220d022526")
        self.assertEqual(packed[-4:], canonical[-4:])
        self.assertEqual(codec.encode(logic_wire.decode(packed, compact_questions=True)), canonical)
        old = logic_wire.encode(packet, canonical, compact_questions=True)
        self.assertNotEqual(old[0], logic_packed_question.MARKER)
        self.assertGreater(len(old), 2 * len(packed))
        self.assertEqual(logic_wire.decode(old, compact_questions=True), packet)

    def test_custom_identifiers_arithmetic_premises_and_wide_counts_round_trip(self):
        packet = ownership_question()
        packet["id"] = 2**32 - 1
        packet["fields"].update(context=0, **{FIELD: "ab" * 16, DOMAIN_FIELD: "19" * 16})
        packet["fields"]["value"] = {
            "bind": {"?物品": "样本"},
            "ask": ["implies", ["已登记", "?物品"],
                    ["exists", {"?n": "整数", "?时间": "时段"},
                     ["count.atleast", 2**63 - 1, {"?量": "量"},
                      ["ge", ["add", "?n", -2**63], ["sub", 2**63 - 1, 13]]]]],
            "with": [["not", ["已登记", "空白"]]],
        }
        canonical = codec.encode(packet)
        packed = logic_wire.encode(packet, canonical, packed_questions=True)
        self.assertIsNotNone(packed)
        self.assertEqual(codec.encode(logic_wire.decode(packed, compact_questions=True)), canonical)

    def test_falls_back_for_unrepresented_fields_and_rejects_corruption(self):
        packet = ownership_question()
        canonical = codec.encode(packet)
        wire = logic_wire.encode(packet, canonical, packed_questions=True)
        for corrupt in (
            wire[:-1] + bytes((wire[-1] ^ 1,)),
            wire[:1] + b"\x80" + wire[2:],
            wire[:2] + b"\xaa\x00" + wire[3:],
            wire[:3] + b"\xff" + wire[4:],
            wire[:-4] + b"\0" + wire[-4:],
        ):
            with self.assertRaises(ValueError):
                logic_wire.decode(corrupt, compact_questions=True)
        for end in range(len(wire) - 4):
            with self.assertRaises(ValueError):
                logic_wire.decode(wire[:end] + wire[-4:], compact_questions=True)
        packet["fields"]["x-test"] = True
        self.assertIsNone(logic_wire.encode(packet, codec.encode(packet), packed_questions=True))

    def test_direct_and_lexical_questions_preserve_their_original_action(self):
        packet = ownership_question()
        packet["fields"].pop(DOMAIN_FIELD)
        for action in (LEXICAL_ACTION, ACTION):
            if action == ACTION:
                packet["fields"].pop(FIELD)
            packet["fields"]["action"] = action
            frame = codec.encode(packet)
            body = logic_wire.encode(packet, frame, packed_questions=True)
            self.assertIsNotNone(body)
            self.assertEqual(logic_wire.decode(body, compact_questions=True), packet)

    def test_cat_file_scan_and_stream_all_recover_exact_packed_question(self):
        packet = ownership_question()
        encoding, body = _payload(packet, True, RHYTHM, False, False, packed_questions=True)
        self.assertEqual((encoding, body[0]), (QUESTION_RAW, logic_packed_question.MARKER))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "question.wav")
            write_compact(packet, path, profile=RHYTHM, packed_questions=True)
            self.assertEqual(read_compact(path, profile=RHYTHM), packet)
            self.assertEqual([frame.message for frame in scan_compact(path)], [packet])
            live = LiveDecoder()
            received = []
            with wave.open(str(path), "rb") as audio:
                while block := audio.readframes(4096):
                    received.extend(live.feed(np.frombuffer(block, dtype="<i2")))
            received.extend(live.finish())
            self.assertEqual([frame.message for frame in received], [packet])
