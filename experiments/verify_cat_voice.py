"""Render the same written question under several cat-carrier and encoding settings."""

import argparse
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
import wave

from awlp import __version__, cat_script, cat_voice, codec


def compare(folder: Path) -> dict:
    written = cat_script.encode({"act": "ask", "ask": ["not", ["wet", "窝"]]})
    packet = cat_voice.frame(cat_script.decode(written), ident=41)
    canonical = codec.encode(packet)
    (folder / "question.meow").write_text(written + "\n", encoding="utf-8")
    results = []
    for label, carrier, basic in (("brief-baseline", "brief-meow", True), ("brief", "brief-meow", False),
                                 ("gentle", "gentle-meow", False),
                                 ("protected-brief", "protected-brief-meow", False)):
        score = cat_voice.compile_score(packet, carrier=carrier, basic=basic)
        path = folder / f"{label}.wav"
        data = score.to_json()
        cat_voice.Score.from_json(data).write(path)
        (folder / f"{label}.score.json").write_text(json.dumps(data) + "\n", encoding="utf-8")
        received = cat_voice.read(path, carrier=carrier)
        returned = cat_script.encode(cat_voice.act(received))
        if codec.encode(received) != canonical or returned != written:
            raise RuntimeError(f"{label} changed the written meaning or packet")
        with wave.open(str(path), "rb") as sound:
            samples, rate = sound.getnframes(), sound.getframerate()
        events = list(score.calls())
        if samples != sum(event.slot_samples for event in events):
            raise RuntimeError("call schedule and WAV length differ")
        results.append({"name": label, "carrier": carrier, "basic": basic, "semantic_acts": 1,
                        "canonical_packet_bytes": len(canonical), "model_tokens": None,
                        "calls": len(events), "wav_samples": samples, "sample_rate": rate,
                        "seconds": samples / rate, "wav_sha256": sha256(path.read_bytes()).hexdigest(),
                        "score": data, "leading_calls": [asdict(event) for event in events[:6]],
                        "received_packet": received, "received_inscription": returned})
    return {"version": __version__, "date": date.today().isoformat(), "seed": None, "model": "local reference codec",
            "command": ["python", "experiments/verify_cat_voice.py", *sys.argv[1:]], "python": platform.python_version(),
            "input_inscription": written, "input_packet": packet, "samples": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("runs/cat-voice-dev62"))
    parser.add_argument("--out", type=Path, default=Path("experiments/results/cat-voice-dev62.json"))
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = compare(args.work)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for sample in report["samples"]:
        print(f"{sample['name']:18} {sample['calls']:4} calls {sample['seconds']:8.2f} s, exact decode")


if __name__ == "__main__":
    main()
