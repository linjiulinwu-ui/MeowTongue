from itertools import combinations
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from awlp import meow_fec
from awlp.meow_compact import PROTECTED, RATE, SHORT, read_compact, scan_compact, write_compact
from awlp.modem import write_wav
from awlp.speech import message


class ParityTests(unittest.TestCase):
    def test_every_pair_of_erasures_and_every_single_error(self):
        plain = [0, 63, 8, 28, 11, 52, 6, 32]
        wire = meow_fec.protect_group(plain)
        for first, second in combinations(range(len(wire)), 2):
            erased = wire.copy()
            erased[first] = erased[second] = None
            self.assertEqual(meow_fec.recover_group(erased), plain)
        for index in range(len(wire)):
            for change in range(1, 64):
                corrupted = wire.copy()
                corrupted[index] ^= change
                self.assertEqual(meow_fec.recover_group(corrupted), plain)

    def test_interleaved_burst_and_short_final_block(self):
        plain = [(index * 15) % 64 for index in range(52)]
        wire = meow_fec.protect_payload(plain)
        self.assertEqual(len(wire), meow_fec.protected_length(len(plain)))
        wire[11:23] = [None] * 12
        wire[-9] = wire[-5] = None
        self.assertEqual(meow_fec.recover_payload(wire, len(plain)), plain)
        wire[5] = None
        with self.assertRaisesRegex(ValueError, "too many erased"):
            meow_fec.recover_payload(wire, len(plain))

    def test_protected_wav_recovers_lost_header_and_body(self):
        original = message("收到猫语后保持原文和数字 27。")
        for profile, expected in ((PROTECTED, True), (SHORT, False)):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp, "question.wav")
                write_compact(original, path, profile=profile)
                with wave.open(str(path), "rb") as wav:
                    samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()
                begin = 7 if profile.protected else 5
                samples[begin * profile.slot:(begin + 12) * profile.slot] = 0
                if profile.protected:
                    samples[2 * profile.slot:4 * profile.slot] = 0
                write_wav(path, samples, rate=RATE)
                if expected:
                    self.assertEqual(read_compact(path, profile=profile), original)
                    self.assertEqual([frame.message for frame in scan_compact(path)], [original])
                else:
                    with self.assertRaisesRegex(ValueError, "passed CRC"):
                        read_compact(path, profile=profile)
