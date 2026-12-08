import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

from awlp.meow import _read_voice
from awlp.meow_codebook import export
from awlp.meow_compact import (
    GENTLE, NATURAL, NATURAL_CALLS, RATE, RHYTHM, SYNC_STEP, _alphabet, _recognize, gentle_voice,
    compact_pcm, read_compact, recognize_slot, scan_compact, write_compact,
)
from awlp.meow_live import LiveDecoder
from awlp.modem import write_wav
from awlp.speech import content, message


class NaturalMeowTests(unittest.TestCase):
    def test_every_symbol_uses_one_unstretched_recording(self):
        slots, references = _alphabet(NATURAL)
        for index in range(NATURAL_CALLS):
            original = _read_voice(index).astype(float)
            expected = np.rint(original * (10_000 / 14_000)).astype("<i2")
            for timing, offset in enumerate(NATURAL.offsets):
                symbol = index * len(NATURAL.offsets) + timing
                clip = np.pad(expected, (offset, NATURAL.slot - offset - len(expected)))
                np.testing.assert_array_equal(slots[symbol], clip)
                self.assertEqual(_recognize(clip, references), symbol)

    def test_cli_wav_scan_and_stream_recover_the_same_message(self):
        text = "若還有雨，就等。🐈"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "natural.wav")
            command = [sys.executable, "-m", "awlp.meow"]
            subprocess.run([*command, "say", str(path), "--text", text, "--carrier", "natural-meow",
                            "--compact-text"], check=True)
            scanned = json.loads(subprocess.check_output([*command, "scan", str(path)]))
            self.assertEqual(scanned["carrier"], "natural-meow")
            self.assertEqual(content(scanned["message"]), text)
            with wave.open(str(path), "rb") as wav:
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            stream = LiveDecoder()
            heard = []
            for offset in range(0, pcm.size, 8192):
                heard.extend(stream.feed(pcm[offset:offset + 8192]))
            self.assertEqual([frame.message for frame in heard], [scanned["message"]])

    def test_wav_and_streaming_receivers_correct_clock_error_in_long_frames(self):
        original = message("收到。等門磁為 open 再進去。🐈\r\nTime 17:35.")
        original["id"] = 3922846753
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "sent.wav")
            write_compact(original, path, profile=NATURAL, compact_text=True)
            with wave.open(str(path), "rb") as wav:
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            for drift in (-160, 140):
                with self.subTest(drift=drift):
                    positions = np.arange(0, pcm.size - 1, 1 + drift / 1_000_000)
                    interpolated = np.interp(positions, np.arange(pcm.size), pcm)
                    stopped = np.pad(np.rint(interpolated).astype("<i2"), (15_600, RATE))
                    capture = Path(directory, "heard.wav")
                    write_wav(capture, stopped, rate=RATE)
                    self.assertEqual(read_compact(capture, profile=NATURAL), original)
                    stream = LiveDecoder(RATE)
                    heard = []
                    peak = 0
                    for offset in range(0, stopped.size, 8731):
                        heard.extend(stream.feed(stopped[offset:offset + 8731]))
                        peak = max(peak, stream.buffered_samples)
                    self.assertEqual([frame.message for frame in heard], [original])
                    self.assertLess(peak, 4 * RATE)
                    self.assertEqual(stream.finish(), [])


