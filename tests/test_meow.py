import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from awlp.meow import COLORS, FRAME, KINDS, NOTE, RATE, hear, sing
from awlp.modem import write_wav


class MeowTests(unittest.TestCase):
    def test_vocabulary_roundtrips_at_lower_volume(self):
        for kind in KINDS:
            for color in COLORS:
                with self.subTest(kind=kind, color=color):
                    self.assertEqual(hear(sing(kind, color) // 4), (kind, color))

    def test_silence_and_single_meow_substitution_are_rejected(self):
        with self.assertRaises(ValueError):
            hear(np.zeros(FRAME, dtype=np.int16))
        altered = sing("ask", "blue")
        altered[NOTE:2 * NOTE] = sing("ask", "green")[NOTE:2 * NOTE]
        with self.assertRaisesRegex(ValueError, "check meow"):
            hear(altered)

    def test_independent_responder_uses_only_wav_content(self):
        with tempfile.TemporaryDirectory() as directory:
            question = Path(directory, "same-input.wav")
            answer = Path(directory, "same-output.wav")
            meow = [sys.executable, "-m", "awlp.meow"]
            for asked, expected in (("blue", "green"), ("amber", "amber")):
                write_wav(question, sing("ask", asked), rate=RATE)
                result = subprocess.check_output([*meow, "reply", str(question), str(answer)])
                self.assertEqual(json.loads(result), {"heard": asked})
                result = subprocess.check_output([*meow, "listen", str(answer)])
                self.assertEqual(json.loads(result), {"kind": "reply", "color": expected})
