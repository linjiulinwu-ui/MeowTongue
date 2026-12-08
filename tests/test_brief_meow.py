from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from awlp.meow_codebook import export
from awlp.meow_compact import (
    BRIEF, BRIEF_FADE, PROTECTED_BRIEF, RATE, RHYTHM, _alphabet, brief_voice, gentle_voice, header_slots,
    read_compact, recognize_slot, scan_compact, write_compact,
)
from awlp.meow_live import LiveDecoder
from awlp.modem import write_wav
from awlp.speech import message


def pcm(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")


class BriefMeowTests(unittest.TestCase):
    def test_every_symbol_is_a_contiguous_original_speed_excerpt(self):
        book = export()["brief_meow"]
        self.assertEqual(book["frames_per_symbol"], 15_840)
        self.assertEqual(book["excerpt_frames"], 10_080)
        self.assertEqual(book["excerpt_edge_fade"]["frames"], BRIEF_FADE)
        templates, features = _alphabet(BRIEF)
        for symbol in range(64):
            with self.subTest(symbol=symbol):
                recording, timing = divmod(symbol, 8)
                clip = brief_voice(recording)
                old = gentle_voice(recording)[:BRIEF.excerpt]
                np.testing.assert_array_equal(clip[BRIEF_FADE:-BRIEF_FADE], old[BRIEF_FADE:-BRIEF_FADE])
                self.assertEqual((int(clip[0]), int(clip[-1])), (0, 0))
                offset = BRIEF.offsets[timing]
                slot = np.pad(clip, (offset, BRIEF.slot - offset - clip.size))
                np.testing.assert_array_equal(templates[symbol], slot)
                self.assertEqual(recognize_slot(slot, BRIEF, features), symbol)

    def test_preview_and_aligned_packet_are_shorter_with_identical_meaning(self):
        packet = {**message("窗还开着？"), "id": 4201}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            preview, brief, rhythmic = (folder / filename for filename in ("voice.wav", "brief.wav", "rhythm.wav"))
            subprocess.run([sys.executable, "-m", "awlp.meow", "preview", str(preview),
                            "--recording", "7", "--brief"], check=True)
            np.testing.assert_array_equal(pcm(preview), brief_voice(7))
            for profile, path in ((RHYTHM, rhythmic), (BRIEF, brief)):
                write_compact(packet, path, profile=profile, compact_text=True)
                self.assertEqual(read_compact(path, profile=profile), packet)
            self.assertLess(pcm(brief).size, pcm(rhythmic).size)

    def test_scan_and_stream_accept_mixed_old_and_new_carriers_with_arbitrary_padding(self):
        original = {**message("旧载体"), "id": 4202}
        shortened = {**message("可以开窗。"), "id": 4203}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            a, b, mixed = (folder / filename for filename in ("old.wav", "new.wav", "mixed.wav"))
            write_compact(original, a, profile=RHYTHM, compact_text=True)
            write_compact(shortened, b, profile=BRIEF, compact_text=True)
            samples = np.concatenate((np.zeros(1283, dtype="<i2"), pcm(a), np.zeros(8723, dtype="<i2"), pcm(b),
                                      np.zeros(RATE // 10, dtype="<i2")))
            write_wav(mixed, samples, rate=RATE)
            expected = [("rhythmic-meow", original), ("brief-meow", shortened)]
            self.assertEqual([(frame.carrier, frame.message) for frame in scan_compact(mixed)], expected)
            receiver = LiveDecoder()
            decoded = []
            for start in range(0, samples.size, 4093):
                decoded.extend(receiver.feed(samples[start:start + 4093]))
            decoded.extend(receiver.finish())
            self.assertEqual([(frame.carrier, frame.message) for frame in decoded], expected)

    def test_protected_profile_keeps_the_same_audio_and_recovers_erased_header_and_body(self):
        profile = PROTECTED_BRIEF
        slots, refs = _alphabet(profile)
        self.assertIs(slots, _alphabet(BRIEF)[0])
        book = export()["protected_brief_meow"]
        self.assertEqual(book["preamble"], list(profile.preamble))
        self.assertEqual(book["error_correction"]["checks_per_column"], 2)
        self.assertIsNone(recognize_slot(np.zeros(profile.slot, dtype="<i2"), profile, refs))
        packet = {**message("保持原句和数字 27；传输时声音可能断开。"), "id": 4301}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "protected.wav")
            write_compact(packet, path, profile=profile, compact_text=True)
            damaged = pcm(path).copy().reshape(-1, profile.slot)
            damaged[[2, 4]] = 0
            start = header_slots(profile)
            damaged[start:start + 12] = 0
            write_wav(path, damaged.flatten(), rate=RATE)
            self.assertEqual(read_compact(path, profile=profile), packet)
            expected = [("protected-brief-meow", packet)]
            self.assertEqual([(frame.carrier, frame.message) for frame in scan_compact(path)], expected)
            receiver = LiveDecoder()
            samples = np.concatenate((np.zeros(1733, dtype="<i2"), damaged.flatten()))
            decoded = [frame for start in range(0, samples.size, 4093)
                       for frame in receiver.feed(samples[start:start + 4093])]
            decoded.extend(receiver.finish())
            self.assertEqual([(frame.carrier, frame.message) for frame in decoded], expected)

    def test_protected_brief_repairs_one_wrong_symbol_and_rejects_excess_erasure(self):
        profile = PROTECTED_BRIEF
        packet = {**message("请保留原始事件和时间"), "id": 4302}
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "frame.wav")
            write_compact(packet, path, profile=profile, compact_text=True)
            source = pcm(path).reshape(-1, profile.slot)
            slots, _ = _alphabet(profile)
            start = header_slots(profile)
            damaged = source.copy()
            damaged[start] = slots[63] if not np.array_equal(damaged[start], slots[63]) else slots[0]
            write_wav(path, damaged.flatten(), rate=RATE)
            self.assertEqual(read_compact(path, profile=profile), packet)
            for erased in (slice(start, start + 13), slice(2, 5)):
                with self.subTest(erased=erased):
                    damaged = source.copy()
                    damaged[erased] = 0
                    write_wav(path, damaged.flatten(), rate=RATE)
                    with self.assertRaisesRegex(ValueError, "passed CRC"):
                        read_compact(path, profile=profile)
