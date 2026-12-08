"""Send a scoped actor question to an independent receiver over recorded-cat WAV."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import wave

from awlp import __version__, action_lexicon, cat_voice, codec

ACTORS = ["栗栗", "绵绵", "墨墨", "点点"]
EVENTS = ["门牌归还甲", "门牌归还乙"]
EXPECTED = {"栗栗": "true", "绵绵": "unknown", "墨墨": "false", "点点": "both"}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def channel_record(wav: Path, packet: dict) -> dict:
    with wave.open(str(wav), "rb") as audio:
        seconds = audio.getnframes() / audio.getframerate()
    return {"packet": packet, "pcm_sha256": sha256(wav.read_bytes()).hexdigest(), "original_speed_seconds": seconds,
            "canonical_packet_bytes": len(codec.encode(packet)), "semantic_acts": 1, "model_tokens": None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=Path("runs/language-dev67/cat-actions.json"))
    parser.add_argument("--work", type=Path, default=Path("runs/language-dev67/who"))
    parser.add_argument("--out", type=Path, default=Path("experiments/results/action-who-dev67.json"))
    args = parser.parse_args()
    catalog = action_lexicon.Actions.from_json(json.loads(args.catalog.read_bytes()))
    domains = {action_lexicon.EVENTS: EVENTS, action_lexicon.ACTORS: ACTORS}
    event, other = EVENTS
    support, unresolved, refuted, disputed = ACTORS
    actions = [
        ["happens", event], ["instance_of", event, catalog.lookup("归还").sense], ["patient_of", "门牌", event],
        ["agent_of", support, event], ["agent_of", disputed, event], ["not", ["agent_of", disputed, event]],
        ["not", ["agent_of", refuted, event]], ["not", ["agent_of", refuted, other]],
        ["not", ["agent_of", disputed, other]], ["agent_of", unresolved, other],
        ["happens", other], ["instance_of", other, catalog.lookup("归还").sense], ["patient_of", "门钥匙", other],
    ]
    knowledge = {"domains": domains, "facts": [{"id": f"f{i}", "literal": atom} for i, atom in enumerate(actions)]}
    public = args.work / "domains.json"
    private = args.work / "receiver.json"
    request = args.work / "question.wav"
    reply = args.work / "reply.wav"
    write_json(public, domains)
    write_json(private, knowledge)
    sender = [sys.executable, "-m", "awlp.action_lexicon", "--catalog", str(args.catalog), "who", "归还",
              "--domains", str(public), "--patient", "门牌", "--wav", str(request)]
    receiver = [sys.executable, "-m", "awlp.open_language", "receive", str(request), str(reply), "--knowledge", str(private)]
    sent = json.loads(subprocess.check_output(sender, encoding="utf-8", timeout=60))
    answered = json.loads(subprocess.check_output(receiver, encoding="utf-8", timeout=60))
    heard_question, heard_reply = cat_voice.read(request), cat_voice.read(reply)
    rows = heard_reply["fields"]["value"]["rows"]
    states = {row["bind"]["?actor"]: row["state"] for row in rows}
    if sent != heard_question or answered != heard_reply or states != EXPECTED:
        raise ValueError("received audio changed the question, reply or event-grounded actor results")
    result = {
        "version": __version__, "date": date.today().isoformat(), "seed": None, "model": "local AWLP reference engine",
        "command": ["python", "examples/language/action_who_demo.py", *sys.argv[1:]],
        "catalog_sha256": sha256(args.catalog.read_bytes()).hexdigest(),
        "public_domains": domains, "receiver_knowledge": knowledge,
        "question": channel_record(request, heard_question), "answer": channel_record(reply, heard_reply),
        "expected": EXPECTED, "decoded_states": states,
    }
    write_json(args.out, result)
    print(json.dumps(states, ensure_ascii=False))


if __name__ == "__main__":
    main()
