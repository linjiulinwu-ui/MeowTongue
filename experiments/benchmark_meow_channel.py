"""Compare full frames across a reproducible narrowband G.711 channel."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import tempfile
import wave

import imageio_ffmpeg
import numpy as np
from scipy import signal

from awlp.meow_compact import MeowProfile, RATE, SHORT, STANDARD, read_compact, write_compact
from awlp.modem import write_wav

CAPTURE_RATE = 8000
LEADING = 5203
TRAILING = 8000
SNRS = (0, 5, 10, 16, 22)
SEEDS = (391, 815)
DRIFTS = (120, -120)


def mulaw_roundtrip(samples: np.ndarray, ffmpeg: str) -> np.ndarray:
    base = [ffmpeg, "-hide_banner", "-v", "error"]
    prefix = ["-ar", str(CAPTURE_RATE), "-ac", "1"]
    wire = subprocess.run([*base, "-f", "s16le", *prefix, "-i", "pipe:0", "-f", "mulaw", "pipe:1"],
                          input=samples.tobytes(), check=True, capture_output=True).stdout
    result = subprocess.run([*base, "-f", "mulaw", *prefix, "-i", "pipe:0", "-f", "s16le", "pipe:1"],
                            input=wire, check=True, capture_output=True).stdout
    return np.frombuffer(result, dtype="<i2")


def capture(narrowband: np.ndarray, snr: int, seed: int, clock_ppm: int, ffmpeg: str) -> np.ndarray:
    padded = np.pad(narrowband, (LEADING, TRAILING)) * .35
    positions = np.arange(0, padded.size, 1 + clock_ppm / 1_000_000)
    received = np.interp(positions, np.arange(padded.size), padded)
    sigma = .35 * np.sqrt(np.mean(narrowband**2)) * 10**(-snr / 20)
    noisy = received + np.random.default_rng(seed).normal(0, sigma, received.size)
    samples = np.clip(np.rint(noisy), -32768, 32767).astype("<i2")
    return mulaw_roundtrip(samples, ffmpeg)


def bandlimit(samples: np.ndarray) -> np.ndarray:
    sos = signal.butter(4, (300, 3400), fs=RATE, btype="bandpass", output="sos")
    return signal.resample_poly(signal.sosfiltfilt(sos, samples), 1, 3)


def measure(packet: dict, profile: MeowProfile, paths: tuple[Path, Path], ffmpeg: str) -> dict:
    sent, received = paths
    write_compact(packet, sent, profile=profile)
    if read_compact(sent, profile=profile) != packet:
        raise ValueError("clean frame failed")
    with wave.open(str(sent), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(float)
    narrowband = bandlimit(samples)
    results = []
    for snr in SNRS:
        for seed, clock in zip(SEEDS, DRIFTS, strict=True):
            write_wav(received, capture(narrowband, snr, seed, clock, ffmpeg), rate=CAPTURE_RATE)
            try:
                decoded = read_compact(received, profile=profile)
            except ValueError:
                received_ok = False
            else:
                if decoded != packet:
                    raise ValueError("decoder accepted a different message")
                received_ok = True
            results.append({"snr_db": snr, "seed": seed, "clock_ppm": clock, "recovered": received_ok})
    return {"seconds": round(samples.size / RATE, 2), "captures": results}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=root / "experiments/results/wordnet-dev2.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    version = subprocess.check_output([ffmpeg, "-version"], encoding="utf-8").splitlines()[0]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    measurements = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        paths = Path(tmp, "sent.wav"), Path(tmp, "capture.wav")
        for exchange in source["demonstration"]["exchanges"]:
            for field in ("question", "reply"):
                for name, timing in (("meow", STANDARD), ("short-meow", SHORT)):
                    measurements.append({"case": exchange["example"], "turn": field, "carrier": name,
                                         **measure(exchange[field], timing, paths, ffmpeg)})
    result = {"environment": {"python": platform.python_version(), "system": platform.system(),
                              "numpy": np.__version__, "ffmpeg": version},
              "channel": {"rate": CAPTURE_RATE, "band_hz": [300, 3400], "gain": .35,
                          "leading_samples": LEADING, "trailing_samples": TRAILING,
                          "codec": "G.711 mu-law", "snr_reference": "unpadded filtered frame"},
              "measurements": measurements}
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
