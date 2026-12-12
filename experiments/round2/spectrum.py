"""Inspect the actual published WAV files and regenerate the 16 dictionary recordings."""
from pathlib import Path
import shutil
import subprocess
import sys
import wave

import numpy as np

from . import ROOT, digest, dump, load

RATE = 24000
NFFT = 1024
HOP = 240


def read_pcm(path):
    with wave.open(str(path)) as source:
        if source.getparams()[:3] != (1, 2, RATE):
            raise ValueError(f"{path}: expected 24 kHz mono PCM16")
        pcm = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
        if len(pcm) != source.getnframes() or len(pcm) < NFFT or not pcm.any():
            raise ValueError(f"{path}: truncated, too short or silent")
        return pcm.astype(float) / 32768


def measure(pcm):
    windows = np.lib.stride_tricks.sliding_window_view(pcm, NFFT)[::HOP]
    power = np.zeros(NFFT // 2 + 1)
    window = np.hanning(NFFT)
    for i in range(0, len(windows), 512):
        power += (abs(np.fft.rfft(windows[i:i+512] * window)) ** 2).sum(axis=0)
    power[1:-1] *= 2
    if not power.sum():
        raise ValueError("no signal in analysis windows")
    power /= power.sum()
    hz = np.fft.rfftfreq(NFFT, 1/RATE)
    return dict(seconds=len(pcm)/RATE, peak_dbfs=20*np.log10(abs(pcm).max()),
                rms_dbfs=10*np.log10(np.mean(pcm**2)), dc_mean=pcm.mean(),
                rail_samples=int(((pcm <= -1) | (pcm >= 32767/32768)).sum()),
                centroid_hz=float(power @ hz), peak_bin_hz=hz[power.argmax()],
                rolloff95_hz=hz[np.searchsorted(power.cumsum(), .95)],
                fraction_4k_8k=power[(hz >= 4000) & (hz < 8000)].sum())


def scan(out):
    sys.path.insert(0, str(ROOT / "experiments"))
    from cat_pinyin import BASES, clips
    from cat_pinyin_spectrum import prepare
    _, _, recordings = prepare(ROOT / "experiments/assets", BASES, clips())
    paths = [p for base in ("src/awlp/assets", "evidence") for p in (ROOT/base).rglob("*.wav")]
    rows = [dict(file=p.relative_to(ROOT).as_posix(), sha256=digest(p.read_bytes()),
                 **measure(read_pcm(p))) for p in sorted(paths)]
    result = dict(rate=RATE, window="symmetric Hann", fft=NFFT, hop=HOP,
                  files=rows, dictionary_sources=recordings)
    dump(out / "spectrum.json", result)
    return result


def plot(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    sources = load(out / "spectrum.json")["dictionary_sources"]
    calls = [c for r in sources for c in r["calls"]]
    fig = plt.figure(figsize=(12, 7.7), facecolor="#faf9f4", layout="constrained")
    grid = fig.add_gridspec(2, 3, height_ratios=(1, 1.06))
    axes = [fig.add_subplot(grid[0, i]) for i in range(3)]
    for ax, version in zip(axes, ("source", "previous", "clean")):
        pcm = read_pcm(ROOT / f"evidence/wav/meao-{version}.wav")
        frames = np.lib.stride_tricks.sliding_window_view(pcm, NFFT)[::HOP]
        spec = abs(np.fft.rfft(frames * np.hanning(NFFT))).T
        img = ax.imshow(20*np.log10(np.maximum(spec/spec.max(), 1e-5)), origin="lower",
                        aspect="auto", extent=(.5*NFFT/RATE, (len(frames)*HOP+.5*NFFT)/RATE, 0, 12),
                        cmap="magma", interpolation="nearest", vmin=-65, vmax=0)
        ax.set(title=version.capitalize(), xlabel="Time (s)", ylim=(0, 9))
    axes[0].set_ylabel("Frequency (kHz)")
    fig.colorbar(img, ax=axes, label="dB relative to each peak", shrink=.87)
    ax = fig.add_subplot(grid[1, :])
    x = np.arange(len(calls))
    for version, shift, color in (("previous", -.18, "#ae553f"), ("clean", .18, "#18756f")):
        y = [c[version]["median_octave_power_distance"] for c in calls]
        ax.bar(x + shift, y, width=.36, color=color, label=version.capitalize())
    ax.set_xticks(x, [c["syllable"] for c in calls], rotation=25)
    ax.set(title="Median octave-band power distance from the source · lower is closer",
           ylabel="Total variation", axisbelow=True)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(axis="y", alpha=.2)
    ax.legend(frameon=False, ncols=2)
    fig.suptitle("MeowTongue   /   The same meao call and all 16 dictionary syllables", fontsize=16)
    fig.savefig(out / "spectrum.png", dpi=150)
    plt.close(fig)


def audit_sdk(out):
    """Run the existing App validator against an unmodified copy of the shipping archive."""
    sys.path.insert(0, str(ROOT / "experiments"))
    import verify_cat_sdk as sdk
    original = sdk.ARCHIVE
    try:
        sdk.ARCHIVE = out / "sdk.zip"
        shutil.copyfile(ROOT / "evidence/lexicon/cat-dictionary-sdk.zip", sdk.ARCHIVE)
        sdk.verify()
    finally:
        sdk.ARCHIVE = original
    with (out / "emotion.json").open("wb") as log:
        subprocess.run([sys.executable, "-X", "utf8", "experiments/cat_emotion.py",
                        "--out", str(out / "voices")], check=True, stdout=log)
    normalize(out)


def normalize(out):
    sdk = load(out / "audit.json")
    sdk["commands"] = ["python -m experiments.round2 audit --sdk"]
    emotion = load(out / "emotion.json")
    emotion["profile_date"] = emotion.pop("date")
    emotion["command"] = "python -m experiments.round2 audit --sdk"
    dump(out / "app.json", dict(sdk=sdk, emotion=emotion))
