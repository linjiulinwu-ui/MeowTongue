"""Exchange requests and definitions through WAV and PCM-only shared sessions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.compound_logic_demo import encode
from examples.language.definition_chat_demo import run_world
from examples.language.open_witness_demo import save
from examples.language.polarity_order_demo import _evidence, exchange, scope_refusal
from examples.language.qualified_exchange_demo import receive
from experiments.language_progress import audit_current
from experiments.operational_checkpoint import IDS, MEDIA, SHARED, SHARED_TRIALS, SHARED_WORK, WORK

FIRST_ID = 10000


def record(item: tuple[int, dict]) -> dict:
    index, case = item
    if case["statement"]["act"] == "request":
        return exchange(item, work=WORK, first_id=FIRST_ID)
    ident, domains = FIRST_ID + index * 3, case["domains"]
    folder = WORK / case["id"]
    scope = folder / "scope.json" if domains else None
    if scope is not None:
        save(scope, domains)
    body, wav = folder / "primary.json", folder / "primary.wav"
    save(body, case["statement"])
    primary = encode(body, wav, ident, scope)
    receipt = receive(wav, "primary", [], "definition-checked", work=folder, domains=domains)
    if receipt["decoded"]["fields"] != {**case["receipt"], "context": ident}:
        raise ValueError("the definition receipt changed")
    question = {**case["shared_question"], "define": primary["decoded"]["fields"]["value"]["define"]}
    if question != case["question"]:
        raise ValueError("the follow-up did not use the heard definition")
    question_path, wav = folder / "question.json", folder / "question.wav"
    save(question_path, question)
    asked = encode(question_path, wav, ident + 1, scope)
    result = {"id": case["id"], "text": case["text"], "primary": primary, "receipt": receipt,
              "question": asked, "trials": _evidence(wav, case["trials"], ident + 1, folder, domains)}
    if domains:
        result["scope_refusal"] = scope_refusal(wav, ident + 1, domains, folder)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shared", action="store_true", help="run independent peers with a negotiated local codebook")
    options = parser.parse_args()
    audit = audit_current()
    cases = {row["id"]: row for row in audit["requalified"] if row["id"] in IDS}
    if cases.keys() != IDS:
        raise ValueError("the demo is missing a frozen definition or request")
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None, "model_tokens": None,
              "model": "local AWLP reference sender and independent receiver",
              "command": ["python", "examples/language/operational_language_demo.py", *sys.argv[1:]],
              "corpus_sha256": audit["frozen_corpus_sha256"]}
    if options.shared:
        fixtures = [(cases[ident], key, cases[ident]["trials"][key], False) for ident, key in sorted(SHARED_TRIALS)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            sessions = dict(pool.map(partial(run_world, work=SHARED_WORK), fixtures))
        save(SHARED, {**report, "sessions": sessions})
        print(f"Recovered {len(sessions)} conversations that reuse a learned word without resending its definition.")
    else:
        for ident in cases:
            (WORK / ident).mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(record, enumerate(cases.values())))
        save(MEDIA, {**report, "exchanges": rows})
        print(f"Recovered {len(rows)} readings and {sum(len(row['trials']) for row in rows)} evidence replies.")


if __name__ == "__main__":
    main()
