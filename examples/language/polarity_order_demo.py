"""Exchange scoped polarity and temporal readings over actual cat-call PCM."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import invoke, recorded, save
from examples.language.qualified_exchange_demo import receive
from experiments.event_order_cases import ORDERS
from experiments.language_progress import audit_current
from experiments.polarity_cases import READINGS

WORK = ROOT / "runs/language-dev96/polarity-order"
IDS = READINGS.keys() | ORDERS.keys() | {"01-02", "09-02"}


def _evidence(wav: Path, traces: dict, ident: int, folder: Path, domains: dict) -> dict:
    answers = {}
    for name, fixture in traces.items():
        trace = receive(wav, name, fixture["facts"], fixture["expected"], work=folder, domains=domains)
        if trace["decoded"]["fields"] != {**fixture["reply"], "context": ident}:
            raise ValueError(f"decoded evidence changed: {folder.name}/{name}")
        answers[name] = trace
    return answers


def scope_refusal(wav: Path, question_id: int, domains: dict, folder: Path) -> dict:
    mismatch, reply = folder / "different-scope.json", folder / "different-scope.wav"
    save(mismatch, {"domains": {key: members[:-1] for key, members in domains.items()}, "facts": []})
    rejected = invoke("awlp.open_language", "receive", str(wav), str(reply), "--knowledge", str(mismatch))
    trace = recorded(reply)
    if (trace["decoded"] != rejected or rejected["kind"] != "error"
            or rejected["fields"] != {"context": question_id, "detail": "domain-mismatch"}):
        raise ValueError("receiver accepted a changed finite scope")
    return trace


def exchange(item: tuple[int, dict], *, work: Path = WORK, first_id: int = 9600) -> dict:
    index, case = item
    ident = first_id + index * 3
    folder = work / case["id"]
    domains = case["domains"]
    scope = folder / "scope.json" if domains else None
    if scope is not None:
        save(scope, domains)
    body_file, wav = folder / "primary.json", folder / "primary.wav"
    save(body_file, case["statement"])
    primary = encode(body_file, wav, ident, scope)
    heard = primary["decoded"]["fields"]["value"]
    result = {"id": case["id"], "text": case["text"], "primary": primary}
    question, question_id = primary, ident
    if heard["act"] != "ask":
        receipt = receive(wav, "primary", [], "received", work=folder, domains=domains)
        if receipt["decoded"]["fields"] != {"context": ident, "state": "received", "value": {"act": heard["act"]}}:
            raise ValueError("primary receipt changed the speech act")
        result["receipt"] = receipt
        asked = {"act": "ask", "ask": heard["claim" if heard["act"] == "assert" else "goal"]}
        if asked != case["question"]:
            raise ValueError("assessment did not use the recovered assertion or request")
        question_path, wav = folder / "question.json", folder / "question.wav"
        save(question_path, asked)
        question_id = ident + 1
        question = encode(question_path, wav, question_id, scope)
    result.update(question=question, trials=_evidence(wav, case["trials"], question_id, folder, domains))
    if domains:
        result["scope_refusal"] = scope_refusal(wav, question_id, domains, folder)
    if "trigger_question" in case:
        path, track = folder / "trigger.json", folder / "trigger.wav"
        save(path, {"act": "ask", "ask": heard["when"]})
        result["trigger_question"] = encode(path, track, ident + 2, None)
        result["trigger_trials"] = _evidence(track, case["trigger_trials"], ident + 2, folder, {})
    return result


def main() -> None:
    audit = audit_current()
    cases = [case for case in audit["requalified"] if case["id"] in IDS]
    if {case["id"] for case in cases} != IDS:
        raise ValueError("missing polarity or temporal cases")
    WORK.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (WORK / case["id"]).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(exchange, enumerate(cases)))
    save(ROOT / "experiments/results/polarity-order-exchanges-dev96.json", {
        "version": __version__, "date": date.today().isoformat(), "seed": None,
        "model": "independent local AWLP reference receivers", "model_tokens": None,
        "command": ["python", "examples/language/polarity_order_demo.py"],
        "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": rows,
    })
    print(f"Decoded {len(rows)} frozen readings and {sum(len(row['trials']) for row in rows)} evidence replies.")


if __name__ == "__main__":
    main()
