"""Measure WAV playback lengths for the same canonical messages and cat recordings."""
import argparse
import json
from pathlib import Path
import platform
import tempfile
import wave
import zlib

import numpy as np

from awlp import codec
from awlp.meow_compact import GENTLE, _payload, read_compact, write_compact

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"


def cases() -> list[tuple[str, codec.Message]]:
    corpus = []
    dialogue = json.loads((RESULTS / "logic-dialogue-dev4.json").read_text(encoding="utf-8"))
    for outcome in ("positive", "negative"):
        for index, turn in enumerate(dialogue[outcome], 1):
            for direction in ("question", "reply"):
                corpus.append((f"{outcome}-{index}-{direction}", turn[direction]))
    question = json.loads((ROOT / "examples" / "logic" / "question.json").read_text(encoding="utf-8"))
    action = json.loads((RESULTS / "guarded-actions-dev14.json").read_text(encoding="utf-8"))
    text = json.loads((RESULTS / "compact-text-dev12.json").read_text(encoding="utf-8"))
    return [*corpus, ("logic-question", question), ("conditional-action", action["exchanges"][0]["request"]),
            *((case["name"], case["message"]) for case in text["cases"])]


def measure(message: codec.Message, path: Path, *, dense: bool) -> dict:
    encoding, payload = _payload(message, True, GENTLE, True, True, dense)
    write_compact(message, path, profile=GENTLE, word_ids=True, compact_text=True, dense_logic=dense)
    if codec.encode(read_compact(path, profile=GENTLE)) != codec.encode(message):
        raise ValueError("WAV did not recover the exact canonical message")
    with wave.open(str(path), "rb") as wav:
        calls, remainder = divmod(wav.getnframes(), GENTLE.slot)
        if remainder:
            raise ValueError("expected complete sound slots")
        return {"body_format": encoding, "body_bytes": len(payload), "calls": calls,
                "audio_seconds": wav.getnframes() / wav.getframerate()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=Path, help="keep the two renditions of the logic question")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.samples:
        args.samples.mkdir(parents=True, exist_ok=True)
    report = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temporary:
        for name, message in cases():
            directory = args.samples if name == "logic-question" and args.samples else Path(temporary)
            baseline = measure(message, directory / "baseline.wav", dense=False)
            dense = measure(message, directory / "dense.wav", dense=True)
            if dense["calls"] > baseline["calls"]:
                raise ValueError("dense logic must retain the baseline choices")
            report.append({"case": name, "message": message,
                           "canonical_bytes": len(codec.encode(message)), "baseline": baseline, "dense": dense})
    environment = {"python": platform.python_version(), "system": platform.system(),
                   "numpy": np.__version__, "zlib": zlib.ZLIB_RUNTIME_VERSION}
    totals = {name: {metric: round(sum(row[name][metric] for row in report), 2)
                     for metric in ("calls", "audio_seconds")} for name in ("baseline", "dense")}
    result = {"environment": environment, "carrier": "gentle-meow", "channel": "local WAV",
              "baseline_options": ["public word IDs", "compact text"],
              "totals": totals, "cases": report}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
