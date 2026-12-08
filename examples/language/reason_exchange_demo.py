"""Ask twelve frozen why questions over original-speed cat WAVs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.open_witness_demo import save
from examples.language.question_exchange_demo import exchange
from experiments.language_progress import audit_current
from experiments.reason_cases import CASES

WORK = ROOT / "runs/language-dev91/reason-exchange"
OUTPUT = ROOT / "experiments/results/reason-exchanges-dev91.json"


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in CASES]
    if {case["id"] for case in cases} != CASES.keys():
        raise ValueError("missing reviewed why questions")
    WORK.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (WORK / case["id"]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as workers:
        exchanges = list(workers.map(partial(exchange, work=WORK), enumerate(cases, 9101)))
    save(OUTPUT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference receivers", "model_tokens": None,
                  "command": ["python", "examples/language/reason_exchange_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} reasons queries, {sum(len(row['trials']) for row in exchanges)} replies, "
          f"and {len(exchanges)} scope refusals.")


if __name__ == "__main__":
    main()
