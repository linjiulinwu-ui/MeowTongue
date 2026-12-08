"""Decode storage, exam return and leak response requests from original-speed cat calls."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.conditional_request_demo import exchange
from examples.language.open_witness_demo import save
from experiments.coverage_dev82 import CASES
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev82/event-condition-exchange"
REPORT = ROOT / "experiments/results/event-condition-exchange-dev82.json"


def main() -> None:
    cases = [row for row in audit_current()["requalified"] if row["id"] in CASES]
    for row in cases:
        (WORK / row["id"]).mkdir(parents=True, exist_ok=True)
    run = partial(exchange, directory=WORK)
    with ThreadPoolExecutor(max_workers=len(CASES)) as workers:
        results = list(workers.map(run, enumerate(cases, 821)))
    replies = sum(len(test["replies"]) for row in results for test in row["trials"].values())
    save(REPORT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "local AWLP reference engine", "model_tokens": None,
                  "command": ["python", "examples/language/event_condition_demo.py"],
                  "semantic_acts": {"requests": len(results), "evidence_replies": replies}, "exchanges": results})
    print(f"Recovered {len(results)} requests and {replies} evidence replies.")


if __name__ == "__main__":
    main()
