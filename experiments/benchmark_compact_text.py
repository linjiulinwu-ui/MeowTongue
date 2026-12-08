"""Compare the same messages on the same cat carriers with and without compact text."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import wave

import imageio_ffmpeg
import numpy as np

from awlp import codec
from awlp.meow_compact import COMPACT_PROFILES, RATE, read_compact, write_compact
from awlp.modem import write_wav
from awlp.speech import MEDIA
from benchmark_meow_channel import CAPTURE_RATE, bandlimit, capture

CASES = (
    ("conditional-zh", "不下雨就等我。", None),
    ("location-en", "Meet Zoë at gate 27.", None),
    ("reply-mixed", "收到。等門磁為 open 再進去。🐈\r\nTime 17:35.", 3922846751),
    ("conditional-ja", "雨が降らなければ、駅で待って。", None),
    ("repetition-zh", "先确认三楼的门关着。" * 15, None),
)
SEED, SNR, CLOCK = 391, 15, 120


def measure(packet: codec.Message, root: Path, carrier: str, *, compact: bool, ffmpeg: str) -> dict:
    profile = COMPACT_PROFILES[carrier]
    label = "compact" if compact else "baseline"
    sent, received = (root / f"{carrier}-{label}-{stage}.wav" for stage in ("sent", "g711"))
    write_compact(packet, sent, profile=profile, compact_text=compact)
    command = [sys.executable, "-m", "awlp.meow", "decode", "--carrier", carrier]
    decoded = json.loads(subprocess.check_output([*command, str(sent)], encoding="utf-8"))
    if decoded != packet:
        raise ValueError("independent receiver did not recover the exact packet")
    with wave.open(str(sent), "rb") as wav:
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    write_wav(received, capture(bandlimit(pcm.astype(float)), SNR, SEED, CLOCK, ffmpeg), rate=CAPTURE_RATE)
    try:
        recovered = read_compact(received, profile=profile)
    except ValueError:
        passed = False
    else:
        if recovered != packet:
            raise ValueError("simulated receiver accepted an altered packet")
        passed = True
    return {"symbols": pcm.size // profile.slot, "seconds": round(pcm.size / RATE, 2),
            "clean_subprocess_exact": True, "g711_exact": passed}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--demo-dir", type=Path)
    args = parser.parse_args()
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    ffmpeg_version = subprocess.check_output([ffmpeg, "-version"], encoding="utf-8").splitlines()[0]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.demo_dir:
        args.demo_dir.mkdir(parents=True, exist_ok=True)
    cases = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as directory:
        for index, (name, text, context) in enumerate(CASES):
            fields = {"media": MEDIA, "content": text}
            if context is not None:
                fields["context"] = context
            packet = dict(version=1, id=3_922_846_751 + index, kind="data", fields=fields)
            root = args.demo_dir if index == 0 and args.demo_dir else Path(directory)
            comparisons = {carrier: {variant: measure(packet, root, carrier, compact=compact, ffmpeg=ffmpeg)
                                     for variant, compact in (("baseline", False), ("compact", True))}
                           for carrier in ("meow", "short-meow")}
            cases.append({"name": name, "message": packet, "awlp_bytes": len(codec.encode(packet)),
                          "text_bytes_utf8": len(text.encode("utf-8")), "carriers": comparisons})
    result = {"environment": {"system": platform.system(), "python": platform.python_version(),
                              "numpy": np.__version__, "ffmpeg": ffmpeg_version},
              "channel": {"sample_rate_hz": CAPTURE_RATE, "band_hz": [300, 3400], "codec": "G.711 mu-law",
                          "snr_db": SNR, "noise_seed": SEED, "clock_ppm": CLOCK},
              "cases": cases}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
