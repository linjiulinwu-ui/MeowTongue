"""Send scoped facility statements and replay independent cat-call evidence."""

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
from experiments.coverage_dev78 import CASES
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev78/facility-exchange"
REPORT = ROOT / "experiments/results/facility-exchange-dev78.json"


def main() -> None:
    cases = [case for case in audit_current()["requalified"] if case["id"] in CASES]
    send = partial(exchange, work=WORK, first_id=7800)
    with ThreadPoolExecutor(max_workers=2) as workers:
        exchanges = list(workers.map(send, enumerate(cases, 1)))
    trials = sum(len(row["trials"]) for row in exchanges)
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "model_tokens": None,
              "command": ["python", "examples/language/facility_exchange_demo.py"],
              "semantic_acts": {"statements": len(exchanges), "evidence_replies": trials}, "exchanges": exchanges}
    save(REPORT, report)
    print(f"Recovered {len(exchanges)} facility statements and {trials} evidence replies.")


if __name__ == "__main__":
    main()
