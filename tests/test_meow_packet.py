from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from awlp.meow import NOTE, hear_symbols, sing_symbols
from awlp.meow_packet import read_packet, write_packet


class MeowPacketTests(unittest.TestCase):
    def test_all_semantic_message_types_roundtrip(self):
        examples = {
            "hello": {"sender": "A", "versions": [1]},
            "open": {"sender": "A"},
            "close": {},
            "fact": {"subject": "声响", "value": {"count": 1}, "x-source": "heard"},
            "request": {"action": "listen", "context": 3},
            "ack": {"context": 4, "state": "accepted"},
            "status": {"state": "waiting"},
            "error": {"detail": "missing-context"},
            "data": {"media": "text/plain", "content": "喵"},
        }
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory, "packet.wav")
            for ident, (kind, fields) in enumerate(examples.items()):
                with self.subTest(kind=kind):
                    message = dict(version=1, id=ident, kind=kind, fields=fields)
                    write_packet(message, wav)
                    self.assertEqual(read_packet(wav), message)

    def test_a_valid_but_wrong_meow_fails_the_frame_crc(self):
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory, "packet.wav")
            write_packet(dict(version=1, id=1, kind="close", fields={}), wav)
            with wave.open(str(wav), "rb") as source:
                params = source.getparams()
                pcm = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2").copy()
            symbol = hear_symbols(pcm[-NOTE:])[0]
            pcm[-NOTE:] = sing_symbols(((symbol + 1) % 4,))
            with wave.open(str(wav), "wb") as target:
                target.setparams(params)
                target.writeframes(pcm.tobytes())
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                read_packet(wav)

    def test_cleaned_calls_survive_seeded_noise(self):
        symbols = tuple(range(4)) * 8
        rng = np.random.default_rng(27)
        clean = sing_symbols(symbols).astype(float) / 4
        deviation = np.sqrt(np.mean(clean**2) / 10**1.5)
        received = np.rint(clean + rng.normal(0, deviation, clean.size)).astype("<i2")
        self.assertEqual(hear_symbols(received), symbols)
