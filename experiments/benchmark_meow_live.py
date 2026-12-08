"""Feed an existing cat dialogue as uneven PCM chunks and measure live recovery."""
import argparse
import json
from pathlib import Path
import platform
from time import perf_counter
import wave

import imageio_ffmpeg
import numpy as np

from awlp.meow_compact import RATE
from awlp.meow_live import LiveDecoder
from benchmark_meow_channel import CAPTURE_RATE, bandlimit, capture


def measure(pcm: np.ndarray, rate: int, block: int, expected: list[dict]) -> dict:
    decoder = LiveDecoder(rate)
    frames = []
    delays = []
    peak = 0
    started = perf_counter()
    for start in range(0, len(pcm), block):
        part = pcm[start:start + block]
        result = decoder.feed(part)
        frames.extend(result)
        consumed = (start + len(part)) / rate
        delays.extend(consumed - frame.end_seconds for frame in result)
        peak = max(peak, decoder.buffered_samples)
    before_eof = len(frames)
    frames.extend(decoder.finish())
    if [frame.message for frame in frames] != expected:
        raise ValueError("unexpected live decoding transcript")
    return {
        "rate": rate, "block_samples": block, "audio_seconds": round(len(pcm) / rate, 3),
        "processing_seconds": round(perf_counter() - started, 4),
        "frames": len(frames), "frames_before_eof": before_eof,
        "peak_retained_pcm_bytes": peak * 2,
        "max_observed_extra_audio_seconds": round(max(delays, default=0), 4),
        "ids": [frame.message["id"] for frame in frames],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", type=Path, help="a directory produced by dialogue_demo.py")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    truth = json.loads((args.demo / "decoded.json").read_text(encoding="utf-8"))
    messages = [turn[role] for turn in truth for role in ("question", "reply")]
    with wave.open(str(args.demo / "dialogue.wav"), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("expected mono 24 kHz PCM16")
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    snr, seed, ppm = 15, 391, 120
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    noisy = capture(bandlimit(pcm.astype(float)), snr, seed, ppm, ffmpeg)
    report = {
        "environment": {"system": platform.system(), "python": platform.python_version()},
        "clean": measure(pcm, RATE, 3479, messages),
        "g711": {**measure(noisy, CAPTURE_RATE, 1913, messages),
                 "snr_db": snr, "seed": seed, "clock_ppm": ppm},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
