"""Verify an unscripted sequence of typed questions with two PCM-only peers."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from unittest.mock import patch
import wave
from hashlib import sha256

from awlp import __version__, codec, open_language
from awlp.chat_compact import PROTOCOL as COMPACT_PROTOCOL, SHARED_PROTOCOL, Vocabulary
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from awlp.live_chat import PROTOCOL
from awlp.meow_compact import RATE
from awlp.meow_input import iter_pcm

from natural_session_demo import MOCK_MODEL, MOCK_URL, save
from session_demo import transfer


def choose(payload: dict) -> dict | None:
    """Model substitute whose next act depends on the received turn and computed evidence."""
    history = payload["history"]
    catalog = payload.get("catalog")
    if not history:
        route = payload["intent"].split()[-1]
        if catalog is not None:
            return {"act": "define", "define": [{"name": "rain_passage", "params": [],
                    "body": ["and", ["intact", route], ["not", ["wet", route]]]}],
                    "gloss": {"rain_passage": "The named route remains usable after rainfall."}}
        return {"act": "ask", "ask": ["rain_passage", route], "define": [
            {"name": "rain_passage", "params": ["?path"],
             "body": ["and", ["intact", "?path"], ["not", ["wet", "?path"]]]},
        ]}
    last = history[-1]
    heard, result = last["act"], last["outcome"]
    if last["speaker"] != "peer":
        raise ValueError("model was asked to speak before hearing the other peer")
    if catalog is not None:
        definition, = catalog["definitions"]
        route = definition["body"][1][1]
        if heard["act"] == "define":
            if result["state"] != "definition-checked" or definition != heard["define"][0]:
                raise ValueError("shared definition was not acknowledged")
            return {"act": "ask", "ask": ["wet", route]}
        if heard["ask"] == ["wet", route]:
            premise = heard["ask"] if result["state"] == "true" else ["not", heard["ask"]]
            return {"act": "ask", "ask": [definition["name"]], "with": [premise]}
        if heard["ask"] == [definition["name"]]:
            predicate, criterion = {"true": ("verified_by", "survey"), "false": ("obstructed", "rain")}[result["state"]]
            return {"act": "ask", "ask": [predicate, route, criterion]}
        return None
    if "define" in heard and "with" not in heard:
        if result["state"] != "unknown" or not result["value"]["need"]:
            raise ValueError("expected a specific missing observation")
        return {"act": "ask", "ask": result["value"]["need"][0]}
    if heard["ask"][0] == "wet":
        original = history[0]["act"]
        if heard["ask"] != ["wet", original["ask"][1]] or result["state"] not in {"true", "false"}:
            raise ValueError("the other peer did not request the missing evidence")
        premise = heard["ask"] if result["state"] == "true" else ["not", heard["ask"]]
        return {**original, "with": [premise]}
    if "with" in heard:
        follow_up = {"true": "verified_by", "false": "obstructed"}[result["state"]]
        return {"act": "ask", "ask": [follow_up, heard["ask"][1], "survey" if follow_up == "verified_by" else "rain"]}
    return None


def worker(argv: list[str]) -> None:
    def urlopen(request, *, timeout):
        input_data = json.loads(request.data)
        if request.full_url != MOCK_URL or timeout != 30 or input_data["model"] != MOCK_MODEL:
            raise ValueError("unexpected HTTP model configuration")
        prompt = input_data["messages"][0]["content"]
        if any(secret in prompt for secret in ("route-survey", "route-wetness", "never_disclose")):
            raise ValueError("local evidence database entered the model prompt")
        payload = json.loads(input_data["messages"][1]["content"])
        if set(payload) not in ({"history", "intent"}, {"history", "intent", "catalog"}) or "never_disclose" in input_data["messages"][1]["content"]:
            raise ValueError("unexpected model input")
        content = json.dumps({"say": choose(payload)})
        return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    with patch.dict(os.environ, AWLP_LLM_URL=MOCK_URL, AWLP_LLM_MODEL=MOCK_MODEL, AWLP_LLM_KEY=""), \
            patch("awlp.agents.urllib.request.urlopen", side_effect=urlopen), \
            patch.object(sys, "argv", [sys.argv[0], *argv]):
        open_language.main()


def relay_chat(start: list[str], peer: list[str], reports: list[Path], *, timeout: float = 120,
               environments: tuple[dict | None, dict | None] = (None, None),
               capture_folder: Path | None = None) -> tuple[dict, dict, dict]:
    """Run independent peers and verify both captures against their local transcripts."""
    with subprocess.Popen(start, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=environments[0]) as a, \
            subprocess.Popen(peer, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=environments[1]) as b, \
            ThreadPoolExecutor(max_workers=2) as relay:
        recorded = [relay.submit(transfer, a.stdout, b.stdin), relay.submit(transfer, b.stdout, a.stdin)]
        try:
            if a.wait(timeout=timeout) or b.wait(timeout=30):
                raise ValueError("an independent live chat endpoint exited unsuccessfully")
        finally:
            for endpoint in (a, b):
                if endpoint.poll() is None:
                    endpoint.kill()
                    endpoint.wait()
    sender, receiver = (json.loads(path.read_text(encoding="utf-8")) for path in reports)
    audio = {}
    for direction, capture, origin, destination in zip(("a_to_b", "b_to_a"), recorded, (sender, receiver),
                                                       (receiver, sender), strict=True):
        pcm = capture.result()
        frames = [codec.encode(frame.message) for frame in iter_pcm(BytesIO(pcm), RATE)]
        sent = [codec.encode(event["message"]) for event in origin["wire"] if event["direction"] == "send"]
        got = [codec.encode(event["message"]) for event in destination["wire"] if event["direction"] == "receive"]
        if frames != sent or frames != got:
            raise ValueError(f"the {direction} acoustic transcript differed from an endpoint's report")
        audio[direction] = {"frames": len(frames), "seconds": len(pcm) / (2 * RATE)}
        if capture_folder is not None:
            path = capture_folder / f"{direction}.wav"
            with wave.open(str(path), "wb") as recording:
                recording.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                recording.writeframes(pcm)
            audio[direction]["wav_sha256"] = sha256(path.read_bytes()).hexdigest()
    return sender, receiver, audio


def verify_chat_history(report: dict) -> None:
    """Bind the semantic history to the request and reply frames checked by relay_chat."""
    protocol, wire, history = report["protocol"], report["wire"], report["history"]
    if (len(wire) != 2 * len(history) + 4 or wire[0]["message"]["kind"] != "hello"
            or wire[1]["message"]["fields"].get("state") != "ready" or wire[-2]["message"]["kind"] != "close"
            or wire[-1]["message"]["fields"].get("state") != "closed"):
        raise ValueError("the conversation frame count or boundaries did not match its history")
    vocabulary, definitions = Vocabulary(), Definitions()
    previous = wire[0]["message"]["id"]
    for index, turn in enumerate(history):
        request, reply = wire[2 + 2 * index:4 + 2 * index]
        directions = ("send", "receive") if turn["speaker"] == "self" else ("receive", "send")
        message, receipt = request["message"], reply["message"]
        if ((request["direction"], reply["direction"]) != directions or message["kind"] != "request"
                or message["fields"].get("context") != previous or receipt["kind"] != "ack"
                or receipt["fields"].get("context") != message["id"]):
            raise ValueError("the request and its acknowledgement did not match the reported turn")
        expanded = vocabulary.expand(message, catalog_id=definitions.fingerprint)
        act, fields = turn["act"], receipt["fields"]
        outcome = {"state": fields.get("state"), "value": fields.get("value")}
        if (expanded["fields"]["value"] != act or outcome != turn["outcome"]
                or expanded["fields"].get(CATALOG_FIELD) != definitions.fingerprint):
            raise ValueError("the audio-transmitted act or result differed from the semantic history")
        if act["act"] == "define" and (outcome["state"] != "definition-checked" or outcome["value"] !=
                                       {"act": "define", "definition_digest": open_language._fingerprint(act)}):
            raise ValueError("the received acknowledgement did not confirm the speech-act definition")
        if protocol != PROTOCOL:
            vocabulary.confirm(act)
        if protocol == SHARED_PROTOCOL:
            definitions.confirm(act)
        previous = message["id"]
    if protocol == SHARED_PROTOCOL and report["catalog"] != definitions.snapshot():
        raise ValueError("the acknowledged dictionary differed from the reconstructed history")


def compare(folder: Path, *, seed: int, carrier: str, compact: bool = False, shared: bool = False) -> dict:
    route = f"walk_{random.Random(seed).randrange(10_000_000):07d}"
    expected_protocol = SHARED_PROTOCOL if shared else (COMPACT_PROTOCOL if compact else PROTOCOL)
    cases = {}
    for wet in (False, True):
        name = "wet" if wet else "dry"
        found = ["wet", route] if wet else ["not", ["wet", route]]
        known = save(folder / f"{name}-a-input.json", {"facts": [
            {"id": "route-wetness", "literal": found},
            {"id": "independent-check", "literal": ["verified_by", route, "survey"]},
            {"id": "rain-log", "literal": ["obstructed", route, "rain"]},
            {"id": "unused-item", "literal": ["available", "never_disclose"]},
        ]})
        observations = save(folder / f"{name}-b-input.json", {"facts": [
            {"id": "route-survey", "literal": ["intact", route]},
        ]})
        peer_reports = [folder / f"{name}-{role}-report.json" for role in ("a", "b")]
        app = [sys.executable, str(Path(__file__).resolve()), "--worker", "chat"]
        start = [*app, "start", "--intent", f"Find out if recent rain makes it unsafe to walk {route}",
                 "--knowledge", str(known), "--report", str(peer_reports[0]), "--carrier", carrier]
        if shared:
            start.append("--shared-definitions")
        elif compact:
            start.append("--compact")
        peer = [*app, "answer", "--intent", "Help determine whether the route can be used",
                "--knowledge", str(observations), "--report", str(peer_reports[1]), "--carrier", carrier,
                "--max-turns", "5"]
        sender, receiver, audio = relay_chat(start, peer, peer_reports)
        if any(direction["frames"] != 6 for direction in audio.values()):
            raise ValueError("unexpected number of acoustic frames")
        history = sender["history"]
        incoming_history = [{**item, "speaker": "self" if item["speaker"] == "peer" else "peer"}
                            for item in receiver["history"]]
        if sender["protocol"] != expected_protocol or receiver["protocol"] != expected_protocol or history != incoming_history:
            raise ValueError("independent agents disagreed about the exchanged acts")
        verify_chat_history(sender)
        verify_chat_history(receiver)
        if shared and (sender["catalog"] != receiver["catalog"] or history[2]["act"].keys() != {"act", "ask", "with"}):
            raise ValueError("the peers did not reuse the same acknowledged definition")
        first_state = "definition-checked" if shared else "unknown"
        if ([turn["speaker"] for turn in history] != ["self", "peer", "self", "peer"]
                or [turn["outcome"]["state"] for turn in history] != [first_state, "true" if wet else "false",
                                                                     "false" if wet else "true", "true"]
                or history[1]["act"]["ask"] != ["wet", route]
                or history[2]["act"]["with"] != [found]
                or history[3]["act"]["ask"] != (["obstructed", route, "rain"] if wet else ["verified_by", route, "survey"])
                or sender["max_turns"] != 5 or receiver["max_turns"] != 5
                or sender["wire"][-1]["message"]["fields"]["state"] != "closed"):
            raise ValueError("expected different follow-up questions after the new evidence")
        cases[name] = {"history": history, "audio": audio, "negotiated_max_turns": 5}
        if shared:
            cases[name]["catalog"] = sender["catalog"]
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "model": "evidence-driven HTTP transport substitute", "carrier": carrier, "seed": seed,
            "route": route, "protocol": expected_protocol, "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--carrier", default="brief-meow")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--compact", action="store_true")
    modes.add_argument("--shared-definitions", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    print(save(args.out / "results.json", compare(args.out, seed=args.seed, carrier=args.carrier,
                                               compact=args.compact, shared=args.shared_definitions)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2:])
    else:
        main()
