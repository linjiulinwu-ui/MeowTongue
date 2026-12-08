"""Two independent endpoints exchange one recorded cat call per turn."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
import wave

import numpy as np

from awlp import __version__
from awlp.meow_cue import CUES, PROFILE, RATE, read_cue, write_cue
from awlp.modem import write_wav


LABELS = {"check-in": "在吗？", "acknowledged": "收到。", "repeat": "请重复。", "wait": "等等。"}


def receive(inbound: Path, outbound: Path, *, ready: bool) -> str:
    """Use the receiver's private readiness only after hearing a check-in."""
    heard = read_cue(inbound)
    if heard != "check-in":
        raise ValueError(f"expected check-in, heard {heard}")
    write_cue("acknowledged" if ready else "wait", outbound)
    return heard


def pcm(path: Path) -> bytes:
    with wave.open(str(path), "rb") as source:
        return source.readframes(source.getnframes())


def timestamp(samples: int) -> str:
    seconds, milliseconds = divmod(round(samples * 1000 / RATE), 1000)
    return f"00:00:{seconds:02d},{milliseconds:03d}"


def duet(folder: Path, *, ready: bool) -> dict:
    folder.mkdir(exist_ok=True)
    inbound, outbound = folder / "in.wav", folder / "out.wav"
    write_cue("check-in", inbound)
    command = [sys.executable, str(Path(__file__).resolve()), "--receiver", str(inbound), str(outbound)]
    if ready:
        command.append("--ready")
    heard_by_receiver = json.loads(subprocess.check_output(command, stdin=subprocess.DEVNULL))
    heard_by_initiator = read_cue(outbound)
    first, second = pcm(inbound), pcm(outbound)
    length_a, length_b, rest = len(first) // 2, len(second) // 2, RATE // 3
    joined = np.frombuffer(first + bytes(2 * rest) + second, dtype="<i2")
    write_wav(folder / "dialogue.wav", joined, rate=RATE)
    captions = ((0, length_a, "A", heard_by_receiver),
                (length_a + rest, len(joined), "B", heard_by_initiator))
    (folder / "decoded.srt").write_text("".join(
        f"{index}\n{timestamp(start)} --> {timestamp(end)}\n{agent}：{LABELS[cue]}\n\n"
        for index, (start, end, agent, cue) in enumerate(captions, 1)), encoding="utf-8")
    return {"receiver_ready": ready, "receiver_heard": heard_by_receiver, "initiator_heard": heard_by_initiator,
            "request_seconds": length_a / RATE, "reply_seconds": length_b / RATE}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--out", type=Path)
    modes.add_argument("--receiver", type=Path, nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--ready", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.receiver:
        print(json.dumps(receive(*args.receiver, ready=args.ready)))
        return

    args.out.mkdir(parents=True, exist_ok=True)
    if args.ready:
        parser.error("--ready requires --receiver")
    runs = [duet(args.out / label, ready=ready) for label, ready in (("ready", True), ("busy", False))]
    if [(record["receiver_heard"], record["initiator_heard"]) for record in runs] != [
        ("check-in", "acknowledged"), ("check-in", "wait")
    ] or pcm(args.out / "ready/in.wav") != pcm(args.out / "busy/in.wav"):
        raise ValueError("independent endpoints did not recover both expected branches from the same question")
    examples = args.out / "cues"
    examples.mkdir(exist_ok=True)
    for cue in CUES:
        write_cue(cue, examples / f"{cue}.wav")
    report = {"profile": PROFILE, "version": __version__, "python": platform.python_version(),
              "platform": platform.system(), "runs": runs}
    (args.out / "decoded.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(args.out / "decoded.json")


if __name__ == "__main__":
    main()
