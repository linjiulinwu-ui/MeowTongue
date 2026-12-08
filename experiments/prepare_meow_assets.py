"""Rebuild the four published cat calls from the archived field recording."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import wave

import imageio_ffmpeg
import numpy as np
from scipy import ndimage, signal

RATE = 24_000
CLIPS = ((.28, 1.52), (3.70, 4.77), (6.68, 7.57), (9.43, 10.18))
QUIET = ((1.90, 3.15), (5.20, 6.30))
SOURCE_SHA256 = "fdbfa1c5d5f7f18b5713bd58d50387a008133ca5e84606757898228b3521a2ff"


def read_recording(source: Path) -> np.ndarray:
    raw = subprocess.check_output([
        imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(source),
        "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-",
    ])
    return np.frombuffer(raw, dtype="<i2").astype(float)


def denoise(pcm: np.ndarray, quiet_intervals: tuple[tuple[float, float], ...],
            edges: tuple[int, int] = (105, 7200), order: int = 2) -> np.ndarray:
    bandpass = signal.butter(order, edges, "bandpass", fs=RATE, output="sos")
    filtered = signal.sosfiltfilt(bandpass, pcm)
    settings = dict(fs=RATE, nperseg=768, noverlap=576)
    _, times, spectrum = signal.stft(filtered, **settings)
    quiet = np.logical_or.reduce([(times >= start) & (times < end) for start, end in quiet_intervals])
    power = np.abs(spectrum)**2
    noise = np.quantile(power[:, quiet], .75, axis=1, keepdims=True)
    gain = np.sqrt(np.clip(1 - 2.5 * noise / np.maximum(power, 1e-12), .0625, 1))
    gain = ndimage.gaussian_filter(gain, sigma=(.9, 1.4))
    _, cleaned = signal.istft(spectrum * gain, **settings)
    return cleaned


def save_clip(cleaned: np.ndarray, start: float, end: float, path: Path) -> dict:
    clip = cleaned[round(start * RATE):round(end * RATE)].copy()
    fade_in = np.linspace(0, 1, RATE // 100)
    fade_out = np.linspace(1, 0, RATE // 40)
    clip[:len(fade_in)] *= fade_in
    clip[-len(fade_out):] *= fade_out
    clip *= 14_000 / np.max(np.abs(clip))
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", ""))
        output.writeframes(np.rint(clip).astype("<i2").tobytes())
    return {"file": path.name, "frames": len(clip), "sha256": sha256(path.read_bytes()).hexdigest()}


def prepare(source: Path, destination: Path) -> dict:
    source_hash = sha256(source.read_bytes()).hexdigest()
    if source_hash != SOURCE_SHA256:
        raise ValueError("the reference recording's SHA-256 does not match")
    pcm = read_recording(source)
    cleaned = denoise(pcm, QUIET)

    destination.mkdir(parents=True, exist_ok=True)
    assets = [save_clip(cleaned, start, end, destination / f"meow-{index}.wav")
              for index, (start, end) in enumerate(CLIPS)]

    start, end = QUIET[-1]
    interval = slice(round(start * RATE), round(end * RATE))
    rms_change = 20 * np.log10(np.linalg.norm(cleaned[interval]) / np.linalg.norm(pcm[interval]))
    return {"source_sha256": source_hash, "sample_rate_hz": RATE, "assets": assets,
            "noise_measurement_interval_seconds": [start, end],
            "noise_rms_change_db_before_peak_normalization": round(float(rms_change), 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).parent / "assets/pleading-cat.oga")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.out), indent=2))


if __name__ == "__main__":
    main()
