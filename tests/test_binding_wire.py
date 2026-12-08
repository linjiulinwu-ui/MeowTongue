from pathlib import Path
import tempfile
import unittest
import wave

import msgspec
import numpy as np

from awlp import codec, logic_wire
from awlp.logic_dialogue import SESSION
from awlp.meow_compact import BINDINGS_RAW, BINDINGS_ZLIB, RHYTHM, _payload, read_compact, write_compact
from awlp.meow_live import LiveDecoder


def reply(rows: list, *, session: int | None = None) -> codec.Message:
    fields = {"context": 90, "state": "bindings", "value": {"rows": rows}}
    if session is not None:
        fields[SESSION] = session
    return {"version": 1, "id": 91, "kind": "ack", "fields": fields}


class BindingWireTests(unittest.TestCase):
    def test_all_states_types_and_evidence_are_recovered(self):
        rows = [
            {"bind": {"?actor": "mei", "?n": -2}, "state": "true", "support": ["f1", "f1", "premise:0"]},
            {"bind": {"?actor": "mei", "?n": "-2"}, "state": "false", "refute": ["独立记录"]},
            {"bind": {"?n": 2, "?actor": "maya"}, "state": "both", "support": [], "refute": ["r5"]},
            {"bind": {"?n": 0, "?actor": "courier"}, "state": "unknown", "need": [["ready", "courier", 0]]},
        ]
        for message in (reply(rows), reply(rows, session=4), reply([])):
            with self.subTest(message=message):
                canonical = codec.encode(message)
                packed = logic_wire.encode(message, canonical, compact_bindings=True)
                self.assertIsNotNone(packed)
                restored = logic_wire.decode(packed, compact_bindings=True)
                self.assertEqual(codec.encode(restored), canonical)
                with self.assertRaises(ValueError):
                    logic_wire.decode(packed, dense_words=True)

    def test_rejects_bad_columns_masks_and_changed_crc(self):
        original = reply([{"bind": {"?a": "lab"}, "state": "unknown"}])
        wire = logic_wire.encode(original, codec.encode(original), compact_bindings=True)
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(wire[:-1] + bytes([wire[-1] ^ 1]), compact_bindings=True)
        for columns, row in [(["?a", "?a"], [3, "a", "b"]), (["?a"], [32, "a"]),
                             (["?a"], [7, "a"]), (["?a"], [5, "a", b"", []])]:
            raw = msgspec.msgpack.encode([logic_wire.BINDINGS_MARKER, 91, 90, columns, [row]]) + wire[-4:]
            with self.subTest(columns=columns, row=row), self.assertRaisesRegex(ValueError, "binding"):
                logic_wire.decode(raw, compact_bindings=True)

    def test_ragged_maps_and_extensions_keep_the_previous_encoding(self):
        ragged = reply([{"bind": {"?a": "lab"}, "state": "true"},
                        {"bind": {"?b": "hub"}, "state": "unknown"}])
        modified = reply([{"bind": {"?a": "lab"}, "state": "true", "explanation": "explicit"}])
        for original in (ragged, modified):
            self.assertIsNone(logic_wire.encode(original, codec.encode(original), compact_bindings=True))
            self.assertEqual(_payload(original, True, RHYTHM, True, False, True, True),
                             _payload(original, True, RHYTHM, True, False, True))

    def test_shorter_wav_also_decodes_incrementally(self):
        original = reply([
            {"bind": {"?location": place}, "state": state, key: value}
            for place, state, key, value in (
                ("hub", "unknown", "need", [["located", "sample", "hub"]]),
                ("lab", "true", "support", ["f1", "f2"]),
                ("east_lab", "false", "refute", ["f3"]),
                ("junction", "both", "support", ["f4", "f6"]),
            )
        ])
        self.assertIn(_payload(original, True, RHYTHM, True, False, True, True)[0],
                      (BINDINGS_RAW, BINDINGS_ZLIB))
        with tempfile.TemporaryDirectory() as directory:
            packed, plain = (Path(directory, name) for name in ("packed.wav", "plain.wav"))
            write_compact(original, packed, profile=RHYTHM, dense_logic=True, compact_bindings=True)
            write_compact(original, plain, profile=RHYTHM, dense_logic=True)
            self.assertLess(packed.stat().st_size, plain.stat().st_size)
            self.assertEqual(read_compact(packed, profile=RHYTHM), original)
            decoder = LiveDecoder()
            heard = []
            with wave.open(str(packed), "rb") as wav:
                while raw := wav.readframes(8731):
                    heard.extend(decoder.feed(np.frombuffer(raw, dtype="<i2")))
            self.assertEqual([frame.message for frame in heard], [original])

    def test_packed_and_compressed_table_round_trips(self):
        row = {"bind": {"?location": "lab", "?another": "hub"}, "state": "both",
               "support": ["f1", "f2"], "refute": ["f3"], "need": [["closed", "hub"]]}
        original = reply([row] * 6)
        self.assertEqual(_payload(original, True, RHYTHM, True, False, True, True)[0], BINDINGS_ZLIB)
        with tempfile.TemporaryDirectory() as directory:
            packed = Path(directory, "packed.wav")
            write_compact(original, packed, profile=RHYTHM, dense_logic=True, compact_bindings=True)
            self.assertEqual(read_compact(packed, profile=RHYTHM), original)
