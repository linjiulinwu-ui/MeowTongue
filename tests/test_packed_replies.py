from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from awlp import codec, logic_packed_reply, logic_wire
from awlp.logic_dialogue import ID_MASK, SESSION
from awlp.meow_compact import BINDINGS_RAW, RHYTHM, _payload, read_compact, scan_compact, write_compact
from awlp.meow_live import LiveDecoder


def reply(state: str, value: dict) -> codec.Message:
    return {"version": 1, "id": 0x01020304, "kind": "ack",
            "fields": {"context": 9, "state": state, "value": value}}


class PackedReplyTests(unittest.TestCase):
    def check_packet(self, packet, *, compact_turns=False):
        canonical = codec.encode(packet)
        packed = logic_wire.encode(packet, canonical, packed_replies=True, compact_turns=compact_turns)
        self.assertIsNotNone(packed)
        self.assertEqual(codec.encode(logic_wire.decode(packed, compact_bindings=True)), canonical)
        return packed

    def test_golden_scalar_reply_and_empty_evidence_lists(self):
        packet = reply("true", {"state": "true", "support": ["f1", "f4"]})
        packed = self.check_packet(packet)
        self.assertEqual(packed[:-4].hex(), "c1080102030409020104")
        self.assertEqual(packed[-4:], codec.encode(packet)[-4:])
        self.check_packet(reply("unknown", {"state": "unknown", "need": []}))
        self.check_packet(reply("bindings", {"rows": []}))

    def test_all_scalar_states_and_named_evidence_preserve_order_and_duplicates(self):
        for state, fields in (
            ("true", {"support": ["fact/归档", "f10", "fact/归档", "premise:127"]}),
            ("false", {"refute": ["r23", "premise:0"]}),
            ("both", {"support": ["vocabulary/a"], "refute": ["vocabulary/a", "r63"]}),
            ("unknown", {"need": [["deliver", "mei", "folder", "maya"], ["审阅", "附件"]]}),
        ):
            with self.subTest(state=state):
                self.check_packet(reply(state, {"state": state, **fields}))

    def test_tables_with_arbitrary_names_and_relative_ids(self):
        packet = reply("bindings", {"rows": [
            {"state": "true", "bind": {"?q_item": "sample", "?箱": 7}, "support": ["长期记录/1"]},
            {"state": "both", "bind": {"?q_item": "folder", "?箱": 8},
             "support": ["长期记录/1"], "refute": ["f0"]},
            {"state": "unknown", "bind": {"?q_item": "folder", "?箱": -2**63},
             "need": [["closed", "lab"]]},
        ]})
        session = ID_MASK - 1
        packet["id"] = (session + 9) & ID_MASK
        packet["fields"].update(context=(session + 5) & ID_MASK, **{SESSION: session})
        absolute = self.check_packet(packet)
        relative = self.check_packet(packet, compact_turns=True)
        self.assertFalse(absolute[1] & logic_packed_reply.RELATIVE)
        self.assertTrue(relative[1] & logic_packed_reply.RELATIVE)
        self.assertLess(len(relative), len(absolute))
        packet["fields"]["value"]["rows"][-1]["bind"].pop("?箱")
        self.assertIsNone(logic_wire.encode(packet, codec.encode(packet), packed_replies=True))

    def test_rejects_truncation_bad_proof_references_and_crc(self):
        packet = reply("true", {"state": "true", "support": ["f1", "f4"]})
        wire = self.check_packet(packet)
        for bad in (wire[:-1] + bytes((wire[-1] ^ 1,)), wire[:-4] + b"\0" + wire[-4:],
                    wire[:1] + b"\x88" + wire[2:],
                    wire[:8] + b"\xff\x01" + wire[9:]):
            with self.assertRaises(ValueError):
                logic_wire.decode(bad, compact_bindings=True)
        for end in range(len(wire) - 4):
            with self.assertRaises(ValueError):
                logic_wire.decode(wire[:end] + wire[-4:], compact_bindings=True)

    def test_wav_scan_and_stream_decode_packed_reply(self):
        packet = reply("unknown", {"state": "unknown", "need": [
            ["deliver", "maya", "folder", "mei"], ["deliver", "mei", "folder", "mei"],
        ]})
        encoding, body = _payload(packet, True, RHYTHM, False, False, dense_logic=True, packed_replies=True)
        self.assertEqual((encoding, body[0]), (BINDINGS_RAW, logic_packed_reply.MARKER))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "reply.wav")
            write_compact(packet, path, profile=RHYTHM, dense_logic=True, packed_replies=True)
            self.assertEqual(read_compact(path, profile=RHYTHM), packet)
            self.assertEqual([frame.message for frame in scan_compact(path)], [packet])
            live = LiveDecoder()
            decoded = []
            with wave.open(str(path), "rb") as audio:
                while data := audio.readframes(4096):
                    decoded.extend(live.feed(np.frombuffer(data, dtype="<i2")))
            decoded.extend(live.finish())
            self.assertEqual([frame.message for frame in decoded], [packet])
