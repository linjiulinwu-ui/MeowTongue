"""Replay a mixed-carrier recording through the streaming receive path."""
import argparse
import json
from pathlib import Path
import platform
from time import perf_counter

import imageio_ffmpeg
import numpy as np

from awlp.meow_compact import COMPACT_PROFILES, RATE, compact_pcm
from awlp.meow_live import LiveDecoder
from awlp.modem import write_wav
from benchmark_meow_channel import CAPTURE_RATE, DRIFTS, SEEDS, bandlimit, capture

SNRS = (10, 16)
CHUNKS = (1913, 317, 2048, 863)


def measure(pcm: np.ndarray, expected: list[tuple[str, dict]]) -> dict:
    decoder = LiveDecoder(CAPTURE_RATE)
    frames = []
    peak = position = chunk = 0
    started = perf_counter()
    while position < pcm.size:
        stop = min(pcm.size, position + CHUNKS[chunk % len(CHUNKS)])
        frames.extend(decoder.feed(pcm[position:stop]))
        peak = max(peak, decoder.buffered_samples)
        position, chunk = stop, chunk + 1
    delivered = len(frames)
    frames.extend(decoder.finish())
    for frame in frames:
        if (frame.carrier, frame.message) not in expected:
            raise ValueError("unexpected message or carrier accepted during the replay")
    ids = [frame.message["id"] for frame in frames]
    if len(ids) != len(set(ids)):
        raise ValueError("stream delivered one frame more than once")
    return {"input_seconds": round(pcm.size / CAPTURE_RATE, 3),
            "processing_seconds": round(perf_counter() - started, 4),
            "peak_retained_bytes": peak * 2, "exact_before_eof": delivered,
            "decoded_ids": ids, "time_ranges": [[round(frame.start_seconds, 3), round(frame.end_seconds, 3)]
                                               for frame in frames]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--demo", type=Path, help="keep the first 8 kHz received WAV")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "experiments/results"
    texts = json.loads((root / "compact-text-dev12.json").read_text(encoding="utf-8"))["cases"]
    actions = json.loads((root / "guarded-actions-dev14.json").read_text(encoding="utf-8"))["exchanges"]
    expected = [("short-meow", texts[0]["message"]), ("natural-meow", texts[2]["message"]),
                ("natural-meow", actions[0]["request"]), ("protected-meow", texts[1]["message"])]
    segments = []
    for carrier, message in expected:
        wire = b"".join(compact_pcm(message, profile=COMPACT_PROFILES[carrier], compact_text=True))
        segments.extend((np.frombuffer(wire, dtype="<i2"), np.zeros(10770, dtype="<i2")))
    narrow = bandlimit(np.concatenate(segments).astype(float))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    results = []
    for snr in SNRS:
        for seed, drift in zip(SEEDS, DRIFTS, strict=True):
            received = capture(narrow, snr, seed, drift, ffmpeg)
            if not results and args.demo:
                args.demo.parent.mkdir(parents=True, exist_ok=True)
                write_wav(args.demo, received, rate=CAPTURE_RATE)
            results.append({"snr_db": snr, "seed": seed, "clock_ppm": drift,
                            **measure(received, expected)})
    report = {"environment": {"python": platform.python_version(), "system": platform.system(),
                              "numpy": np.__version__},
              "channel": {"codec": "G.711 mu-law", "sample_rate": CAPTURE_RATE, "band_hz": [300, 3400],
                          "uneven_chunk_samples": CHUNKS},
              "frames": [{"carrier": carrier, "message": message} for carrier, message in expected],
              "trials": results}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
