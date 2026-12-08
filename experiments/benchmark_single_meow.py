"""Measure isolated cue reception after controlled Opus voice compression."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys

import numpy as np

from awlp import __version__
from awlp.meow_compact import gentle_voice
from awlp.meow_cue import CUES, PROFILE, RATE, write_cue
from awlp.modem import write_wav
from benchmark_voice_channel import opus


def run(folder: Path, ffmpeg: str) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "awlp.meow", "cue-hear"]
    source_dir = folder / "source"
    source_dir.mkdir(exist_ok=True)
    candidates = []
    for cue in CUES:
        path = source_dir / f"{len(candidates)}.wav"
        write_cue(cue, path)
        candidates.append((path, cue, cue))
    for index in sorted(set(range(8)) - set(CUES.values())):
        path = source_dir / f"{len(candidates)}.wav"
        write_wav(path, np.pad(gentle_voice(index), (RATE // 10, RATE // 5)), rate=RATE)
        candidates.append((path, f"unregistered-recording-{index}", None))
    trials = []
    for number, (source, label, expected) in enumerate(candidates):
        for bitrate in (8000, 12000):
            capture = folder / f"capture-{number}-{bitrate}.wav"
            opus(source, capture, ffmpeg, bitrate)
            result = subprocess.run([*command, str(capture)], capture_output=True, text=True, encoding="utf-8")
            if result.returncode == 0:
                heard = json.loads(result.stdout)["cue"]
            elif result.returncode == 1 and f"no {PROFILE} cue recognized" in result.stderr:
                heard = None
            else:
                raise RuntimeError(f"receiver failed on {capture.name}: {result.stderr.strip()}")
            trials.append({"source": label, "bitrate": bitrate, "expected": expected, "heard": heard})
    version = subprocess.check_output([ffmpeg, "-version"], text=True, encoding="utf-8").splitlines()[0]
    return {"profile": PROFILE, "version": __version__, "python": platform.python_version(),
            "platform": platform.system(), "ffmpeg": version, "channel": "Opus VOIP decoded as 16 kHz PCM",
            "trials": trials}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    result = run(args.out, args.ffmpeg)
    (args.out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.out / "results.json")


if __name__ == "__main__":
    main()
