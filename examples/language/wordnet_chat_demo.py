"""Check a new shared term over cat audio using a receiver-only WordNet index."""

import argparse
from contextlib import closing
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import random
import sys
from unittest.mock import patch

from awlp import __version__, open_language, wordnet
from awlp.chat_compact import SHARED_PROTOCOL
from awlp.meow_compact import COMPACT_PROFILES

from live_chat_demo import relay_chat, verify_chat_history
from natural_session_demo import MOCK_MODEL, MOCK_URL, save


ATOM = ["oewn_kind_of", "oewn-02124272-n", "oewn-01864419-n"]
HANDOFF = "Which shared term should I check?"


def worker(argv: list[str]) -> None:
    def urlopen(request, *, timeout):
        payload = json.loads(request.data)
        if request.full_url != MOCK_URL or timeout != 30 or payload["model"] != MOCK_MODEL:
            raise ValueError("unexpected model request")
        context = json.loads(payload["messages"][1]["content"])
        intent = json.loads(context["intent"])
        history = context["history"]
        if intent["role"] == "sender" and not history:
            act = {"act": "define", "define": [intent["definition"]]}
        elif intent["role"] == "receiver" and len(history) == 1:
            act = {"act": "clarify", "detail": HANDOFF}
        elif intent["role"] == "sender" and history[-1]["act"] == {"act": "clarify", "detail": HANDOFF}:
            act = {"act": "ask", "ask": [intent["definition"]["name"]]}
        else:
            act = None
        reply = {"choices": [{"message": {"content": json.dumps({"say": act})}}]}
        return BytesIO(json.dumps(reply).encode())

    with patch.dict(os.environ, AWLP_LLM_URL=MOCK_URL, AWLP_LLM_MODEL=MOCK_MODEL, AWLP_LLM_KEY=""), \
            patch("awlp.agents.urllib.request.urlopen", side_effect=urlopen), \
            patch.object(sys, "argv", [sys.argv[0], *argv]):
        open_language.main()


def compare(out: Path, index: Path, *, carrier: str, seed: int) -> dict:
    with closing(wordnet.WordNet(index)) as dictionary:
        stats = dictionary.statistics()
        support = sorted(dictionary.evidence(tuple(ATOM)) or ())
    source_ids = {f"oewn2025:{sense}" for sense in ATOM[1:]}
    if not source_ids <= set(support):
        raise ValueError("the pinned index did not provide the expected cat-to-mammal path")

    name = f"pet_{random.Random(seed).getrandbits(28):07x}"
    definition = {"name": name, "params": [], "body": ATOM}
    application = [sys.executable, str(Path(__file__).resolve()), "--worker", "chat"]
    results = {}
    for use_index, expected in ((False, "unknown"), (True, "true")):
        folder = out / ("indexed" if use_index else "unindexed")
        commands, reports = [], []
        for role, mode in (("sender", "start"), ("receiver", "answer")):
            local = folder / role
            local.mkdir(parents=True, exist_ok=True)
            intent = {"role": role}
            if role == "sender":
                intent["definition"] = definition
            knowledge = save(local / "knowledge.json", {})
            report = local / "report.json"
            command = [*application, mode, "--intent", json.dumps(intent), "--knowledge", str(knowledge),
                       "--report", str(report), "--carrier", carrier, "--max-turns", "3"]
            if role == "sender":
                command.append("--shared-definitions")
            elif use_index:
                command.extend(["--wordnet", str(index)])
            commands.append(command)
            reports.append(report)
        sender, receiver, audio = relay_chat(*commands, reports)
        verify_chat_history(sender)
        verify_chat_history(receiver)
        history = sender["history"]
        verdict = {"state": expected, "support": support} if use_index else {"state": expected, "need": [ATOM]}
        if (sender["protocol"] != SHARED_PROTOCOL or receiver["protocol"] != SHARED_PROTOCOL
                or sender["catalog"] != receiver["catalog"] or sender["catalog"]["definitions"] != [definition]
                or [turn["act"]["act"] for turn in history] != ["define", "clarify", "ask"]
                or history[-1]["act"] != {"act": "ask", "ask": [name]}
                or history[-1]["outcome"] != {"state": expected, "value": verdict}
                or sum(direction["frames"] for direction in audio.values()) != 10):
            raise ValueError("the lexical dialogue did not reproduce the expected outcome over audio")
        results[expected] = {"receiver_wordnet": use_index, "history": history, "audio": audio}
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "protocol": SHARED_PROTOCOL, "carrier": carrier, "seed": seed, "definition": definition,
            "wordnet": stats, "policy": "scripted local HTTP-interface substitute", "cases": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wordnet", type=Path, required=True, help="Pinned Open English WordNet 2025 SQLite index")
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    parser.add_argument("--seed", type=int, default=20261127)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = compare(args.out, args.wordnet, carrier=args.carrier, seed=args.seed)
    print(save(args.out / "results.json", result))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2:])
    else:
        main()
