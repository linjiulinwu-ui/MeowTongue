"""Exchange an open bicycle statement over recorded calls and verify local evidence."""

from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, cat_voice, codec
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev74/open-witness"
RESULT = ROOT / "experiments/results/open-witness-dev74.json"
CATALOG = ROOT / "runs/language-dev74/cat-nouns.json"


def save(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def invoke(module: str, *args: str) -> dict:
    return json.loads(subprocess.check_output([sys.executable, "-X", "utf8", "-m", module, *args],
                                              cwd=ROOT, encoding="utf-8", timeout=90))


def recorded(path: Path) -> dict:
    frame = cat_voice.read(path)
    with wave.open(str(path)) as wav:
        seconds = wav.getnframes() / wav.getframerate()
    return {"decoded": frame, "canonical_packet_bytes": len(codec.encode(frame)),
            "original_speed_seconds": seconds, "sha256": sha256(path.read_bytes()).hexdigest()}


def source(mode: str, ident: str) -> tuple[Path, dict]:
    wav, script = WORK / f"{mode}.wav", WORK / f"{mode}.meow"
    options = ["--ask"] if mode == "question" else []
    sent = invoke("awlp.noun_lexicon", "--catalog", str(CATALOG), "open-witness", "自行车", "小周",
                  "--id", ident, "--wav", str(wav), "--meow", str(script), *options)
    received = recorded(wav)
    if received["decoded"] != sent or cat_script.decode(script.read_text(encoding="utf-8")) != sent:
        raise ValueError(f"{mode} did not survive WAV and Meowscript")
    return wav, received


def answer(wav: Path, name: str, facts: Path) -> dict:
    reply = WORK / f"{name}-reply.wav"
    sent = invoke("awlp.open_language", "receive", str(wav), str(reply), "--knowledge", str(facts))
    received = recorded(reply)
    if received["decoded"] != sent or received["decoded"]["kind"] != "ack":
        raise ValueError(f"{name} did not produce a valid recovered reply")
    return received


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    repair = next(item for item in audit_current()["requalified"] if item["id"] == "12-17")
    claim, claim_audio = source("claim", "741")
    query, query_audio = source("question", "742")
    if claim_audio["decoded"]["fields"]["value"] != repair["claim"]:
        raise ValueError("the catalog did not produce the frozen statement's approved formula")
    domains = repair["known_nonexhaustive_domain"]
    trials = {}
    for name, fixture in repair["trials"].items():
        facts = WORK / f"{name}-knowledge.json"
        save(facts, {"domains": domains, "facts": fixture["facts"]})
        response = answer(query, name, facts)
        fields = response["decoded"]["fields"]
        if fields.get("value") != fixture["received"] or fields["context"] != 742:
            raise ValueError(f"{name} changed the frozen evidence")
        trials[name] = {"receiver_facts": fixture["facts"], "result": response}
    receipt = answer(claim, "assertion", WORK / "absent-evidence-knowledge.json")
    if receipt["decoded"]["fields"].get("value") != {"act": "assert"}:
        raise ValueError("assertion changed its speech act")
    save(RESULT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "local AWLP reference engine", "model_tokens": None,
                  "command": ["python", "examples/language/open_witness_demo.py"],
                  "source_id": repair["id"], "source_text": repair["text"],
                  "semantic_acts": {"assert": 1, "ask": 1}, "nonexhaustive_local_domains": domains,
                  "claim": claim_audio, "receipt": receipt, "question": query_audio, "trials": trials})
    print(f"Recovered an assertion and {len(trials)} independent open-witness answers.")


if __name__ == "__main__":
    main()
