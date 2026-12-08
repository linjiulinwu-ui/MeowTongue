from itertools import product
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from awlp.meow import hear_symbols, sing_symbols
from awlp.meow_chat import hear as hear_chat, sing as sing_chat
from awlp.meow_codebook import export
from awlp.meow_packet import write_packet


class MeowCodebookTests(unittest.TestCase):
    def test_every_exported_byte_has_the_stated_waveform(self):
        table = export()["packet"]["byte_symbols"]
        self.assertEqual(len(table), 256)
        for first in range(0, 256, 16):
            batch = []
            for byte in range(first, first + 16):
                published = table[format(byte, "02x")]
                expected = [byte // 64, byte // 16 % 4, byte // 4 % 4, byte % 4]
                self.assertEqual(published, expected)
                batch.extend(published)
            self.assertEqual(hear_symbols(sing_symbols(tuple(batch))), tuple(batch))

    def test_every_compact_clause_and_ordered_pair_roundtrip(self):
        acts = export()["chat"]["acts"]
        clauses = [(act["name"], term["name"]) for act in acts for term in act["arguments"]]
        self.assertEqual(len(clauses), 12)
        for length in (1, 2):
            for phrase in product(clauses, repeat=length):
                self.assertEqual(hear_chat(sing_chat(phrase)), phrase)

    def test_documented_chat_and_packet_examples(self):
        chat = (("report", "curtain"), ("ask", "inspect"))
        self.assertEqual(hear_symbols(sing_chat(chat)), (3, 0, 3, 1, 1, 0))
        golden = bytes.fromhex("41 57 01 93 01 02 90 3f f5 65 f7")
        expected = (2, 3) + tuple(
            part for byte in golden for part in (byte // 64, byte // 16 % 4, byte // 4 % 4, byte % 4)
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "golden.wav")
            write_packet(dict(version=1, id=1, kind="close", fields={}), path)
            with wave.open(str(path), "rb") as source:
                samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
            self.assertEqual(hear_symbols(samples), expected)
