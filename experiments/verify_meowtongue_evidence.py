"""Verify packaged evidence and optionally draw the protocol spectrogram."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import wave

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify():
    path = ROOT / "examples/language/agent_audio_exchange.py"
    spec = importlib.util.spec_from_file_location("agent_audio_exchange", path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    report = read_json(ROOT / "experiments/results/ai-cat-exchange-dev113.json")
    if len(report["frames"]) != 18:
        raise ValueError("Expected 18 recorded frames")
    for frame in report["frames"]:
        wav = EVIDENCE / "wav" / f"{frame['id']}.wav"
        if hashlib.sha256(wav.read_bytes()).hexdigest() != frame["wav_sha256"]:
            raise ValueError(f"Hash mismatch for {wav.name}")
        expected = {key: frame[key] for key in ("id", "context", "payload")}
        if helper.receive(wav) != expected:
            raise ValueError(f"Decoded content differs for {wav.name}")

    table = read_json(EVIDENCE / "lexicon/binary-table.json")
    if (len(table["entries"]), len(table["words"])) != (3000, 91):
        raise ValueError("Unexpected dictionary edition")
    mapping = {entry["index"]: entry for entry in table["entries"]}
    indices = (2, 1, 9, 49, 38)
    bits = "".join(f"{index - 1:012b}" for index in indices)
    padded = bits + "0000"
    expected = int(padded, 2).to_bytes(8, "big")
    binary = (EVIDENCE / "binary/kitten-asleep.bin").read_bytes()
    if binary != expected or binary.hex() != "0010000080300250":
        raise ValueError("Binary sentence does not match the 12-bit code table")
    meanings = [mapping[index]["meaning_zh"] for index in indices]
    print(f"18 original WAVs verified, binary {binary.hex()} decoded to {meanings}")


def plot():
    import matplotlib.pyplot as plt
    import numpy as np
    from scipy.signal import stft

    with wave.open(str(EVIDENCE / "wav/701.wav"), "rb") as audio:
        rate = audio.getframerate()
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    frequencies, times, z = stft(samples.astype(float), fs=rate, nperseg=512, noverlap=416)
    db = 20 * np.log10(np.maximum(abs(z), 1e-9) / abs(z).max())
    fig, axes = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True, layout="constrained",
                             gridspec_kw={"height_ratios": [1, 3]})
    axes[0].plot(np.arange(len(samples)) / rate, samples / 32768, color="#942e24", linewidth=.55)
    axes[0].set(ylabel="PCM amplitude", title="MeowTongue · frame 701 (reply to frame 317)")
    plot_mesh = axes[1].pcolormesh(times, frequencies, db, cmap="magma", shading="auto", vmin=-65, vmax=0)
    axes[1].set(xlabel="Time (s)", ylabel="Frequency (Hz)", ylim=(0, 6200), xlim=(0, len(samples)/rate))
    fig.colorbar(plot_mesh, ax=axes[1], label="dB relative to frame peak")
    fig.savefig(EVIDENCE / "figures/ai-frame-701-spectrum.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    verify()
    if args.plot:
        plot()
