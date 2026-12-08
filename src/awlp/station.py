"""Independent sender and receiver CLI endpoints."""
import argparse
import json
from pathlib import Path

from .agents import request, respond
from .codec import Message, decode, encode
from .dialogue import ACTIONS, decide
from .meow_compact import COMPACT_PROFILES, read_compact, write_compact
from .modem import demodulate, modulate, read_wav, write_wav

CARRIERS = ("fsk", *COMPACT_PROFILES)


def _read(path: Path, carrier: str) -> Message:
    if carrier == "fsk":
        return decode(demodulate(read_wav(path)))
    return read_compact(path, profile=COMPACT_PROFILES[carrier])


def _write(message: Message, path: Path, carrier: str) -> None:
    if carrier == "fsk":
        write_wav(path, modulate(encode(message)))
    else:
        write_compact(message, path, profile=COMPACT_PROFILES[carrier])


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="role", required=True)
    send = commands.add_parser("send")
    send.add_argument("wav", type=Path)
    send.add_argument("--x", type=int, default=32)
    send.add_argument("--y", type=int, default=56)
    send.add_argument("--confidence", type=float, default=.93)
    send.add_argument("--json", type=Path, help="path to a full semantic JSON message")
    receive = commands.add_parser("receive")
    receive.add_argument("wav", type=Path)
    receive.add_argument("--reply", type=Path)
    receive.add_argument("--context-wav", type=Path, help="previous fact WAV from this exchange")
    receive.add_argument("--backend", choices=["mock", "llm"], default="mock")
    for endpoint in (send, receive):
        endpoint.add_argument("--carrier", choices=CARRIERS, default="fsk")
    args = parser.parse_args()
    if args.role == "send":
        message = (json.loads(args.json.read_text(encoding="utf8")) if args.json
                   else request(args.x, args.y, args.confidence))
        _write(message, args.wav, args.carrier)
    else:
        message = _read(args.wav, args.carrier)
        if args.context_wav and not args.reply:
            parser.error("--context-wav requires --reply")
        if args.reply:
            if message["kind"] == "request" and message["fields"].get("action") in ACTIONS:
                if args.backend != "mock":
                    parser.error("referenced-fact actions use the deterministic adapter")
                fact = _read(args.context_wav, args.carrier) if args.context_wav else None
                answer = decide(message, fact)
            elif args.context_wav:
                parser.error("--context-wav requires a referenced-fact action")
            else:
                answer = respond(message, args.backend)
            _write(answer, args.reply, args.carrier)
    print(json.dumps(message))


if __name__ == "__main__":
    main()
