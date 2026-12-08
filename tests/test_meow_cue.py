import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from awlp.meow_codebook import export
from awlp.meow_compact import RATE, gentle_voice
from awlp.meow_cue import CUES, PROFILE, read_cue, write_cue
from awlp.modem import write_wav


class SingleMeowTests(unittest.TestCase):
    def test_every_codebook_cue_uses_one_exact_original_speed_call(self):
        codebook = export()["single_meow"]
        self.assertEqual(codebook["profile"], PROFILE)
        self.assertEqual({cue: item["number"] for cue, item in codebook["cues"].items()}, dict(CUES))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "cue.wav")
            for cue, recording in CUES.items():
                with self.subTest(cue=cue):
                    write_cue(cue, path)
                    with wave.open(str(path), "rb") as source:
                        pcm = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
                        self.assertEqual(source.getframerate(), RATE)
                    sender = codebook["sender"]
                    lead, tail = sender["leading_silence_samples"], sender["trailing_silence_samples"]
                    fade, gain = sender["edge_fade_samples"], sender["gain"]
                    voice = gentle_voice(recording)
                    self.assertEqual(pcm.size, lead + voice.size + tail)
                    self.assertFalse(pcm[:lead].any() or pcm[-tail:].any())
                    body = pcm[lead:-tail]
                    self.assertEqual((body[0], body[-1]), (0, 0))
                    self.assertLess(np.max(np.abs(body)), 3000)
                    np.testing.assert_array_equal(body[fade:-fade], np.rint(voice[fade:-fade] * gain))
                    self.assertEqual(read_cue(path), cue)
                    write_wav(path, np.pad(voice, (RATE // 10, RATE // 5)), rate=RATE)
                    self.assertEqual(read_cue(path), cue)

    def test_offset_gain_noise_and_stereo_16khz_capture(self):
        rng = np.random.default_rng(252)
        rate = 16000
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "capture.wav")
            for cue, asset in CUES.items():
                with self.subTest(cue=cue):
                    pcm = np.pad(gentle_voice(asset).astype(float) * .25, (2875, 3155))
                    pcm += rng.normal(0, np.sqrt(np.mean(pcm**2)) * 10**(-12/20), pcm.size)
                    data = np.interp(np.arange(pcm.size * rate // RATE) * (RATE / rate), np.arange(pcm.size), pcm)
                    stereo = np.rint(np.column_stack((data, data * .6))).astype("<i2")
                    with wave.open(str(path), "wb") as target:
                        target.setparams((2, 2, rate, 0, "NONE", ""))
                        target.writeframes(stereo.tobytes())
                    self.assertEqual(read_cue(path), cue)

    def test_rejects_silence_unenrolled_cat_calls_tones_and_double_cues(self):
        other_cat_calls = [gentle_voice(n) for n in sorted(set(range(8)) - set(CUES.values()))]
        two_calls = np.concatenate((gentle_voice(7), np.zeros(1800), gentle_voice(7)))
        tone = 6000 * np.sin(2 * np.pi * 600 * np.arange(RATE) / RATE)
        negative_samples = [np.zeros(RATE), *other_cat_calls, tone, two_calls]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "capture.wav")
            for number, signal in enumerate(negative_samples):
                with self.subTest(negative=number):
                    write_wav(path, signal.astype("<i2"), rate=RATE)
                    with self.assertRaisesRegex(ValueError, "no single-meow/1 cue"):
                        read_cue(path)
            write_wav(path, np.zeros(RATE * 3 + 1, dtype="<i2"), rate=RATE)
            with self.assertRaisesRegex(ValueError, "at most 3 seconds"):
                read_cue(path)

    def test_cli_receiver_uses_audio_with_an_uninformative_filename(self):
        command = [sys.executable, "-m", "awlp.meow"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "capture.wav")
            for cue in ("repeat", "wait"):
                subprocess.run([*command, "cue-send", cue, str(path)], check=True)
                result = subprocess.check_output([*command, "cue-hear", str(path)])
                self.assertEqual(json.loads(result), {"profile": PROFILE, "cue": cue})
