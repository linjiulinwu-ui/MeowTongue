"""Exchange attitudes and check quoted propositions separately over cat WAVs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, attitude
from examples.language.compound_logic_demo import encode, exchange as exchange_statement
from examples.language.open_witness_demo import save
from examples.language.qualified_exchange_demo import receive
from experiments.attitude_cases import CASES
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev89/attitude-exchange"


def exchange(item: tuple[int, dict]) -> dict:
    index, case = item
    result = exchange_statement(item, work=WORK, first_id=8900)
    recovered = attitude.read_assertion(result["primary"]["decoded"]["fields"]["value"])
    if recovered != {key: value for key, value in case["agreement"].items() if key != "scope"}:
        raise ValueError(f"the receiver recovered different quoted content for {case['id']}")
    folder = WORK / case["id"]
    source, audio = folder / "content-query.json", folder / "content-query.wav"
    save(source, {"act": "ask", "ask": recovered["content"]})
    query = encode(source, audio, 8950 + index, None)
    content_trials = {}
    for name, fixture in case["quoted_content_trials"].items():
        reply = receive(audio, name, fixture["facts"], fixture["expected"], work=folder)
        if reply["decoded"]["fields"] != {**fixture["received"], "context": query["decoded"]["id"]}:
            raise ValueError(f"the content query leaked an attitude into evidence: {case['id']}/{name}")
        content_trials[name] = reply
    return {**result, "recovered_attitude": recovered, "content_query": query, "content_trials": content_trials}


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in CASES]
    if {case["id"] for case in cases} != CASES.keys():
        raise ValueError("some attitude cases are missing from the frozen benchmark")
    with ThreadPoolExecutor(max_workers=3) as pool:
        exchanges = list(pool.map(exchange, enumerate(cases, 1)))
    save(ROOT / "experiments/results/attitude-exchanges-dev89.json", {
        "version": __version__, "date": date.today().isoformat(), "seed": None,
        "model": "independent local AWLP reference receivers", "model_tokens": None,
        "command": ["python", "examples/language/attitude_exchange_demo.py"],
        "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges,
    })
    print(f"Decoded {len(exchanges)} statements, {sum(len(row['trials']) for row in exchanges)} attitude replies "
          f"and {sum(len(row['content_trials']) for row in exchanges)} content replies.")


if __name__ == "__main__":
    main()
