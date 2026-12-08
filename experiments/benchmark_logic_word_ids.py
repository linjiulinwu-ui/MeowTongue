"""Compare wire formats by encoding and decoding exactly the same archived messages."""
import argparse
import json
from pathlib import Path
import tempfile
import wave

from awlp.meow_compact import COMPACT_PROFILES, read_compact, write_compact


def measure(packet: dict, carrier: str, wav: Path, word_ids: bool) -> float:
    profile = COMPACT_PROFILES[carrier]
    write_compact(packet, wav, profile=profile, word_ids=word_ids)
    if read_compact(wav, profile=profile) != packet:
        raise ValueError("message changed on the audio channel")
    with wave.open(str(wav), "rb") as recorded:
        return round(recorded.getnframes() / recorded.getframerate(), 2)


def main() -> None:
    root = Path(__file__).resolve().parent / "results"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = json.loads((root / "pcm-dialogue-dev9.json").read_text(encoding="utf-8"))
    wordnet = json.loads((root / "wordnet-dev2.json").read_text(encoding="utf-8"))
    frames = {}
    for name, example in source.items():
        frames[name] = [(turn[direction], turn["carrier"]) for turn in example["turns"]
                        for direction in ("sent", "reply")]
    frames["wordnet"] = [(turn[direction], "short-meow") for turn in wordnet["demonstration"]["exchanges"]
                         for direction in ("question", "reply")]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    results = {}
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        wav = Path(tmp, "frame.wav")
        for name, messages in frames.items():
            rows = []
            for packet, carrier in messages:
                rows.append({"id": packet["id"], "kind": packet["kind"], "carrier": carrier,
                             "baseline_seconds": measure(packet, carrier, wav, False),
                             "indexed_seconds": measure(packet, carrier, wav, True)})
            results[name] = {"frames": rows,
                             "baseline_seconds": round(sum(row["baseline_seconds"] for row in rows), 2),
                             "indexed_seconds": round(sum(row["indexed_seconds"] for row in rows), 2)}
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
