from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec, logic_session_wire
from awlp.logic import Language
from awlp.logic_dialogue import ASK_INDEXED, DEFINITION_REF, SESSION, Initiator, Responder
from awlp.meow_compact import BRIEF, PROTECTED_BRIEF, RATE, SESSION_RAW, SESSION_ZLIB, _payload, compact_pcm, read_compact, write_compact
from awlp.meow_input import iter_pcm
from awlp.open_language import lexicon


def packed(message):
    return logic_session_wire.encode(message, codec.encode(message), sense_ids=True)


class CompactSessionTests(unittest.TestCase):
    def test_public_open_uses_nine_bytes_and_restores_capabilities(self):
        words = lexicon()
        self.assertEqual(words.fingerprint, logic_session_wire.OPEN_LEXICON_V1.hex())
        initiator = Initiator(words, "A", compact_open=True, compact_turns=True, indexed_definitions=True)
        peer = Responder(Language({}, lexicon=words))
        opening = initiator.hello()
        ready = peer.receive(opening)
        for message in (opening, ready):
            body = packed(message)
            self.assertEqual(len(body), 9)
            self.assertEqual(logic_session_wire.decode(body, sense_ids=True), message)
            with self.assertRaisesRegex(ValueError, "CRC"):
                logic_session_wire.decode(body[:-1] + bytes((body[-1] ^ 1,)), sense_ids=True)

    def test_scoped_open_and_custom_open_fallback(self):
        words = lexicon()
        message = Initiator(words, "A", domains={"prints": ["P1", "P2"]}, compact_open=True).hello()
        self.assertEqual(logic_session_wire.decode(packed(message), sense_ids=True), message)
        message = Initiator(words, "different-agent", compact_open=True).hello()
        self.assertIsNone(packed(message))

    def test_nonadjacent_query_wraparound_preserves_symbols_and_literal_integers(self):
        message = {"version": 1, "kind": "request", "id": 2, "fields": {
            "context": 0, SESSION: 0xFFFFFFFE, DEFINITION_REF: 0xFFFFFFFF, "action": ASK_INDEXED,
            "value": {"ask": ["$def", 0, -7], "with": [["verified_by", "P1", "Q1"]]},
        }}
        self.assertEqual(logic_session_wire.decode(packed(message), sense_ids=True), message)
        message["fields"]["x-other"] = True
        self.assertIsNone(packed(message))

    def test_direct_and_live_receivers_recover_compact_and_legacy_audio(self):
        message = Initiator(lexicon(), "A", compact_open=True).hello()
        expected = codec.encode(message)
        with TemporaryDirectory() as folder:
            path = Path(folder, "message.wav")
            for profile in (BRIEF, PROTECTED_BRIEF):
                for enabled in (False, True):
                    values = {"profile": profile, "compact_open": True, "compact_session": enabled}
                    control, _ = _payload(message, True, profile, False, False,
                                          compact_open=True, compact_session=enabled)
                    self.assertEqual(control in (SESSION_RAW, SESSION_ZLIB), enabled)
                    write_compact(message, path, **values)
                    self.assertEqual(codec.encode(read_compact(path, profile=profile)), expected)
                    frame, = iter_pcm(BytesIO(b"".join(compact_pcm(message, **values))), RATE)
                    self.assertEqual(codec.encode(frame.message), expected)
