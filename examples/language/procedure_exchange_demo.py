"""Ask for methods, then request step order based on what the sender hears."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, procedure_question
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.qualified_exchange_demo import receive
from examples.language.question_exchange_demo import exchange as exchange_question
from experiments.language_progress import audit_current
from experiments.procedure_cases import CASES

WORK = ROOT / "runs/language-dev93/procedure-exchange"


def exchange(item: tuple[int, dict]) -> dict:
    index, case = item
    exchange_id = 9301 + index * 3
    first = exchange_question((exchange_id, case), work=WORK)
    followups, choices = {}, {}
    for label, heard in first["trials"].items():
        chosen = procedure_question.supported_plan(heard["decoded"], exchange_id)
        choices[label] = chosen
        if chosen is None:
            continue
        fixture = case["step_followups"][chosen]
        directory = WORK / case["id"] / label
        directory.mkdir(exist_ok=True)
        body, scope, audio = (directory / name for name in ("question.json", "domains.json", "question.wav"))
        step_question = procedure_question.step_order(chosen)
        if step_question != fixture["question"]:
            raise ValueError("heard plan does not match the expected scoped step query")
        save(body, step_question)
        save(scope, fixture["domains"])
        question_id = exchange_id + len(followups) + 1
        captured = encode(body, audio, question_id, scope)
        labels = ["ordered"]
        if case["id"] == "05-14" and label == "first-has-evidence":
            labels.extend(("changed-order", "missing-position", "another-plan-ordinal", "conflicted-order"))
        trials = {}
        for key in labels:
            trial = fixture["trials"][key]
            received = receive(audio, key, trial["facts"], "bindings", work=directory, domains=fixture["domains"])
            packet = received["decoded"]
            order = procedure_question.confirmed_order(packet, question_id, fixture["domains"]["positions"])
            ordered = list(order) if order else None
            if ordered != trial["expected"] or packet["fields"] != {**trial["reply"], "context": question_id}:
                raise ValueError(f"heard step result changed {case['id']} {label}/{key}")
            trials[key] = {"order": ordered, "reply": received}
        followups[label] = {"plan": chosen, "question": captured, "trials": trials}
    if set(followups) != {"first-has-evidence", "alternative-has-evidence"}:
        raise ValueError("follow-up was sent without a single supported plan")
    return {**first, "choices": choices, "followups": followups}


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in CASES]
    if {case["id"] for case in cases} != CASES.keys():
        raise ValueError("missing reviewed method questions")
    WORK.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (WORK / case["id"]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        exchanges = list(pool.map(exchange, enumerate(cases)))
    output = ROOT / "experiments/results/procedure-exchanges-dev93.json"
    save(output, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference receivers", "model_tokens": None,
                  "command": ["python", "examples/language/procedure_exchange_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} method queries and {sum(len(row['followups']) for row in exchanges)} step queries.")


if __name__ == "__main__":
    main()
