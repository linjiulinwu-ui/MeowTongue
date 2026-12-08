"""Compare natural-speed and short cat carriers for exact message recovery."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import tempfile
import wave

import imageio_ffmpeg
import numpy as np

from awlp.meow_compact import COMPACT_PROFILES, NATURAL_CALLS, RATE, gentle_voice, read_compact, write_compact
from awlp.meow import _read_voice
from awlp.modem import write_wav
from benchmark_meow_channel import CAPTURE_RATE, DRIFTS, SEEDS, bandlimit, capture
from prepare_natural_meows import prepare

SNRS = (10, 16)


def high_band_fraction(pcm: np.ndarray) -> float:
    power = np.abs(np.fft.rfft(pcm)) ** 2
    frequencies = np.fft.rfftfreq(pcm.size, 1 / RATE)
    return float(power[frequencies >= 2100].sum() / power.sum())


def measure_gentle_calls() -> list[dict]:
    measures = []
    for index in range(NATURAL_CALLS):
        original, gentle = _read_voice(index), gentle_voice(index)
        original_fraction, gentle_fraction = map(high_band_fraction, (original, gentle))
        measures.append({
            "recording": index,
            "samples": gentle.size,
            "natural_peak_pcm": round(int(abs(original).max()) * 10_000 / 14_000),
            "gentle_peak_pcm": int(abs(gentle).max()),
            "original_fraction_above_2100_hz": original_fraction,
            "gentle_fraction_above_2100_hz": gentle_fraction,
            "high_band_fraction_change_db": round(10 * np.log10(gentle_fraction / original_fraction), 2),
        })
    return measures


def trials(packet: dict, carrier: str, audio: Path, received: Path, ffmpeg: str, *,
           dense: bool = False) -> dict:
    profile = COMPACT_PROFILES[carrier]
    write_compact(packet, audio, profile=profile, compact_text=True, dense_logic=dense)
    if read_compact(audio, profile=profile) != packet:
        raise ValueError("clean recovery changed the original message")
    with wave.open(str(audio), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(float)
    narrow = bandlimit(samples)
    results = []
    for snr in SNRS:
        for seed, drift in zip(SEEDS, DRIFTS, strict=True):
            write_wav(received, capture(narrow, snr, seed, drift, ffmpeg), rate=CAPTURE_RATE)
            try:
                decoded = read_compact(received, profile=profile)
            except ValueError:
                success = False
            else:
                if decoded != packet:
                    raise ValueError("decoder accepted changed content")
                success = True
            results.append({"snr_db": snr, "seed": seed, "drift_ppm": drift, "exact": success})
    return {"seconds": round(samples.size / RATE, 2), "clean_exact": True, "captures": results}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--demo", type=Path, help="keep the first clean WAV of the new carrier")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--gentle", action="store_true", help="compare gentle and plain original-speed carriers")
    comparison.add_argument("--rhythmic", action="store_true", help="compare rhythmic and fixed-length gentle calls")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.demo:
        args.demo.parent.mkdir(parents=True, exist_ok=True)
    cases = json.loads((root / "experiments/results/compact-text-dev12.json").read_text(encoding="utf-8"))["cases"]
    cases.append({"name": "logic-question", "message": json.loads(
        (root / "examples/logic/question.json").read_text(encoding="utf-8"))})
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    measurements = []
    carriers = ("natural-meow", "gentle-meow") if args.gentle else ("short-meow", "natural-meow")
    if args.rhythmic:
        carriers = ("gentle-meow", "rhythmic-meow")
    with tempfile.TemporaryDirectory(dir=args.out.parent) as folder:
        work = Path(folder)
        cleaning = prepare(root / "experiments/assets", work)
        for entry in cleaning:
            for clip in entry["clips"]:
                if (work / clip["file"]).read_bytes() != (root / "src/awlp/assets" / clip["file"]).read_bytes():
                    raise ValueError(f"published call differs from rebuilt clip: {clip['file']}")
        for index, case in enumerate(cases):
            comparison = {"name": case["name"], "message": case["message"], "carriers": {}}
            for carrier in carriers:
                audio = args.demo if index == 0 and carrier == carriers[-1] and args.demo else work / "sent.wav"
                comparison["carriers"][carrier] = trials(
                    case["message"], carrier, audio, work / "g711.wav", ffmpeg, dense=args.rhythmic)
            measurements.append(comparison)
    environment = {"python": platform.python_version(), "system": platform.system(), "numpy": np.__version__,
                   "ffmpeg": subprocess.check_output([ffmpeg, "-version"], encoding="utf-8").splitlines()[0]}
    channel = {"sample_rate_hz": CAPTURE_RATE, "band_hz": [300, 3400], "codec": "G.711 mu-law"}
    result = {"environment": environment, "channel": channel, "cleanup": cleaning, "cases": measurements}
    if args.gentle:
        result["gentle_calls"] = measure_gentle_calls()
    if args.rhythmic:
        result["encoding_options"] = ["compact text", "dense logic"]
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
