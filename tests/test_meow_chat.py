import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from awlp.meow import NOTE, read_phrase, sing_symbols
from awlp.meow_chat import CHAT_LENGTHS, hear, sing
from awlp.meow_compact import gentle_voice


class MeowChatTests(unittest.TestCase):
    def test_changed_private_clue_changes_other_agents_reply(self):
        with tempfile.TemporaryDirectory() as temp:
            for sound, phrase, count in (("knock", ("ask", "inspect"), 7),
                                         ("patter", ("suggest", "listen"), 5)):
                with self.subTest(sound=sound):
                    raw = subprocess.check_output([sys.executable, "-m", "awlp.meow", "chat",
                                                   "--sound", sound, "--out", temp])
                    result = json.loads(raw)
                    self.assertEqual(result["turns"], count)
                    audio = Path(result["audio"])
                    turn = read_phrase(audio.with_name("turn-04.wav"), lengths=CHAT_LENGTHS)
                    self.assertIn(phrase, hear(turn))
                    subtitles = Path(result["subtitles"]).read_text(encoding="utf-8")
                    self.assertIn("A  窗边刚才有动静。", subtitles)
                    self.assertIn("B  像下雨吗？", subtitles)

    def test_single_changed_meow_fails_the_check(self):
        phrase = sing((("report", "knock"),))
        alternative = sing((("report", "patter"),))
        phrase[2 * NOTE:3 * NOTE] = alternative[2 * NOTE:3 * NOTE]
        with self.assertRaisesRegex(ValueError, "check meow"):
            hear(phrase)

    def test_chat_slots_are_original_speed_cat_calls_and_silence(self):
        turn = (("report", "curtain"), ("ask", "wind"))
        symbols = (3, 0, 3, 1, 2, 1)
        phrase = sing(turn)
        for slot, index in zip(phrase.reshape(-1, NOTE), symbols, strict=True):
            voice = gentle_voice(index)
            np.testing.assert_array_equal(slot[:voice.size], voice)
            self.assertFalse(slot[voice.size:].any())
        self.assertEqual(hear(phrase), turn)
        self.assertEqual(hear(sing_symbols(symbols)), turn)
