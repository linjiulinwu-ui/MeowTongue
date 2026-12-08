"""Export the messages found in a recording as JSON Lines and subtitles."""
from contextlib import nullcontext
from dataclasses import asdict, replace
import json
from pathlib import Path
from typing import TextIO

from . import codec
from .logic_dialogue import BINDINGS_DELTA, MAX_TURNS, SESSION, apply_binding_delta
from .meow_compact import CapturedFrame, scan_compact
from .speech import MEDIA


def _stamp(seconds: float) -> str:
    seconds, millis = divmod(round(seconds * 1000), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _summary(message: codec.Message) -> str:
    kind, fields = message["kind"], message["fields"]
    if kind == "data" and fields.get("media") == MEDIA:
        text = fields["content"]
    else:
        parts = [fields.get("action", kind)]
        parts.extend(fields[key] for key in ("sender", "state", "detail") if key in fields)
        if "value" in fields:
            parts.append(json.dumps(fields["value"], ensure_ascii=False, separators=(",", ":")))
        text = " ".join(parts)
    # A single line keeps arbitrary payload text from accidentally creating SRT cue boundaries.
    text = " ".join(text.split())
    return text if len(text) <= 240 else text[:239] + "…"


def cue(index: int, frame: CapturedFrame) -> str:
    return (f"{index}\n{_stamp(frame.start_seconds)} --> {_stamp(frame.end_seconds)}\n"
            f"#{frame.message['id']} {_summary(frame.message)}\n\n")


def export_recording(source: Path, output: TextIO, subtitle_path: Path | None, *,
                     expand_dialogue: bool = False) -> None:
    if subtitle_path is not None and source.resolve() == subtitle_path.resolve():
        raise ValueError("recording and subtitle paths must differ")
    subtitles = subtitle_path.open("w", encoding="utf-8", newline="\n") if subtitle_path else nullcontext(None)
    bases: dict[tuple[int, int], codec.Message] = {}
    with subtitles as subtitle_file:
        for index, frame in enumerate(scan_compact(source), 1):
            wire = frame.message
            metadata = {}
            if expand_dialogue and wire["kind"] == "ack" and codec.natural(wire["fields"].get(SESSION)):
                fields = wire["fields"]
                session = fields[SESSION]
                if fields["state"] == BINDINGS_DELTA:
                    value = fields.get("value")
                    ident = value.get("base") if isinstance(value, dict) else None
                    base = bases.get((session, ident)) if codec.natural(ident) else None
                    if base is None:
                        metadata["delta_error"] = "base-unavailable"
                    else:
                        try:
                            frame = replace(frame, message=apply_binding_delta(base, wire))
                        except ValueError as exc:
                            metadata["delta_error"] = str(exc)
                        else:
                            metadata["wire_message"] = wire
                if frame.message["fields"]["state"] == "bindings":
                    bases[(session, frame.message["id"])] = frame.message
                    if len(bases) > MAX_TURNS:
                        bases.pop(next(iter(bases)))
            print(json.dumps({**asdict(frame), **metadata}), file=output)
            if subtitle_file is not None:
                subtitle_file.write(cue(index, frame))
