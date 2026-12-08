"""Replay identical messages with missing or misidentified cat calls."""
import argparse
import json
from pathlib import Path
import platform
import tempfile
import wave

import imageio_ffmpeg
import numpy as np

from awlp.meow_compact import MeowProfile, PROTECTED, RATE, SHORT, _alphabet, read_compact, write_compact
from awlp.modem import write_wav
from benchmark_meow_channel import CAPTURE_RATE, DRIFTS, SEEDS, bandlimit, capture


def accepted(path: Path, profile: MeowProfile, original: dict) -> bool:
    try:
        recovered = read_compact(path, profile=profile)
    except ValueError:
        return False
    if recovered != original:
        raise ValueError("accepted content differs from its source")
    return True


def measure(packet: dict, profile: MeowProfile, work: Path, ffmpeg: str,
            output: Path | None = None) -> dict:
    sent, capture_path = work / "sent.wav", work / "capture.wav"
    write_compact(packet, sent, profile=profile)
    if not accepted(sent, profile, packet):
        raise ValueError("clean recording did not decode")
    with wave.open(str(sent), "rb") as source:
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2").copy()
    slot = profile.slot
    start = (7 if profile.protected else 5) * slot
    recordings = []
    for count in (1, 6, 12, 13):
        erased = samples.copy()
        erased[start:start + count * slot] = 0
        write_wav(capture_path, erased, rate=RATE)
        recordings.append({"condition": "erasure_burst", "count": count,
                           "recovered": accepted(capture_path, profile, packet)})
        if count == 12 and output is not None:
            output.mkdir(parents=True, exist_ok=True)
            write_wav(output / "original.wav", samples, rate=RATE)
            write_wav(output / "erased.wav", erased, rate=RATE)
            result = read_compact(capture_path, profile=profile)
            (output / "decoded.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
    slots, _ = _alphabet(profile)
    replaced = samples.copy()
    current = replaced[start:start + slot]
    current[:] = slots[1] if np.array_equal(current, slots[0]) else slots[0]
    write_wav(capture_path, replaced, rate=RATE)
    recordings.append({"condition": "wrong_symbol", "count": 1,
                       "recovered": accepted(capture_path, profile, packet)})
    narrowband = bandlimit(samples.astype(float))
    for snr in (5, 10):
        for seed, clock in zip(SEEDS, DRIFTS, strict=True):
            write_wav(capture_path, capture(narrowband, snr, seed, clock, ffmpeg), rate=CAPTURE_RATE)
            recordings.append({"condition": "g711", "snr_db": snr, "seed": seed,
                               "clock_ppm": clock, "recovered": accepted(capture_path, profile, packet)})
    return {"audio_seconds": round(samples.size / RATE, 2), "trial_results": recordings}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root / "experiments/results/natural-intent-dev6.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--demo-dir", type=Path)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as folder:
        for kind in ("received", "answer"):
            for carrier, profile in (("short-meow", SHORT), ("protected-meow", PROTECTED)):
                output = args.demo_dir if profile.protected and kind == "received" else None
                results.append({"kind": kind, "carrier": carrier,
                                **measure(source[kind], profile, Path(folder), ffmpeg, output)})
    report = {
        "environment": {"system": platform.system(), "python": platform.python_version()},
        "source": args.source.name, "results": results,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
