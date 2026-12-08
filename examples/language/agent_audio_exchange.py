"""Encode, inspect and answer one local AWLP cat-voice message."""

import argparse
import json
from pathlib import Path
import wave

from awlp import cat_script, cat_voice, codec, speech


def send(source: Path, destination: Path, ident: int, context: int | None = None) -> dict:
    """Validate structured Meowscript or pass a dictionary inscription into AWLP."""
    value = json.loads(source.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) and (
        not isinstance(value, str) or not value or any(not 0xE800 <= ord(glyph) <= 0xF8FF for glyph in value)
    ):
        raise ValueError("expected a structured act or an inscription of Cat Dictionary glyphs")
    if isinstance(value, dict):
        # The structured alphabet can represent nested terms and act boundaries.
        value = cat_script.decode(cat_script.encode(value))
    packet = cat_voice.frame(value, ident=ident, context=context)
    score = cat_voice.compile_score(packet)
    score.write(destination)
    with wave.open(str(destination), "rb") as audio:
        seconds = audio.getnframes() / audio.getframerate()
    return {"id": ident, "context": context, "carrier": score.carrier,
            "canonical_packet_bytes": len(codec.encode(packet)), "carrier_calls": len(score.symbols),
            "audio_seconds": seconds}


def receive(source: Path) -> dict:
    """Recover exactly the payload available to a receiver of the recorded cat calls."""
    packet = cat_voice.read(source)
    payload = speech.content(packet) if packet["kind"] == "data" else cat_voice.act(packet)
    return {"id": packet["id"], "context": packet["fields"].get("context"), "payload": payload}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    writer = sub.add_parser("send")
    writer.add_argument("source", type=Path)
    writer.add_argument("wav", type=Path)
    writer.add_argument("--id", type=int, required=True)
    writer.add_argument("--context", type=int)
    sub.add_parser("receive").add_argument("wav", type=Path)
    args = parser.parse_args()
    result = (send(args.source, args.wav, args.id, args.context)
              if args.command == "send" else receive(args.wav))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
