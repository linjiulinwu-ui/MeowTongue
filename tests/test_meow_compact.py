import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from awlp import codec, logic_wire
from awlp.logic_syntax import question
from awlp.meow_compact import RATE, SHORT, SLOT, _alphabet, _pack, _recognize, _unpack, read_compact, write_compact
from awlp.modem import write_wav
from awlp.speech import content, message, model_reply


class CompactMeowTests(unittest.TestCase):
    def test_payload_covers_entire_alphabet(self):
        symbols = np.arange(64, dtype=np.uint8)
        np.testing.assert_array_equal(_pack(_unpack(symbols)), symbols)

    def test_independent_cli_recovers_novel_unicode(self):
        text = "给 Zoë 的纸条：除非红伞已经收好，否则把它留给小苇 🐾\r\n第二行。"
        with tempfile.TemporaryDirectory() as tmp:
            path, source = Path(tmp, "cat.wav"), Path(tmp, "source.txt")
            source.write_bytes(text.encode())
            command = [sys.executable, "-m", "awlp.meow"]
            subprocess.run([*command, "say", str(path), "--carrier", "meow", "--file", str(source)], check=True)
            decoded = subprocess.check_output([*command, "hear-text", str(path), "--carrier", "meow"])
            self.assertEqual(json.loads(decoded), {"text": text})

    def test_noisy_capture_preserves_compressed_frame(self):
        packet = message("从东门进，从东门进。 " * 18)
        with tempfile.TemporaryDirectory() as tmp:
            source, capture = Path(tmp, "source.wav"), Path(tmp, "capture.wav")
            write_compact(packet, source)
            with wave.open(str(source), "rb") as wav:
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            padded = np.pad(pcm.astype(float) * .35, (15_414, 8_400))[::3]
            noisy = padded + np.random.default_rng(1234).normal(0, 210, padded.shape)
            write_wav(capture, np.rint(noisy).astype("<i2"), rate=8000)
            self.assertEqual(read_compact(capture), packet)
            _, references = _alphabet()
            self.assertIn(_recognize(pcm[2 * SLOT:3 * SLOT], references), (3, 4, 5))

    def test_wrong_valid_meow_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "modified.wav")
            write_compact(message("Time?"), path)
            with wave.open(str(path), "rb") as wav:
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()
            slots, _ = _alphabet()
            current = pcm[-SLOT:]
            wrong = slots[1] if np.array_equal(current, slots[0]) else slots[0]
            current[:] = wrong
            write_wav(path, pcm, rate=RATE)
            with self.assertRaisesRegex(ValueError, "passed CRC"):
                read_compact(path)

    def test_model_adapter_only_uses_decoded_message_and_receiver_instructions(self):
        text = "如果北门开了，现在能进吗？"
        with tempfile.TemporaryDirectory() as tmp:
            outgoing, incoming = Path(tmp, "question.wav"), Path(tmp, "reply.wav")
            packet = message(text)
            write_compact(packet, outgoing)
            with patch("awlp.agents.llm_chat", return_value="北门现在关着。") as model:
                write_compact(model_reply(read_compact(outgoing), "本地门磁显示北门关着。"), incoming)
            instructions, prompt = model.call_args.args
            self.assertIn("本地门磁显示北门关着。", instructions)
            self.assertEqual(prompt, text)
            reply = read_compact(incoming)
            self.assertEqual(content(reply), "北门现在关着。")
            self.assertEqual(reply["fields"]["context"], packet["id"])

    def test_short_profile_preserves_wordnet_senses_and_provenance(self):
        outgoing = question('oewn_kind_of("oewn-02124272-n", "oewn-01864419-n")', 19)
        reply = {"version": 1, "id": 20, "kind": "ack", "fields": {
            "context": 19, "state": "true",
            "value": {"state": "true", "support": ["oewn2025:oewn-02124272-n", "other:source"]},
        }}
        with tempfile.TemporaryDirectory() as tmp:
            standard, short, capture = (Path(tmp, name) for name in ("old.wav", "new.wav", "capture.wav"))
            for packet in (outgoing, reply):
                wire = codec.encode(packet)
                encoded = logic_wire.encode(packet, wire, sense_ids=True)
                self.assertLess(len(encoded), len(logic_wire.encode(packet, wire)))
                self.assertEqual(logic_wire.decode(encoded, sense_ids=True), packet)
                write_compact(packet, standard)
                write_compact(packet, short, profile=SHORT)
                self.assertLess(short.stat().st_size * 2, standard.stat().st_size)
                with wave.open(str(short), "rb") as wav:
                    samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
                signal = np.pad(samples.astype(float) * .35, (15_414, 8_400))[::3]
                noise = np.random.default_rng(724).normal(0, 180, signal.size)
                write_wav(capture, np.rint(signal + noise).astype("<i2"), rate=8000)
                self.assertEqual(read_compact(capture, profile=SHORT), packet)
                with self.assertRaisesRegex(ValueError, "passed CRC"):
                    read_compact(short)
