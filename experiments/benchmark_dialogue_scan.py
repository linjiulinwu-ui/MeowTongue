"""Measure recovery of a complete dialogue WAV under specified capture conditions."""
import argparse
import json
from pathlib import Path
import platform
import tempfile
from time import perf_counter
import wave

import imageio_ffmpeg
import numpy as np

from awlp.meow_compact import RATE, scan_compact
from awlp.modem import write_wav
from benchmark_meow_channel import CAPTURE_RATE, LEADING, TRAILING, bandlimit, capture


def measure(path: Path, expected: list[dict]) -> dict:
    start = perf_counter()
    decoded = list(scan_compact(path))
    elapsed = perf_counter() - start
    with wave.open(str(path), "rb") as wav:
        seconds = wav.getnframes() / wav.getframerate()
    if [frame.message for frame in decoded] != expected:
        raise ValueError("the recovered transcript differs from the expected messages")
    return {
        "audio_seconds": round(seconds, 3), "processing_seconds": round(elapsed, 4),
        "recovered": [{"id": frame.message["id"], "start_seconds": frame.start_seconds,
                       "end_seconds": frame.end_seconds} for frame in decoded],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", type=Path, help="dialogue_demo.py output directory")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = args.demo / "dialogue.wav"
    truth = json.loads((args.demo / "decoded.json").read_text(encoding="utf-8"))
    messages = [turn[role] for turn in truth for role in ("question", "reply")]
    durations = [round(turn[f"{role}_seconds"] * RATE)
                 for turn in truth for role in ("question", "reply")]
    damaged_index = 2
    clean = measure(source, messages)
    with wave.open(str(source), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("expected the 24 kHz dialogue demo WAV")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").copy()
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        path = Path(temp) / "capture.wav"
        noisy = capture(bandlimit(samples.astype(float)), 15, 391, 120, ffmpeg)
        write_wav(path, noisy, rate=CAPTURE_RATE)
        simulated = measure(path, messages)
        start = sum(durations[:damaged_index]) + damaged_index * (RATE // 3)
        # Erase one second inside the question, leaving its opening and output length intact.
        second = start + durations[damaged_index] // 2
        samples[second:second + RATE] = 0
        write_wav(path, samples, rate=RATE)
        damaged = measure(path, messages[:damaged_index] + messages[damaged_index + 1:])
    report = {
        "environment": {"system": platform.system(), "python": platform.python_version()},
        "clean": clean,
        "simulated": {**simulated, "band_hz": [300, 3400], "codec": "G.711 mu-law", "rate": CAPTURE_RATE,
                      "snr_db": 15, "seed": 391, "clock_ppm": 120, "leading_samples": LEADING,
                      "trailing_samples": TRAILING},
        "erased": {**damaged, "damaged_frame_id": messages[damaged_index]["id"], "erased_seconds": 1},
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
