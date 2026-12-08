"""Replay frozen counts, comparisons and causal assertions through cat-call PCM."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.open_witness_demo import save
from examples.language.polarity_order_demo import exchange
from experiments.language_progress import audit_current
from experiments.scoped_evidence_checkpoint import IDS, MEDIA, WORK


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in IDS]
    if len(cases) != len(IDS):
        raise ValueError("the scoped evidence demo is missing frozen readings")
    for case in cases:
        (WORK / case["id"]).mkdir(parents=True, exist_ok=True)
    deliver = partial(exchange, work=WORK, first_id=9800)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(deliver, enumerate(cases)))
    save(MEDIA, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                 "model": "independent local AWLP reference receivers", "model_tokens": None,
                 "command": ["python", "examples/language/scoped_evidence_demo.py"],
                 "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": rows})
    print(f"Decoded {len(rows)} frozen readings and {sum(len(row['trials']) for row in rows)} evidence replies.")


if __name__ == "__main__":
    main()
