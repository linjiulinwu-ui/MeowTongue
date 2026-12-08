"""Exchange logic over two PCM streams while selected cat calls are muted."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from typing import BinaryIO

from awlp import __version__, codec
from awlp.meow_compact import PROTECTED_BRIEF, header_slots
from awlp.meow_input import write_pcm
from awlp.meow_scan import export_recording

from pcm_dialogue_demo import HERE, WORDS, write_recording
from retry_dialogue_demo import capture, fixed_frames

CARRIER = "protected-brief-meow"
SCRIPT = """/open
获准进入西实验室吗？
/supply [["authorized", "lab"]]
/close
"""
START = header_slots(PROTECTED_BRIEF)
QUESTION_ERASURES = (2, 4, *range(START, START + 12))
REPLY_ERASURES = tuple(range(START, START + 6))


def route(source: BinaryIO, sink: BinaryIO, turn: int, erase: tuple[int, ...]) -> tuple[list[bytes], list[bytes]]:
    original, delivered = [], []
    stride = 2 * PROTECTED_BRIEF.slot
    with source, sink:
        for index, frame in enumerate(fixed_frames(source, PROTECTED_BRIEF), 1):
            original.append(frame)
            if index == turn:
                if max(erase) >= len(frame) // stride:
                    raise ValueError("the specified erasure is outside the audio frame")
                changed = bytearray(frame)
                for symbol in erase:
                    changed[symbol * stride:(symbol + 1) * stride] = bytes(stride)
                frame = bytes(changed)
            delivered.append(frame)
            write_pcm((frame[start:start + 8192] for start in range(0, len(frame), 8192)), sink)
    return original, delivered


def run(folder: Path) -> dict:
    script, trace = folder / "commands.txt", folder / "events.jsonl"
    script.write_text(SCRIPT, encoding="utf-8")
    command = [sys.executable, "-m", "awlp.meow"]
    initiator = [*command, "converse", "--pcm", "--script", str(script), "--report", str(trace),
                 "--carrier", CARRIER, "--lexicon", str(WORDS), "--language", str(HERE / "public-language.json"),
                 "--scope", "places", "--compact-turns", "--compact-open", "--timeout", "40"]
    responder = [*command, "respond-live", "--lexicon", str(WORDS), "--dense-logic", "--packed-replies",
                 "--knowledge", str(HERE / "revision_knowledge.json")]
    with subprocess.Popen(initiator, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(responder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b, \
            ThreadPoolExecutor(max_workers=2) as workers:
        requests = workers.submit(route, a.stdout, b.stdin, 2, QUESTION_ERASURES)
        replies = workers.submit(route, b.stdout, a.stdin, 3, REPLY_ERASURES)
        try:
            if a.wait(timeout=140) or b.wait(timeout=25):
                raise ValueError("a protected dialogue process exited unsuccessfully")
        finally:
            for process in (a, b):
                if process.poll() is None:
                    process.kill()
                    process.wait()
    sent, delivered = requests.result()
    returned, received = replies.result()
    if [len(track) for track in (sent, delivered, returned, received)] != [4] * 4:
        raise ValueError("unexpected frame count or retries in the protected dialogue")
    if sent[1] == delivered[1] or returned[2] == received[2]:
        raise ValueError("the PCM simulator did not erase the selected calls")

    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    sent_messages = [event["message"] for event in events if event["event"] == "send"]
    accepted = [event["message"] for event in events if event["event"] == "reply"]
    if any(event["event"] not in ("send", "reply") for event in events):
        raise ValueError("protected dialogue reported an unexpected local event")
    states = [message["fields"]["state"] for message in accepted]
    if states != ["ready", "unknown", "true", "closed"]:
        raise ValueError(f"unexpected replies: {states}")
    if (accepted[1]["fields"]["value"]["need"] != [["authorized", "lab"]]
            or "premise:0" not in accepted[2]["fields"]["value"]["support"]):
        raise ValueError("receiver did not use the supplied evidence")
    for name, audio, packets in (
        ("initiator-emitted", sent, sent_messages), ("initiator-delivered", delivered, sent_messages),
        ("responder-emitted", returned, accepted), ("responder-delivered", received, accepted),
    ):
        if [codec.encode(message) for message in capture(folder, name, audio)] != [codec.encode(item) for item in packets]:
            raise ValueError(f"{name} differed from the exact endpoint messages")
    for name, audio in (("question-original", sent[1]), ("question-muted", delivered[1]), ("reply-muted", received[2])):
        path = folder / f"{name}.wav"
        write_recording(path, audio)
        with path.with_suffix(".jsonl").open("w", encoding="utf-8") as output:
            export_recording(path, output, path.with_suffix(".srt"))
    return {"version": __version__, "carrier": CARRIER, "streams": "independent duplex PCM",
            "erased_slots_zero_based": {"question": list(QUESTION_ERASURES), "reply_after_evidence": list(REPLY_ERASURES)},
            "reply_states": states, "retries": 0, "matched_delivered_frames": 8, "events": events}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / "decoded.json"
    report.write_text(json.dumps(run(args.out), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
