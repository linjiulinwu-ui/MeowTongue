import json
from pathlib import Path
import tempfile
import unittest
import wave

from awlp import cat_script, cat_voice, open_language
from awlp.meow_compact import COMPACT_PROFILES, compact_pcm


class CatVoiceTests(unittest.TestCase):
    def setUp(self):
        self.act = {"act": "ask", "ask": ["not", ["wet", "窝"]]}
        self.packet = cat_voice.frame(self.act, ident=41)

    def test_scores_match_existing_audio_and_schedule_exact_calls(self):
        for carrier in ("brief-meow", "natural-meow", "rhythmic-meow", "protected-brief-meow"):
            with self.subTest(carrier=carrier):
                profile = COMPACT_PROFILES[carrier]
                old = b"".join(compact_pcm(self.packet, profile=profile, symbolic=False))
                score = cat_voice.compile_score(self.packet, carrier=carrier, basic=True)
                self.assertEqual(old, b"".join(score.pcm()))
                self.assertEqual(cat_voice.Score.from_json(score.to_json()), score)
                position = 0
                for call in score.calls():
                    self.assertEqual(call.speed, 1.0)
                    self.assertEqual(call.start_sample, position)
                    position += call.slot_samples
                self.assertEqual(position * 2, len(old))

    def test_written_act_score_and_wav_restore_the_same_inscription(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, restored, score_file = (root / name for name in ("source.meow", "restored.meow", "score.json"))
            left, right = root / "spoken.wav", root / "score.wav"
            source.write_text(cat_script.encode(self.act) + "\n", encoding="utf-8")
            cat_script.main(["speak", str(source), str(left), "--id", "41"])
            cat_script.main(["score", str(source), str(score_file), "--id", "41"])
            cat_script.main(["play-score", str(score_file), str(right)])
            cat_script.main(["listen", str(right), str(restored), "--act"])
            self.assertEqual(left.read_bytes(), right.read_bytes())
            self.assertEqual(source.read_bytes(), restored.read_bytes())
            self.assertEqual(cat_voice.read(right), self.packet)
            score = cat_voice.Score.from_json(json.loads(score_file.read_bytes()))
            with wave.open(str(right)) as wav:
                self.assertEqual(wav.getnframes(), sum(call.slot_samples for call in score.calls()))

    def test_malformed_scores_packet_options_and_non_acts_fail(self):
        data = cat_voice.compile_score(self.packet).to_json()
        for bad in ({**data, "carrier": "unknown"}, {**data, "symbols": data["symbols"][:-1]},
                    {**data, "symbols": [True, *data["symbols"][1:]]},
                    {**data, "symbols": [63, *data["symbols"][1:]]}):
            with self.assertRaises(ValueError):
                cat_voice.Score.from_json(bad)
        with self.assertRaises(ValueError):
            cat_voice.frame(self.packet, context=41)
        with self.assertRaises(ValueError):
            cat_voice.act(cat_voice.frame("喵！"))
        field = open_language.FIELD
        with self.assertRaises(ValueError):
            cat_voice.act({**self.packet, "fields": {**self.packet["fields"], field: "wrong-fingerprint"}})

    def test_plain_text_and_packet_envelopes_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            packet = cat_voice.frame("把铃铛还给我。🐾", ident=53, context=41)
            self.assertEqual(cat_voice.frame(packet), packet)
            sound = Path(folder) / "new-text.wav"
            cat_voice.compile_score(packet).write(sound)
            received = cat_voice.read(sound)
        self.assertEqual(received, packet)
