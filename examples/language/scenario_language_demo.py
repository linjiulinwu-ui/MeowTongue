"""Transmit finite hypothetical scenarios through real cat calls and query receiver-owned evidence."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, scenario
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.polarity_order_demo import scope_refusal
from examples.language.qualified_exchange_demo import receive
from experiments.language_progress import _received, audit_baseline
from experiments.scenario_cases import reviewed_scenarios
from experiments.scenario_checkpoint import MEDIA, WORK


def record(pair: tuple[int, dict]) -> dict:
    index, case = pair
    ident = 10500 + index * 4
    folder = WORK / case["id"]
    domain = case["domains"]
    scope = folder / "scope.json"
    save(scope, domain)

    def send(name: str, body: dict, frame: int, agreed: Path | None) -> tuple[Path, dict]:
        path, wav = folder / f"{name}.json", folder / f"{name}.wav"
        save(path, body)
        return wav, encode(path, wav, frame, agreed)

    track, statement = send("statement", case["statement"], ident, scope)
    receipt = receive(track, "statement", [], "received", work=folder, domains=domain)
    hypothetical = scenario.read(statement["decoded"]["fields"]["value"])
    question = hypothetical.question()
    if question != case["question"]:
        raise ValueError("assessment did not use the heard hypothetical statement")
    track, heard = send("question", question, ident + 1, scope)
    responses = {}
    for name, fixture in case["trials"].items():
        model = case["world_models"][name]
        scoped, trace = hypothetical.evaluate_worlds(model["inputs"])
        literals = [*(row["literal"] for row in scoped["facts"]), *model["actual_facts"]]
        facts = [{"id": f"evidence:{i}", "literal": atom} for i, atom in enumerate(literals, 1)]
        if scoped["domains"] != domain or trace != model["world_trace"] or facts != fixture["facts"]:
            raise ValueError("receiver-local model no longer matches the independently reviewed fixtures")
        reply = receive(track, name, facts, fixture["expected"], work=folder, domains=domain)
        if reply["decoded"]["fields"] != {**fixture["reply"], "context": ident + 1}:
            raise ValueError("scenario reply changed its evidence state")
        responses[name] = reply
    refusal = scope_refusal(track, ident + 1, domain, folder)
    separation = {}
    for offset, (name, fixture) in enumerate(case["isolation"].items(), 2):
        track, asked = send(name, fixture["question"], ident + offset, None)
        reply = receive(track, name, fixture["facts"], fixture["expected"], work=folder)
        separation[name] = {"question": asked, "reply": reply}
    return {"id": case["id"], "text": case["text"], "statement": statement, "receipt": receipt,
            "question": heard, "trials": responses, "isolation": separation, "scope_refusal": refusal}


def main() -> None:
    path = ROOT / "data/coverage/corpus.jsonl"
    corpus = {row["id"]: row for line in path.read_bytes().splitlines() if (row := json.loads(line))}
    baseline = audit_baseline()
    cases = reviewed_scenarios(corpus, _received)
    WORK.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (WORK / case["id"]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        exchanges = list(pool.map(record, enumerate(cases)))
    save(MEDIA, {"version": __version__, "date": date.today().isoformat(), "seed": None, "model_tokens": None,
                 "model": "local AWLP reference agents and receiver-owned scenario rules",
                 "command": ["python", "examples/language/scenario_language_demo.py"],
                 "corpus_sha256": baseline["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} scenarios and {sum(len(row['trials']) for row in exchanges)} main replies.")


if __name__ == "__main__":
    main()
