import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from awlp import modem
from awlp.meow import RATE
from awlp.meow_compact import STANDARD, _alphabet, read_compact
from awlp.speech import content, message, read_fast, write_fast


class SpeechTests(unittest.TestCase):
    def test_default_carrier_recovers_novel_unicode_text_in_recorded_calls(self):
        text = "若冷柜 M-27 在 17:35 前到达，再把样品留在二号箱。\r\n否则问 Maya 要新地址 📦"
        with tempfile.TemporaryDirectory() as tmp:
            source, audio = Path(tmp, "utterance.txt"), Path(tmp, "heard.wav")
            source.write_bytes(text.encode("utf-8"))
            command = [sys.executable, "-m", "awlp.meow"]
            subprocess.run([*command, "say", str(audio), "--file", str(source)], check=True)
            with wave.open(str(audio), "rb") as wav:
                self.assertEqual((wav.getframerate(), wav.getsampwidth(), wav.getnchannels()), (RATE, 2, 1))
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            references = {slot.tobytes() for slot in _alphabet(STANDARD)[0]}
            for slot in pcm.reshape(-1, STANDARD.slot):
                self.assertIn(slot.tobytes(), references, "default output included an unexpected sound slot")
            self.assertEqual(content(read_compact(audio)), text)
            self.assertEqual(json.loads(subprocess.check_output([*command, "hear-text", str(audio)])),
                             {"text": text})

    def test_legacy_tone_carrier_remains_available_by_explicit_option(self):
        text = "Wait at gate 3."
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp, "legacy.wav")
            command = [sys.executable, "-m", "awlp.meow"]
            subprocess.run([*command, "say", str(audio), "--carrier", "fast", "--text", text], check=True)
            self.assertEqual(json.loads(subprocess.check_output([
                *command, "hear-text", str(audio), "--carrier", "fast",
            ])), {"text": text})

    def test_leading_noise_at_a_different_capture_rate(self):
        text = "先查 31 号；未确认时不要合并。"
        with tempfile.TemporaryDirectory() as tmp:
            sent, heard = Path(tmp, "sent.wav"), Path(tmp, "heard.wav")
            write_fast(message(text), sent)
            with wave.open(str(sent), "rb") as source:
                clean = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
            rng = np.random.default_rng(724)
            signal = np.concatenate((np.zeros(3161), clean * .25, np.zeros(149)))
            noisy = np.rint(signal + rng.normal(0, 250, signal.size)).astype("<i2")
            modem.write_wav(heard, np.repeat(noisy, 2), rate=16000)
            self.assertEqual(content(read_fast(heard)), text)
            modem.write_wav(heard, np.zeros(8000, dtype="<i2"))
            with self.assertRaisesRegex(ValueError, "passed CRC"):
                read_fast(heard)
