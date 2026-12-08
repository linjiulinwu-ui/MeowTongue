"""Lose opening, definition and closing frames and verify independent acoustic recovery."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import random
import subprocess
import sys
from unittest.mock import patch

from awlp import __version__, codec
from awlp.chat_compact import SHARED_PROTOCOL
from awlp.meow_compact import COMPACT_PROFILES, RATE
from awlp.meow_input import iter_pcm

from live_chat_demo import verify_chat_history, worker as model_worker
from natural_session_demo import save
from session_demo import transfer


def worker(role: str, log: Path, argv: list[str]) -> None:
    from awlp import chat_arq

    original = chat_arq.compact_pcm
    transmissions: list[dict] = []
    dropped: set[str] = set()
    sent_close = False

    def render(message: codec.Message, **options):
        nonlocal sent_close
        session, direction, logical = chat_arq.unwrap(message)
        chunks = tuple(original(message, **options))
        digest = sha256()
        for chunk in chunks:
            digest.update(chunk)
        stage = None
        if role == "start" and direction == "poll" and message["kind"] == "hello":
            stage = "opening-poll"
        if role == "answer" and direction == "reply":
            if message["kind"] == "ack" and message["fields"].get("state") == "definition-checked":
                stage = "definition-receipt"
            elif message["kind"] == "close":
                sent_close = True
            elif logical is None and sent_close:
                stage = "closing-receipt"
        lose = stage is not None and stage not in dropped
        if lose:
            dropped.add(stage)
        transmissions.append({
            "message": codec.decode(codec.encode(message)), "session": session,
            "direction": direction, "logical": logical,
            "loss": stage if lose else None, "pcm_bytes": sum(map(len, chunks)), "pcm_sha256": digest.hexdigest(),
        })
        return () if lose else chunks

    with patch.object(chat_arq, "compact_pcm", side_effect=render):
        model_worker(argv)
    save(log, transmissions)


def run_peers(commands: list[list[str]]) -> list[bytearray]:
    with subprocess.Popen(commands[0], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(commands[1], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b, \
            ThreadPoolExecutor(max_workers=2) as routes:
        directions = [routes.submit(transfer, a.stdout, b.stdin), routes.submit(transfer, b.stdout, a.stdin)]
        try:
            if a.wait(timeout=240) != 0 or b.wait(timeout=45) != 0:
                raise ValueError("one reliable-chat endpoint did not complete its conversation")
        finally:
            for endpoint in (a, b):
                if endpoint.poll() is None:
                    endpoint.kill()
                    endpoint.wait()
    return [direction.result() for direction in directions]


def verify_capture(pcm: bytearray, transmissions: list[dict], origin: dict, destination: dict,
                   expected_losses: set[str]) -> dict:
    from awlp.chat_arq import unwrap

    received = [item.message for item in iter_pcm(BytesIO(pcm), RATE)]
    kept = [item for item in transmissions if item["loss"] is None]
    if ([codec.encode(message) for message in received] != [codec.encode(item["message"]) for item in kept]
            or len(pcm) != sum(item["pcm_bytes"] for item in kept)):
        raise ValueError("the independent scan did not recover every retained transport frame exactly")
    view = memoryview(pcm)
    offset = 0
    for item in kept:
        end = offset + item["pcm_bytes"]
        if sha256(view[offset:end]).hexdigest() != item["pcm_sha256"]:
            raise ValueError("the channel changed a frame outside the scheduled loss")
        offset = end
    dropped = [item for item in transmissions if item["loss"] is not None]
    if len(dropped) != len(expected_losses) or {item["loss"] for item in dropped} != expected_losses:
        raise ValueError("the experiment did not lose exactly the selected transport frames")
    losses = {}
    for missing in dropped:
        retry = next((item for item in kept if item["message"] == missing["message"]), None)
        if retry is None or retry["pcm_sha256"] != missing["pcm_sha256"] or retry["pcm_bytes"] != missing["pcm_bytes"]:
            raise ValueError("the dropped transport frame did not receive a sample-exact retransmission")
        logical = missing["logical"]
        losses[missing["loss"]] = {
            "transport_id": missing["message"]["id"], "direction": missing["direction"],
            "logical_kind": None if logical is None else logical["kind"],
            "logical_state": None if logical is None else logical["fields"].get("state"),
            "pcm_bytes": missing["pcm_bytes"], "pcm_sha256": missing["pcm_sha256"], "retry_matches_pcm": True,
        }
    unique: dict[tuple[int, str, int], bytes] = {}
    for message in received:
        session, direction, logical = unwrap(message)
        if logical is not None:
            key = (session, direction, message["id"])
            canonical = codec.encode(logical)
            if unique.setdefault(key, canonical) != canonical:
                raise ValueError("decoded retransmissions disagreed on a transaction's semantic message")
    sent = [codec.encode(item["message"]) for item in origin["wire"] if item["direction"] == "send"]
    received_logically = [codec.encode(item["message"]) for item in destination["wire"] if item["direction"] == "receive"]
    if list(unique.values()) != sent or sent != received_logically:
        raise ValueError("the decoded transport frames did not reproduce both endpoints' logical transcript exactly once")
    return {"transmission_attempts": len(transmissions), "decoded_frames": len(received),
            "unique_logical_frames": len(unique),
            "original_speed_seconds": len(pcm) / (2 * RATE), "dropped_frames": losses}


def compare(folder: Path, *, seed: int, carrier: str, timeout: float) -> dict:
    route = f"walk_{random.Random(seed).randrange(10_000_000):07d}"
    dry = ["not", ["wet", route]]
    commands, reports, frame_logs = [], [], []
    for role in ("start", "answer"):
        local = folder / role
        local.mkdir(parents=True, exist_ok=True)
        start = role == "start"
        facts = [{"id": "route-wetness", "literal": dry}] if start else [
            {"id": "route-survey", "literal": ["intact", route]},
        ]
        knowledge = save(local / "knowledge.json", {"facts": facts})
        report, frame_log = local / "report.json", local / "transmissions.json"
        intent = f"Find out if recent rain makes it unsafe to walk {route}" if start else "Check the received route"
        command = [sys.executable, str(Path(__file__).resolve()), "--worker", role, str(frame_log), "chat", role,
                   "--intent", intent, "--knowledge", str(knowledge), "--report", str(report), "--carrier", carrier,
                   "--max-turns", "3", "--reliable", "--retries", "2", "--timeout", str(timeout)]
        if start:
            command.append("--shared-definitions")
        commands.append(command)
        reports.append(report)
        frame_logs.append(frame_log)
    directional_pcm = run_peers(commands)
    sender, receiver = (json.loads(report.read_text(encoding="utf-8")) for report in reports)
    verify_chat_history(sender)
    verify_chat_history(receiver)
    history = sender["history"]
    mirrored = [{**turn, "speaker": "peer" if turn["speaker"] == "self" else "self"} for turn in history]
    if (sender["protocol"] != SHARED_PROTOCOL or receiver["protocol"] != SHARED_PROTOCOL
            or sender["catalog"] != receiver["catalog"] or receiver["history"] != mirrored
            or [turn["act"]["act"] for turn in history] != ["define", "ask", "ask"]
            or [turn["outcome"]["state"] for turn in history] != ["definition-checked", "false", "true"]
            or history[1]["act"] != {"act": "ask", "ask": ["wet", route]}
            or history[1]["outcome"]["value"]["refute"] != ["route-wetness"]
            or history[2]["act"] != {"act": "ask", "ask": ["rain_passage"], "with": [dry]}
            or history[2]["outcome"]["value"]["support"] != ["premise:0", "route-survey"]):
        raise ValueError("the retries changed the conversation, its catalog or its evidence")
    audio = {}
    for direction, pcm, log, origin, destination, losses in zip(
            ("a_to_b", "b_to_a"), directional_pcm, frame_logs, (sender, receiver), (receiver, sender),
            ({"opening-poll"}, {"definition-receipt", "closing-receipt"}), strict=True):
        transmissions = json.loads(log.read_text(encoding="utf-8"))
        audio[direction] = verify_capture(pcm, transmissions, origin, destination, losses)
    if not receiver["transport"]["finish_seen"]:
        raise ValueError("the follower did not receive the end marker after recovering the closing receipt")
    return {"version": __version__, "platform": platform.system(), "python": platform.python_version(),
            "protocol": SHARED_PROTOCOL, "model": "local HTTP-interface substitute", "carrier": carrier,
            "seed": seed, "route": route, "attempt_timeout_seconds": timeout, "history": history, "audio": audio,
            "transport": {"start": sender["transport"], "answer": receiver["transport"]}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    parser.add_argument("--timeout", type=float, default=15, help="link attempt budget for unpaced PCM")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    print(save(args.out / "results.json", compare(args.out, seed=args.seed, carrier=args.carrier, timeout=args.timeout)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2], Path(sys.argv[3]), sys.argv[4:])
    else:
        main()
