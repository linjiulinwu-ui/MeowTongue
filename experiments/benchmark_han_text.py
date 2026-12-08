"""Pair exact free-text messages over the same original-speed cat carrier."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
import wave
import zlib

import imageio_ffmpeg
import numpy as np

from awlp import codec, text_wire
from awlp.meow_compact import RATE, RHYTHM, TEXT_RAW, TEXT_ZLIB, _payload, header_slots, read_compact, write_compact
from awlp.modem import write_wav
from awlp.speech import MEDIA
from benchmark_meow_channel import CAPTURE_RATE, bandlimit, capture


CASES = (
    ("rain", "雨停了吗？", None),
    ("condition", "不下雨就等我。", None),
    ("directions", "先把工作完成，然后到门口等我。", None),
    ("report", "確認東邊的門沒有打開。請在 17:35 前回覆。", 45),
    ("mixed", "Gate 27 已开。Zoë / Zoe\u0308 🐈\r\n先不要进。", 46),
    ("english", "Did the bell ring before noon?", None),
    ("japanese", "雨が降らなければ、駅で待って。", None),
    ("rare", "𠮷野家，𠜎：괜찮아요? 🐈", None),
)
CHANNELS = ((10, 391, 120), (16, 815, -120))


def measure(packet: codec.Message, root: Path, han: bool, ffmpeg: str) -> dict:
    stem = "han-enabled" if han else "compact"
    sent = root / f"{stem}.wav"
    mode, payload = _payload(packet, True, RHYTHM, False, True, han_text=han)
    write_compact(packet, sent, profile=RHYTHM, compact_text=True, han_text=han)
    decoded = subprocess.check_output([sys.executable, "-m", "awlp.meow", "decode", str(sent),
                                       "--carrier", "rhythmic-meow"], encoding="utf-8")
    expected = codec.encode(packet)
    if codec.encode(json.loads(decoded)) != expected:
        raise ValueError("independent WAV receiver changed a message")
    with wave.open(str(sent), "rb") as source:
        frames = source.getnframes()
        pcm = np.frombuffer(source.readframes(frames), dtype="<i2")
    filtered = bandlimit(pcm.astype(float))
    results = []
    for snr, seed, ppm in CHANNELS:
        received = root / f"{stem}-g711-{snr}.wav"
        write_wav(received, capture(filtered, snr, seed, ppm, ffmpeg), rate=CAPTURE_RATE)
        try:
            recovered = read_compact(received, profile=RHYTHM)
        except ValueError:
            recovered_exact = False
        else:
            if codec.encode(recovered) != expected:
                raise ValueError("simulated channel accepted an altered message")
            recovered_exact = True
        results.append({"snr_db": snr, "seed": seed, "clock_ppm": ppm, "exact": recovered_exact})
    text_flags = zlib.decompress(payload)[0] if mode == TEXT_ZLIB else payload[0] if mode == TEXT_RAW else 0
    return {"wire_mode": mode, "uses_han": bool(text_flags & text_wire.HAN),
            "body_bytes": len(payload), "calls": header_slots(RHYTHM) + 4 * ((len(payload) + 2) // 3),
            "seconds": frames / RATE, "clean_exact": True, "g711": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    files = []
    for index, (name, text, context) in enumerate(CASES):
        directory = args.audio_dir / name
        directory.mkdir(parents=True, exist_ok=True)
        fields = {"media": MEDIA, "content": text}
        if context is not None:
            fields["context"] = context
        message = dict(version=1, id=2252629983 + index, kind="data", fields=fields)
        variants = {label: measure(message, directory, han, ffmpeg)
                    for label, han in (("compact", False), ("han_enabled", True))}
        if variants["han_enabled"]["calls"] > variants["compact"]["calls"]:
            raise ValueError("enabled Han spelling added calls")
        files.append({"name": name, "message": message, **variants})
    result = {"environment": {"system": platform.system(), "python": platform.python_version(),
                              "numpy": np.__version__, "ffmpeg": subprocess.check_output(
                                  [ffmpeg, "-version"], encoding="utf-8").splitlines()[0]},
              "carrier": "rhythmic-meow", "channel": {"codec": "G.711 mu-law", "rate": CAPTURE_RATE,
                                                     "passband_hz": [300, 3400]}, "cases": files}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
