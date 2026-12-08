"""Prepare CC0 audio cues from the identified Freesound preview files."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess

import imageio_ffmpeg
import numpy as np

from cat_pinyin import RATE, write_wav
from cat_emotion import VOICES


CLIPS = (
    ("growl", "growl-hiss.mp3", "526479c2cc0d1d859b620570947c610dd2f3856c3a5440c7ee90ae0bb0e1ac08", .45, 1.75),
    ("hiss", "hiss.mp3", "e55959e645055d1a9bdce3b194df009ff8c2808320d801081d51320d3d33526d", 2., 2.99),
    ("yowl", "yowl.mp3", "c16ba6fdb90d87981a1985401ac2eca9b3357d139f1af1e92c8fb5bc430f6e16", 0., .902),
)


def prepare(source):
    VOICES.mkdir(parents=True, exist_ok=True)
    for name, filename, digest, start, end in CLIPS:
        original = source / filename
        if sha256(original.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Wrong source hash for {filename}")
        pcm = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(original),
                                       "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"])
        signal = np.frombuffer(pcm, dtype="<i2")[round(start * RATE):round(end * RATE)].astype(float)
        if signal.size != round(end * RATE) - round(start * RATE):
            raise ValueError(f"Source ends before the requested excerpt: {filename}")
        signal -= signal.mean()
        fade = np.linspace(0, 1, RATE // 100)
        signal[:fade.size] *= fade
        signal[-fade.size:] *= fade[::-1]
        normalized = np.rint(signal * (4900 / np.max(np.abs(signal)))).astype("<i2")
        output = VOICES / (name + ".wav")
        write_wav(output, normalized.tobytes())
        print(f"{name}: {normalized.size / RATE:.3f}s, sha256={sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    prepare(parser.parse_args().sources)
