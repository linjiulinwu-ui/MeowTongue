"""Exchange six time questions and their evidence over original-speed cat sounds."""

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
from experiments.time_questions import IDS

WORK = ROOT / "runs/language-dev87/time-exchange"


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in IDS]
    if {row["id"] for row in cases} != set(IDS):
        raise ValueError("some audited time questions are missing")
    with ThreadPoolExecutor(max_workers=3) as pool:
        exchanges = list(pool.map(partial(exchange, work=WORK), enumerate(cases, 8701)))
    output = ROOT / "experiments/results/time-question-exchanges-dev87.json"
    save(output, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference receivers", "model_tokens": None,
                  "command": ["python", "examples/language/time_questions_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} questions and {sum(len(row['trials']) for row in exchanges)} time replies.")


if __name__ == "__main__":
    main()
