"""Exchange two senses of 指针 and a frozen request over recorded cat calls."""

from contextlib import closing
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, wordnet
from examples.language.open_witness_demo import invoke, recorded, save
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev75/language-exchange"
REPORT = ROOT / "experiments/results/qualified-exchange-dev75.json"
CATALOG = ROOT / "runs/language-dev75/cat-nouns.json"
INDEX = ROOT / "runs/open-codebook-dev46/audit/lexicon.sqlite"


def receive(source: Path, name: str, facts: list[dict], expected: str, *, work: Path = WORK,
            domains: dict | None = None) -> dict:
    knowledge = work / f"{name}-knowledge.json"
    response = work / f"{name}-reply.wav"
    save(knowledge, {"facts": facts, "domains": domains or {}})
    frame = invoke("awlp.open_language", "receive", str(source), str(response), "--knowledge", str(knowledge))
    got = recorded(response)
    if got["decoded"] != frame or frame["kind"] != "ack" or frame["fields"]["state"] != expected:
        raise ValueError(f"{name} changed the evidence reply")
    return got


def qualifications() -> dict:
    variants = (("clock", "钟表指针", "oewn-03487606-n"), ("gauge", "仪表指针", "oewn-03821934-n"))
    records = {}
    for ident, (name, label, sense) in enumerate(variants, 751):
        sound, glyphs = WORK / f"{name}.wav", WORK / f"{name}.meow"
        sent = invoke("awlp.noun_lexicon", "--catalog", str(CATALOG), "open-witness", label, "修理台",
                      "--relation", "contains", "--ask", "--id", str(ident), "--wav", str(sound), "--meow", str(glyphs))
        heard = recorded(sound)
        if heard["decoded"] != sent or cat_script.decode(glyphs.read_text(encoding="utf-8")) != sent:
            raise ValueError(f"{label} changed across the recording or glyph round trip")
        if sent["fields"]["value"]["ask"][-1] != ["instance_of", "?w", sense]:
            raise ValueError(f"{label} did not use its pinned source sense")
        evidence = {}
        for world, _, present in variants:
            facts = [{"id": "located-on-bench", "literal": ["contains", "修理台", "零件甲"]},
                     {"id": f"observed-{world}", "literal": ["instance_of", "零件甲", present]}]
            expected = "true" if present == sense else "unknown"
            evidence[world] = {"facts": facts, "reply": receive(sound, f"{name}-{world}", facts, expected)}
        records[name] = {"label": label, "sense": sense, "query": heard, "peer_worlds": evidence}
    return {"source_label": "指针", "entries": records}


def chopping() -> dict:
    case = next(row for row in audit_current()["requalified"] if row["id"] == "07-08")
    sense = "oewn-01563365-v"
    with closing(wordnet.WordNet(INDEX)) as dictionary:
        lemma = next(row for row in dictionary.lookup("mince") if row["id"] == sense)
    if lemma["definition"] != "cut into small pieces":
        raise ValueError("the frozen action's source meaning changed")
    goal = case["request"]["goal"]
    recordings = {}
    for ident, (name, body) in enumerate((("request", case["request"]), ("goal-check", {"act": "ask", "ask": goal})), 753):
        source, sound = WORK / f"{name}.json", WORK / f"{name}.wav"
        save(source, body)
        sent = invoke("awlp.open_language", "encode", str(source), str(sound), "--id", str(ident))
        trace = recorded(sound)
        if trace["decoded"] != sent or sent["fields"]["value"] != body:
            raise ValueError(f"{name} changed across the recording")
        recordings[name] = trace
    receipt = receive(WORK / "request.wav", "request", [], "received")
    if receipt["decoded"]["fields"]["value"] != {"act": "request"}:
        raise ValueError("the receiver did not acknowledge a request")
    trials = {}
    for name, fixture in case["trials"].items():
        result = receive(WORK / "goal-check.wav", name, fixture["facts"], fixture["expected"])
        if result["decoded"]["fields"]["value"] != fixture["received"]:
            raise ValueError(f"{name} changed the goal evidence")
        trials[name] = {"facts": fixture["facts"], "reply": result}
    return {"id": case["id"], "text": case["text"], "action_source": lemma, "role_binding": case["role_binding"],
            "recordings": recordings, "request_receipt": receipt, "trials": trials}


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    demo = {"version": __version__, "date": date.today().isoformat(), "seed": None,
            "model": "local AWLP reference engine", "model_tokens": None,
            "command": ["python", "examples/language/qualified_exchange_demo.py"],
            "catalog_sha256": sha256(CATALOG.read_bytes()).hexdigest(),
            "semantic_acts": {"qualified_questions": 2, "frozen_request": 1, "goal_check": 1},
            "qualification": qualifications(), "request": chopping()}
    save(REPORT, demo)
    print("Recovered two qualified noun questions, a request, and the independent evidence replies.")


if __name__ == "__main__":
    main()
