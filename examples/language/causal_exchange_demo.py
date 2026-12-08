"""Separate an actual cause from coincidence in decoded cat-call statements."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.compound_logic_demo import exchange
from examples.language.open_witness_demo import save
from experiments.coverage_dev79 import CASES
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev79/causal-exchange"
REPORT = ROOT / "experiments/results/causal-exchange-dev79.json"


def main() -> None:
    cases = [item for item in audit_current()["requalified"] if item["id"] in CASES]
    send = partial(exchange, work=WORK, first_id=7900)
    with ThreadPoolExecutor(max_workers=2) as workers:
        exchanges = list(workers.map(send, enumerate(cases, 1)))
    trials = sum(len(row["trials"]) for row in exchanges)
    save(REPORT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "local AWLP reference engine", "model_tokens": None,
                  "command": ["python", "examples/language/causal_exchange_demo.py"],
                  "semantic_acts": {"statements": len(exchanges), "evidence_replies": trials}, "exchanges": exchanges})
    print(f"Recovered {len(exchanges)} causal explanations and {trials} evidence replies.")


if __name__ == "__main__":
    main()
