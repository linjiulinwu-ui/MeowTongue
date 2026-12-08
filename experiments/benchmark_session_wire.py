"""Compare compact and legacy wire formats with the exact same recorded messages."""

import argparse
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
import wave

from awlp import __version__, codec
from awlp.meow_compact import BRIEF, SESSION_RAW, SESSION_ZLIB, _payload, read_compact, write_compact

RECORDED = ("experiments/results/open-session-dev47.json", "experiments/results/open-draft-dev48.json")


def compare(input_files: list[Path], directory: Path) -> dict:
    comparisons = []
    with TemporaryDirectory(dir=directory) as scratch:
        path = Path(scratch, "frame.wav")
        for corpus in input_files:
            traces = json.loads(corpus.read_text(encoding="utf-8"))
            for name, case in traces["cases"].items():
                rows = []
                for event in case["events"]:
                    for direction in ("request", "reply"):
                        message = event[direction]
                        canonical = codec.encode(message)
                        options = {"compact_open": True, "compact_turns": True, "dense_logic": True,
                                   "compact_bindings": direction == "reply", "packed_replies": direction == "reply"}
                        result = {"direction": direction, "id": message["id"],
                                  "kind": message["fields"].get("action", message["fields"].get("state", message["kind"]))}
                        for mode in ("legacy", "compact"):
                            compact = mode == "compact"
                            control, payload = _payload(message, True, BRIEF, False, False,
                                                        compact_session=compact, **options)
                            write_compact(message, path, profile=BRIEF, compact_session=compact, **options)
                            if codec.encode(read_compact(path, profile=BRIEF)) != canonical:
                                raise ValueError(f"wire comparison did not reproduce frame {message['id']}")
                            with wave.open(str(path), "rb") as wav:
                                frames, rate = wav.getnframes(), wav.getframerate()
                            if frames % BRIEF.slot:
                                raise ValueError("unexpected partial call")
                            result[mode] = {"mode": control, "payload_bytes": len(payload),
                                            "calls": frames // BRIEF.slot, "seconds": frames / rate}
                        rows.append(result)
                old = sum(row["legacy"]["seconds"] for row in rows)
                original = case["request_audio_seconds"] + case["reply_audio_seconds"]
                if abs(old - original) > .001:
                    raise ValueError(f"legacy playback duration differs from the recorded {name} session")
                comparisons.append({"source": corpus.name, "case": name, "frames": len(rows),
                                    "new_format_frames": sum(row["compact"]["mode"] in (SESSION_RAW, SESSION_ZLIB)
                                                             for row in rows),
                                    "legacy_seconds": round(old, 3),
                                    "compact_seconds": round(sum(row["compact"]["seconds"] for row in rows), 3),
                                    "rows": rows})
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "carrier": "brief-meow", "comparisons": comparisons}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, nargs="+", default=list(map(Path, RECORDED)))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = compare(args.corpus, args.out.parent)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
