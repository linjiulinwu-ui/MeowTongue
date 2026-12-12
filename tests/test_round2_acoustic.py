"""Offline reference fixtures, never treated as physical observations."""
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from awlp import cat_voice
from experiments.round2.acoustic import BRIEF, GRID, PROFILES, RATE, SEED, degrade, packets, read_pcm
from experiments.round2.acoustic_capture import match, verified_plan, wilson, statistics
from experiments.round2.acoustic_rx import file_hash, receive


class AcousticRound2(unittest.TestCase):
    def test_blind_scan_unknown_offset_import_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            packet = next(packets(SEED, 1, "test"))
            source = base/"input.wav"
            cat_voice.compile_score(packet).write(source)
            x = np.pad(read_pcm(source), (3257, 12345))
            with wave.open(str(source), "wb") as f:
                f.setparams((2, 2, RATE*2, 0, "NONE", ""))
                f.writeframes(np.repeat(x, 4).tobytes())
            key = "f"*24
            result = receive(base,key,source)
            self.assertEqual(result["frames"][0]["message"],packet)
            self.assertGreater(result["frames"][0]["start_seconds"],.1)
            self.assertEqual(result["raw_sha256"],file_hash(source))
            self.assertNotEqual(result["derived_sha256"],result["raw_sha256"])
            with self.assertRaises(FileExistsError):
                receive(base,key,source)

    def test_grid_preserves_source_and_distinguishes_edits(self):
        x = np.full(BRIEF.slot*10, 19000, dtype="<i2")
        for factor, values in GRID.items():
            for v in values:
                y, meta = degrade(x,PROFILES[0],factor,v,11)
                if factor=="slot_mute":
                    self.assertEqual(np.count_nonzero(y==0), BRIEF.slot)
                    self.assertEqual(len(y),len(x))
                elif factor in ("insert","delete"):
                    self.assertEqual(len(y)-len(x), v if factor=="insert" else -v)
                elif factor=="gain_db" and v==6:
                    self.assertEqual(meta["clipped"],len(x))
                elif factor=="snr_db":
                    self.assertEqual(meta,degrade(x,PROFILES[0],factor,v,11)[1])
        self.assertTrue((x==19000).all())

    def test_context_wrong_duplicate_and_carrier(self):
        packet = next(packets(SEED,1,"test"))
        changed = dict(packet, fields=dict(packet["fields"],context=0))
        item = dict(packet=packet,carrier=PROFILES[0])
        frame = dict(carrier=PROFILES[0],message=packet)
        bad = [dict(frame,message=changed),dict(frame,carrier=PROFILES[1])]
        self.assertEqual(match([item],[frame,*bad,frame]),({0},[frame],bad))

    def test_score_conservative_and_missing(self):
        self.assertAlmostEqual(wilson(59,60)[0],.9114,places=4)
        self.assertLess(wilson(58,60)[0],.90)
        self.assertIsNone(wilson(0,0))
        rows = [dict(key=i//5,ok=i>=5,charged_seconds=10,seconds=8,symbols=8,
                     frame_bytes=20,app_bytes=12) for i in range(60)]
        r = statistics(rows,np.random.default_rng(SEED).integers(12,size=(10000,12)))
        self.assertEqual(r["goodput_Bps"],1.1)
        self.assertLess(r["lower"],r["wilson"][0])

    def test_frozen_digest_before_play(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"plan.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"digest"):
                verified_plan(root,"0"*64)
