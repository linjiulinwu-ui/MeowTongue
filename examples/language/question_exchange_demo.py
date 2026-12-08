"""Send who and when queries by original-speed cat calls and recover binding rows."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import invoke, recorded, save
from experiments.language_progress import audit_current
from experiments.question_cases import IDS

WORK = ROOT / "runs/language-dev86/question-exchange"
RESULT = ROOT / "experiments/results/question-exchanges-dev86.json"


def exchange(pair: tuple[int, dict], *, work: Path = WORK) -> dict:
    ident, case = pair
    directory = work / case["id"]
    directory.mkdir(parents=True, exist_ok=True)
    body, scope, question = (directory / name for name in ("question.json", "domains.json", "question.wav"))
    save(body, case["question"])
    save(scope, case["domains"])
    utterance = encode(body, question, ident, scope)
    trials = {}
    for label, trial in case["trials"].items():
        path = directory / f"{label}-knowledge.json"
        reply = directory / f"{label}-reply.wav"
        save(path, {"domains": case["domains"], "facts": trial["facts"]})
        sent = invoke("awlp.open_language", "receive", str(question), str(reply), "--knowledge", str(path))
        heard = recorded(reply)
        if heard["decoded"] != sent or sent["kind"] != "ack" or sent["fields"] != {
                **trial["reply"], "context": ident}:
            raise ValueError(f"voice reply changed an answer row: {case['id']}/{label}")
        trials[label] = heard
    variable, domain = next(iter(case["question"]["bind"].items()))
    shortened = {**case["domains"], domain: case["domains"][domain][:-1]}
    mismatch_path, mismatch_wav = directory / "different-scope.json", directory / "different-scope.wav"
    save(mismatch_path, {"domains": shortened, "facts": []})
    refusal = invoke("awlp.open_language", "receive", str(question), str(mismatch_wav),
                     "--knowledge", str(mismatch_path))
    mismatch = recorded(mismatch_wav)
    if mismatch["decoded"] != refusal or refusal["kind"] != "error" or refusal["fields"] != {
            "context": ident, "detail": "domain-mismatch"}:
        raise ValueError(f"mismatched {variable} scope was accepted")
    return {"id": case["id"], "text": case["text"], "question": utterance, "trials": trials,
            "mismatched_scope": mismatch}


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in IDS]
    if {case["id"] for case in cases} != set(IDS):
        raise ValueError("missing reviewed binding questions")
    with ThreadPoolExecutor(max_workers=3) as pool:
        exchanges = list(pool.map(exchange, enumerate(cases, 8601)))
    save(RESULT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference receivers", "model_tokens": None,
                  "command": ["python", "examples/language/question_exchange_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} questions and {sum(len(row['trials']) for row in exchanges)} evidence replies.")


if __name__ == "__main__":
    main()
