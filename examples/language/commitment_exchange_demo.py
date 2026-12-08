"""Quote a promise over a cat-call WAV, then ask for independent evidence."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, commitment
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.qualified_exchange_demo import receive
from examples.language.question_exchange_demo import exchange as ask
from experiments.commitment_cases import CASES
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev94/commitment-exchange"


def exchange(item: tuple[int, dict]) -> dict:
    index, case = item
    ident = 9401 + index * 2
    folder = WORK / case["id"]
    body, wav = folder / "statement.json", folder / "statement.wav"
    save(body, case["statement"])
    heard = encode(body, wav, ident, None)
    restored = heard["decoded"]["fields"]["value"]
    assessment, scope = commitment.assessment(restored)
    if restored != case["statement"] or assessment != case["question"] or scope != case["domains"]:
        raise ValueError(f"the decoded promise changed in {case['id']}")
    receipt = receive(wav, "statement", [], "received", work=folder)
    if receipt["decoded"]["fields"] != {"context": ident, "state": "received", "value": {"act": "assert"}}:
        raise ValueError("the promise receipt changed the speech act")
    checked = ask((ident + 1, {**case, "question": assessment, "domains": scope}), work=WORK)
    return {**checked, "statement": heard, "statement_receipt": receipt}


def main() -> None:
    audit = audit_current()
    rows = [case for case in audit["requalified"] if case["id"] in CASES]
    if {case["id"] for case in rows} != CASES.keys():
        raise ValueError("missing commitment cases")
    WORK.mkdir(parents=True, exist_ok=True)
    for case in rows:
        (WORK / case["id"]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        exchanges = list(pool.map(exchange, enumerate(rows)))
    save(ROOT / "experiments/results/commitment-exchanges-dev94.json", {
        "version": __version__, "date": date.today().isoformat(), "seed": None,
        "model": "independent local AWLP reference receivers", "model_tokens": None,
        "command": ["python", "examples/language/commitment_exchange_demo.py"],
        "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges,
    })
    print(f"Decoded {len(exchanges)} commitments and {sum(len(row['trials']) for row in exchanges)} evidence replies.")


if __name__ == "__main__":
    main()