class GentleMeowTests(unittest.TestCase):
    def test_each_symbol_uses_one_softer_recording(self):
        slots, references = _alphabet(GENTLE)
        published = export()["gentle_meow"]
        self.assertEqual(published["preamble"], list(GENTLE.preamble))
        for index, recording in enumerate(published["recordings"]):
            self.assertEqual(recording["number"], index)
            original = _read_voice(index)
            clip = gentle_voice(index)
            self.assertEqual(clip.size, original.size)
            self.assertEqual(int(np.max(np.abs(clip))), published["filter"]["peak_pcm"])
            self.assertEqual((clip[0], clip[-1]), (0, 0))
            frequency = np.fft.rfftfreq(clip.size, 1 / RATE) >= 2100
            original_power = np.abs(np.fft.rfft(original)) ** 2
            softened_power = np.abs(np.fft.rfft(clip)) ** 2
            self.assertLess(softened_power[frequency].sum() / softened_power.sum(),
                            original_power[frequency].sum() / original_power.sum() / 10)
            for timing, offset in enumerate(published["offsets"]):
                symbol = index * len(GENTLE.offsets) + timing
                expected = np.pad(clip, (offset, GENTLE.slot - offset - clip.size))
                np.testing.assert_array_equal(slots[symbol], expected)
                self.assertEqual(_recognize(expected, references), symbol)

    def test_preview_and_mixed_scan_and_stream(self):
        payloads = [
            {**message("窗还开着吗？"), "id": 2001},
            {**message("还开着。"), "id": 2002},
        ]
        command = [sys.executable, "-m", "awlp.meow"]
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory, "preview.wav")
            subprocess.run([*command, "preview", str(preview)], check=True)
            with wave.open(str(preview), "rb") as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, RATE))
                self.assertEqual(wav.readframes(wav.getnframes()), gentle_voice(3).tobytes())

            tracks = []
            for packet, profile in zip(payloads, (GENTLE, NATURAL), strict=True):
                path = Path(directory, f"{packet['id']}.wav")
                write_compact(packet, path, profile=profile, compact_text=True)
                self.assertEqual(read_compact(path, profile=profile), packet)
                if profile is GENTLE:
                    with self.assertRaisesRegex(ValueError, "passed CRC"):
                        read_compact(path, profile=NATURAL)
                with wave.open(str(path), "rb") as wav:
                    tracks.append(np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2"))
            continuous = np.concatenate((np.zeros(RATE // 3, dtype="<i2"), tracks[0],
                                         np.zeros(RATE // 3, dtype="<i2"), tracks[1]))
            path = Path(directory, "mixed.wav")
            write_wav(path, continuous, rate=RATE)
            expected = list(zip(("gentle-meow", "natural-meow"), payloads, strict=True))
            scanned = [json.loads(line) for line in subprocess.check_output(
                [*command, "scan", str(path)], text=True, encoding="utf-8").splitlines()]
            self.assertEqual([(frame["carrier"], frame["message"]) for frame in scanned], expected)
            stream = LiveDecoder()
            heard = []
            for offset in range(0, continuous.size, 8192):
                heard.extend(stream.feed(continuous[offset:offset + 8192]))
            self.assertEqual([(frame.carrier, frame.message) for frame in heard], expected)


class RhythmicMeowTests(unittest.TestCase):
    def test_fallback_recognizes_a_call_after_harmonic_attenuation(self):
        slots, references = _alphabet(RHYTHM)
        original = slots[0, :RHYTHM.analysis_samples]
        bins = np.fft.rfftfreq(original.size, 1 / RATE)
        spectrum = np.fft.rfft(original) * np.where(bins > 1300, .15, 1)
        filtered = np.rint(np.fft.irfft(spectrum, n=original.size)).astype("<i2")
        with self.assertRaises(ValueError):
            _recognize(filtered, references)
        self.assertEqual(recognize_slot(filtered, RHYTHM, references), 0)
        with self.assertRaises(ValueError):
            recognize_slot(np.zeros_like(filtered), RHYTHM, references)

    def test_twenty_millisecond_timing_step_can_pass_the_full_crc(self):
        report = Path(__file__).resolve().parents[1] / "experiments/results/compact-open-dev32.json"
        hello = json.loads(report.read_text(encoding="utf-8"))["matched_frames"][0]["message"]
        clean = b"".join(compact_pcm(hello, profile=RHYTHM, dense_logic=True, compact_open=True))
        padded = np.pad(np.frombuffer(clean, dtype="<i2"), (8723, RATE))
        offset = round(RATE * 5.73)
        captured = np.concatenate((padded[:offset], np.zeros(RATE // 50, dtype="<i2"), padded[offset:]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "shifted.wav")
            write_wav(path, captured, rate=RATE)
            self.assertEqual(read_compact(path, profile=RHYTHM), hello)
            self.assertEqual([frame.message for frame in scan_compact(path)], [hello])
        receiver = LiveDecoder()
        result = []
        for offset in range(0, captured.size, 7691):
            result.extend(receiver.feed(captured[offset:offset + 7691]))
        result.extend(receiver.finish())
        self.assertEqual([frame.message for frame in result], [hello])

    def test_all_rhythmic_symbols_preserve_the_whole_recording(self):
        profile = export()["rhythmic_meow"]
        slots, references = _alphabet(RHYTHM)
        for symbol, span in enumerate(profile["frames_by_symbol"]):
            recording, timing = divmod(symbol, 8)
            clip = gentle_voice(recording)
            delay = profile["offsets"][timing]
            tail = span - delay - clip.size
            self.assertTrue(profile["minimum_tail_frames"] <= tail < profile["minimum_tail_frames"] + SYNC_STEP)
            self.assertEqual(span, RHYTHM.call_samples(symbol))
            self.assertGreater(span, profile["decision_frames"])
            self.assertEqual(span % profile["length_quantum_frames"], 0)
            np.testing.assert_array_equal(slots[symbol, :span], np.pad(clip, (delay, tail)))
            self.assertEqual(_recognize(slots[symbol, :profile["decision_frames"]], references), symbol)

    def test_shorter_wav_keeps_its_final_tail_and_adjacent_frame_boundary(self):
        original = {**message("先等一会儿。"), "id": 85343}
        reply = {**message("已经等到了。"), "id": 85344}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request, response, baseline = (root / name for name in ("sent.wav", "reply.wav", "baseline.wav"))
            write_compact(original, request, profile=RHYTHM, compact_text=True)
            write_compact(original, baseline, profile=GENTLE, compact_text=True)
            write_compact(reply, response, profile=GENTLE, compact_text=True)
            self.assertLess(request.stat().st_size, baseline.stat().st_size)
            self.assertEqual(read_compact(request, profile=RHYTHM), original)

            with wave.open(str(request), "rb") as wav:
                first = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            with wave.open(str(response), "rb") as wav:
                second = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            truncated = root / "truncated.wav"
            split = len(first) - RATE // 20
            write_wav(truncated, first[:split], rate=RATE)
            with self.assertRaisesRegex(ValueError, "passed CRC"):
                read_compact(truncated, profile=RHYTHM)
            stream = LiveDecoder()
            for start in range(0, split, 8113):
                self.assertEqual(stream.feed(first[start:min(start + 8113, split)]), [])
            heard = stream.feed(np.concatenate((first[split:], second[:8000])))
            self.assertEqual([frame.message for frame in heard], [original])
            for start in range(8000, len(second), 8113):
                heard.extend(stream.feed(second[start:start + 8113]))
            expected = [("rhythmic-meow", original), ("gentle-meow", reply)]
            self.assertEqual([(frame.carrier, frame.message) for frame in heard], expected)

            adjacent = root / "adjacent.wav"
            write_wav(adjacent, np.concatenate((first, second)), rate=RATE)
            scanned = list(scan_compact(adjacent))
            self.assertEqual([(frame.carrier, frame.message) for frame in scanned], expected)
            self.assertAlmostEqual(scanned[0].end_seconds, scanned[1].start_seconds, delta=.005)
