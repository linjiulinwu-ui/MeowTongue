from contextlib import closing
from io import StringIO
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import tempfile
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import numpy as np

from awlp.meow_compact import PROTECTED, RATE, SHORT, write_compact
from awlp.meow_input import listen_microphone
from awlp.meow_live import BLOCK_SECONDS, PREAMBLE_SAMPLES, SEARCH_MARGIN, LiveDecoder


def packet(ident: int) -> dict:
    return {"version": 1, "id": ident, "kind": "close", "fields": {}}


def encoded(path: Path, ident: int, profile=SHORT) -> np.ndarray:
    write_compact(packet(ident), path, profile=profile)
    with closing(wave.open(str(path), "rb")) as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()


class LiveDecoderTests(unittest.TestCase):
    def test_uneven_8khz_chunks_keep_memory_bounded_and_decode_later_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp, "temp.wav")
            first = encoded(wav, 11)
            corrupted = encoded(wav, 12)
            last = encoded(wav, 13, PROTECTED)
        corrupted[6 * SHORT.slot:8 * SHORT.slot] = 0
        gap = np.zeros(RATE * 17 + 229, dtype="<i2")
        samples = np.concatenate((gap, first, corrupted, last))[::3]
        decoder = LiveDecoder(8000)
        result = []
        peak = 0
        for start in range(0, len(samples), 1913):
            result.extend(decoder.feed(samples[start:start + 1913]))
            peak = max(peak, decoder.buffered_samples)
        result.extend(decoder.finish())
        self.assertEqual([frame.message for frame in result], [packet(11), packet(13)])
        self.assertEqual([frame.carrier for frame in result], ["short-meow", "protected-meow"])
        self.assertLess(peak, PREAMBLE_SAMPLES + 2 * SEARCH_MARGIN + BLOCK_SECONDS * RATE)

    def test_cli_flushes_complete_frame_while_input_pipe_stays_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            samples = encoded(Path(tmp, "send.wav"), 121)
        command = [sys.executable, "-m", "awlp.meow", "listen-live", "--pcm", "-"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            assert child.stdin is not None and child.stdout is not None
            output = Queue()
            reader = Thread(target=lambda: output.put(child.stdout.readline()), daemon=True)
            reader.start()
            try:
                child.stdin.write(samples.tobytes())
                child.stdin.flush()
                received = json.loads(output.get(timeout=10))
                self.assertIsNone(child.poll())
                self.assertEqual(received["message"], packet(121))
            finally:
                child.stdin.close()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()

    def test_microphone_overflow_resets_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp, "temp.wav")
            first = encoded(wav, 20)
            second = encoded(wav, 21, PROTECTED)
        block = RATE // 4
        chunks = iter([
            *((first[start:start + block].tobytes(), False) for start in range(0, RATE * 3, block)),
            *((second[start:start + block].tobytes(), start == 0) for start in range(0, len(second), block)),
        ])

        class Device:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, frames):
                try:
                    return next(chunks)
                except StopIteration:
                    raise KeyboardInterrupt from None

        module = SimpleNamespace(
            RawInputStream=lambda **_: Device(), PortAudioError=OSError,
            query_devices=lambda *args: {"default_samplerate": RATE},
        )
        output, diagnostics = StringIO(), StringIO()
        with patch.dict(sys.modules, sounddevice=module):
            listen_microphone(output, diagnostics, "0", None)
        self.assertIn("input gap", diagnostics.getvalue())
        result = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([frame["message"] for frame in result], [packet(21)])
        self.assertEqual(result[0]["start_seconds"], 3.0)
