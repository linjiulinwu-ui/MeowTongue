"""Send the final frozen benchmark readings as original-speed cat-call WAVs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.contextual_language_demo import record
from examples.language.open_witness_demo import save
from experiments.final_logic_checkpoint import IDS, MEDIA, WORK
from experiments.language_progress import audit_current


def main() -> None:
    audit = audit_current()
    cases = [row for row in audit["requalified"] if row["id"] in IDS]
    if {case["id"] for case in cases} != IDS:
        raise ValueError("the final frozen recordings need the full new cohort")
    WORK.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (WORK / case["id"]).mkdir(exist_ok=True)
    encode = partial(record, work=WORK, first_id=10600, stride=4)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(encode, enumerate(cases)))
    save(MEDIA, {"version": __version__, "date": date.today().isoformat(), "seed": None, "model_tokens": None,
                 "model": "local AWLP reference agents and independent local evidence",
                 "command": ["python", "examples/language/final_logic_demo.py"],
                 "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": rows})
    print(f"Recovered {len(rows)} readings and {sum(len(row['trials']) for row in rows)} primary replies.")


if __name__ == "__main__":
    main()
