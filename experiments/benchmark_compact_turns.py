"""Measure compact dialogue headers with the same messages and cat recordings."""
import argparse
import json
from pathlib import Path
import platform
import wave

import numpy as np

from awlp import codec
from awlp.logic_dialogue import REVISE
from awlp.meow_compact import RHYTHM, read_compact, scan_compact, write_compact
from awlp.meow_scan import export_recording


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as source:
        return source.getnframes() / source.getframerate()


def recorded(directory: Path, compact: bool, *, compact_open: bool = False) -> tuple[dict, dict]:
    report = json.loads((directory / "decoded.json").read_text(encoding="utf-8"))
    if report["scenario"] != "revision" or report["carrier"] != "rhythmic-meow" or report["compact_turns"] != compact:
        raise ValueError("expected the original-speed revision demo with the specified header option")
    if report.get("compact_open", False) != compact_open:
        raise ValueError("unexpected opening option in recorded demo")
    tracks, measurements = {}, {}
    for endpoint, direction in (("initiator", "send"), ("responder", "reply")):
        source = directory / f"{endpoint}.wav"
        frames = list(scan_compact(source))
        expected = [event.get("wire_message", event["message"]) for event in report["events"]
                    if event["event"] == direction]
        if len(frames) != 8 or [codec.encode(f.message) for f in frames] != [codec.encode(m) for m in expected]:
            raise ValueError("recording differs from the corresponding endpoint's decoded events")
        measurements[endpoint] = {"opening_seconds": frames[0].end_seconds - frames[0].start_seconds,
                                  "total_seconds": duration(source), "frames": len(frames)}
        tracks[endpoint] = frames
    return tracks, {"reply_states": report["reply_states"], "tracks": measurements}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--negotiated", required=True, type=Path)
    parser.add_argument("--audio-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--opening", action="store_true", help="compare only the two opening messages")
    args = parser.parse_args()
    _, baseline = recorded(args.baseline, compact=args.opening)
    tracks, negotiated = recorded(args.negotiated, compact=True, compact_open=args.opening)
    if negotiated["reply_states"] != baseline["reply_states"]:
        raise ValueError("the examples did not reach the same states")
    args.audio_dir.mkdir(parents=True, exist_ok=True)
    pairs = []
    shortened = "compact" if args.opening else "relative"
    for endpoint, frames in tracks.items():
        selected = [(1, frames[0])] if args.opening else enumerate(frames[1:], 2)
        for turn, frame in selected:
            packet = frame.message
            expected = codec.encode(packet)
            row = {"endpoint": endpoint, "turn": turn, "message": packet}
            for option, compact in (("ordinary", False), (shortened, True)):
                audio = args.audio_dir / f"{endpoint}-{turn:02d}-{option}.wav"
                write_compact(packet, audio, profile=RHYTHM, dense_logic=True,
                              compact_bindings=endpoint == "responder", compact_turns=compact and not args.opening,
                              compact_open=compact and args.opening)
                if codec.encode(read_compact(audio, profile=RHYTHM)) != expected:
                    raise ValueError("paired WAV did not decode to the original message")
                row[f"{option}_seconds"] = duration(audio)
                if args.opening or (packet["fields"].get("action") == REVISE and packet["fields"]["value"]["add"]):
                    with audio.with_suffix(".jsonl").open("w", encoding="utf-8") as output:
                        export_recording(audio, output, audio.with_suffix(".srt"))
            pairs.append(row)
    result = {"environment": {"system": platform.system(), "python": platform.python_version(),
                              "numpy": np.__version__}, "carrier": "rhythmic-meow",
              "negotiated_exchange": negotiated, "ordinary_exchange": baseline, "matched_frames": pairs,
              "matched_totals_seconds": {option: round(sum(row[f"{option}_seconds"] for row in pairs), 3)
                                         for option in ("ordinary", shortened)}}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
