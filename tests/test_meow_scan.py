import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from awlp import codec
from awlp.logic_dialogue import BINDINGS_DELTA, SESSION
from awlp.meow_compact import RATE, SCAN_BLOCK, SHORT, STANDARD, scan_compact, write_compact
from awlp.modem import write_wav
from awlp.speech import message


def pcm(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()


class MeowScanTests(unittest.TestCase):
    def test_recovers_mixed_carriers_and_skips_a_corrupted_frame(self):
        packets = [{"version": 1, "id": index, "kind": "close", "fields": {}} for index in (10, 11, 12)]
        with tempfile.TemporaryDirectory() as tmp:
            recording = Path(tmp, "recording.wav")
            parts = []
            for profile, packet in zip((STANDARD, SHORT, SHORT), packets, strict=True):
                write_compact(packet, recording, profile=profile)
                parts.append(pcm(recording))
            middle = parts[1]
            middle[7 * SHORT.slot:8 * SHORT.slot] = 0
            # The first preamble straddles a scan boundary. The final packet has no trailing silence.
            prefix = np.zeros(SCAN_BLOCK - RATE // 3 + 137, dtype="<i2")
            track = np.concatenate([prefix, *parts])
            write_wav(recording, track, rate=RATE)
            decoded = list(scan_compact(recording))
        self.assertEqual([frame.message for frame in decoded], [packets[0], packets[2]])
        self.assertEqual([frame.carrier for frame in decoded], ["meow", "short-meow"])
        self.assertAlmostEqual(decoded[0].start_seconds, prefix.size / RATE, delta=.012)
        self.assertAlmostEqual(decoded[-1].end_seconds, track.size / RATE, delta=.012)

    def test_cli_exports_a_late_stereo_frame_and_captions(self):
        packet = message("晚安\r\n小猫")
        with tempfile.TemporaryDirectory() as tmp:
            wav, srt = Path(tmp, "recording.wav"), Path(tmp, "recording.srt")
            write_compact(packet, wav, profile=SHORT)
            samples = np.pad(pcm(wav), (RATE * 13 + 327, RATE // 3))[::3]
            with wave.open(str(wav), "wb") as output:
                output.setparams((2, 2, 8000, 0, "NONE", ""))
                output.writeframes(np.repeat(samples, 2).astype("<i2").tobytes())
            command = [sys.executable, "-m", "awlp.meow", "scan", str(wav), "--srt", str(srt)]
            frames = subprocess.check_output(command).splitlines()
            self.assertEqual(len(frames), 1)
            self.assertEqual(json.loads(frames[0])["message"], packet)
            self.assertIn("晚安 小猫", srt.read_text(encoding="utf-8"))

    def test_silence_produces_no_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp, "silence.wav")
            write_wav(wav, np.zeros(15 * RATE, dtype="<i2"), rate=RATE)
            self.assertEqual(list(scan_compact(wav)), [])

    def test_scan_restores_a_delta_only_after_its_base(self):
        original = {"version": 1, "id": 15, "kind": "ack", "fields": {
            SESSION: 12, "context": 14, "state": "bindings",
            "value": {"rows": [{"bind": {"?x": "lab"}, "state": "unknown", "need": [["closed", "lab"]]}]},
        }}
        new_row = {"state": "true", "support": ["f1"]}
        full = {**original, "id": 17, "fields": {**original["fields"], "context": 16,
                "value": {"rows": [{"bind": {"?x": "lab"}, **new_row}]}}}
        delta = {**full, "fields": {**full["fields"], "state": BINDINGS_DELTA, "value": {
            "base": 15, "rows": [[0, new_row]], "crc32": codec.encode(full)[-4:].hex(),
        }}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            audio = folder / "dialogue.wav"
            waveforms = {}
            for label, packet in (("base", original), ("delta", delta)):
                path = folder / f"{label}.wav"
                write_compact(packet, path, profile=SHORT, dense_logic=True, compact_bindings=True)
                waveforms[label] = pcm(path)
            gap = np.zeros(RATE // 2, dtype="<i2")
            write_wav(audio, np.concatenate([waveforms["delta"], gap, waveforms["base"], gap, waveforms["delta"]]),
                      rate=RATE)
            result = subprocess.check_output([sys.executable, "-m", "awlp.meow", "scan", str(audio),
                                              "--expand-dialogue"])
            frames = list(map(json.loads, result.splitlines()))
        self.assertEqual([frame["message"] for frame in frames], [delta, original, full])
        self.assertEqual(frames[0]["delta_error"], "base-unavailable")
        self.assertEqual(frames[2]["wire_message"], delta)
