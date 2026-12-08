"""Drop one request and one reply between two production dialogue processes."""
import argparse
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from typing import BinaryIO

import numpy as np

from awlp.codec import encode
from awlp.logic_dialogue import ASK, SUPPLY
from awlp.meow_compact import GENTLE, RATE, MeowProfile, _alphabet, header_slots, read_layout, recognize_slot, scan_compact
from awlp.meow_input import write_pcm

from pcm_dialogue_demo import HERE, WORDS, write_recording


SCRIPT = """/open
获准进入西实验室吗？
/supply [["authorized", "lab"]]
/revise {"remove":[["authorized","lab"]],"add":[["not",["authorized","lab"]]]}
/close
"""
REPLY_TIMEOUT = 15


def fixed_frames(source: BinaryIO, profile: MeowProfile) -> Iterator[bytes]:
    """Read one complete PCM frame at a time using its acoustic opening and header."""
    if profile.decision_samples:
        raise ValueError("the fault simulator requires a fixed-duration carrier")
    _, references = _alphabet(profile)
    slots_in_header = header_slots(profile)
    bytes_per_call = 2 * profile.slot
    while head := source.read(slots_in_header * bytes_per_call):
        if len(head) != slots_in_header * bytes_per_call:
            raise ValueError("partial cat-sound header")
        calls = np.frombuffer(head, dtype="<i2").reshape(slots_in_header, profile.slot)
        layout = read_layout(lambda index: recognize_slot(calls[index], profile, references), profile)
        remaining = (layout.total_slots - slots_in_header) * bytes_per_call
        tail = source.read(remaining)
        if len(tail) != remaining:
            raise ValueError("partial cat-sound body")
        yield head + tail


def route(source: BinaryIO, sink: BinaryIO, drop_at: int) -> list[bytes]:
    """Forward exact PCM based on frame boundaries, dropping one numbered frame."""
    frames = []
    with source, sink:
        for frame in fixed_frames(source, GENTLE):
            frames.append(frame)
            if len(frames) != drop_at:
                write_pcm((frame[offset:offset + 8192] for offset in range(0, len(frame), 8192)), sink)
    return frames


def capture(folder: Path, name: str, frames: list[bytes]) -> list[dict]:
    audio = folder / f"{name}.wav"
    write_recording(audio, bytearray(b"".join(frames)))
    packets = [frame.message for frame in scan_compact(audio)]
    if len(packets) != len(frames):
        raise ValueError(f"{name} did not decode to one message per frame")
    return packets


def run(folder: Path) -> dict:
    script, log = folder / "commands.txt", folder / "events.jsonl"
    script.write_text(SCRIPT, encoding="utf-8")
    common = [sys.executable, "-m", "awlp.meow"]
    init = [*common, "converse", "--pcm", "--lexicon", str(WORDS), "--language", str(HERE / "public-language.json"),
            "--scope", "places", "--carrier", "gentle-meow", "--revision", "--compact-turns", "--compact-open",
            "--script", str(script), "--report", str(log), "--timeout", str(REPLY_TIMEOUT), "--retries", "1"]
    peer = [*common, "respond-live", "--lexicon", str(WORDS), "--dense-logic",
            "--knowledge", str(HERE / "revision_knowledge.json")]
    request_drop, reply_drop = 2, 3
    with subprocess.Popen(init, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(peer, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b, \
            ThreadPoolExecutor(max_workers=2) as workers:
        sent = workers.submit(route, a.stdout, b.stdin, request_drop)
        returned = workers.submit(route, b.stdout, a.stdin, reply_drop)
        try:
            if a.wait(timeout=140) or b.wait(timeout=25):
                raise ValueError("a dialogue process exited unsuccessfully")
        finally:
            for process in (a, b):
                if process.poll() is None:
                    process.kill()
                    process.wait()
    requests, replies = sent.result(), returned.result()
    if len(requests) != 7 or len(replies) != 6:
        raise ValueError("unexpected number of transmitted frames")
    if requests[1] != requests[2] or requests[3] != requests[4] or replies[2] != replies[3]:
        raise ValueError("the retransmitted PCM differs from its original")

    packets = capture(folder, "initiator-emitted", requests)
    answers = capture(folder, "responder-emitted", replies)
    delivered_requests = capture(folder, "initiator-delivered", requests[:1] + requests[2:])
    delivered_replies = capture(folder, "responder-delivered", replies[:2] + replies[3:])
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    sent_messages = [item["message"] for item in events if item["event"] == "send"]
    accepted = [item["message"] for item in events if item["event"] == "reply"]
    states = [packet["fields"]["state"] for packet in accepted]
    if states != ["ready", "unknown", "true", "false", "closed"]:
        raise ValueError("recovered dialogue reached unexpected states")
    if [encode(item) for item in packets] != [encode(item) for item in sent_messages]:
        raise ValueError("the initiated messages differ from the emitted WAV")
    if [encode(item) for item in delivered_requests] != [encode(item) for item in packets[:1] + packets[2:]]:
        raise ValueError("the delivered requests differ from the selected PCM frames")
    if [encode(item) for item in delivered_replies] != [encode(item) for item in accepted]:
        raise ValueError("the accepted replies differ from the delivered WAV")
    if packets[1]["fields"]["action"] != ASK or packets[3]["fields"]["action"] != SUPPLY:
        raise ValueError("the wrong messages were retried")
    retry_ids = [item["request"] for item in events if item["event"] == "retry"]
    if retry_ids != [packets[1]["id"], packets[3]["id"]] or answers[2]["fields"]["context"] != retry_ids[1]:
        raise ValueError("retry context differs from the requests")
    if [item["request"] for item in events if item["event"] == "timeout"] != retry_ids:
        raise ValueError("one timeout should precede each automatic retry")
    for name, pcm in (("repeated-question", requests[2]), ("recovered-reply", replies[3])):
        write_recording(folder / f"{name}.wav", bytearray(pcm))
    return {"carrier": "gentle-meow", "reply_timeout_seconds": REPLY_TIMEOUT, "max_retries": 1,
            "dropped_frames_1_based": {"initiator": request_drop, "responder": reply_drop},
            "emitted_counts": {"initiator": len(packets), "responder": len(answers)},
            "delivered_counts": {"initiator": len(delivered_requests), "responder": len(delivered_replies)},
            "reply_states": states, "retry_ids": retry_ids, "same_pcm_for_retries": True, "events": events}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="retry-dialogue-", dir=args.out)).resolve()
    path = folder / "decoded.json"
    path.write_text(json.dumps(run(folder), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(path)}))


if __name__ == "__main__":
    main()
