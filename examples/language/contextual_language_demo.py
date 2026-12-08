"""Send contextual questions, stances and reports through real cat-call WAV."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, policy
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.polarity_order_demo import scope_refusal
from examples.language.qualified_exchange_demo import receive
from experiments.contextual_checkpoint import IDS, MEDIA, WORK
from experiments.language_progress import audit_current


def record(item: tuple[int, dict], *, work: Path = WORK, first_id: int = 10400, stride: int = 3) -> dict:
    index, case = item
    domain = case["domains"]
    ident = first_id + stride * index
    folder = work / case["id"]
    folder.mkdir(parents=True, exist_ok=True)
    scope = folder / "scope.json" if domain else None
    if scope:
        save(scope, domain)

    def send(name: str, message: dict, frame_id: int, agreed: Path | None) -> tuple[Path, dict]:
        path, wav = folder / f"{name}.json", folder / f"{name}.wav"
        save(path, message)
        return wav, encode(path, wav, frame_id, agreed)

    statement = case.get("statement", case["question"])
    track, heard = send("primary", statement, ident, scope)
    row = {"id": case["id"], "text": case["text"], "primary": heard}
    question_id = ident
    if statement["act"] == "ask":
        row["question"] = heard
    else:
        row["receipt"] = receive(track, "primary", [], "received", work=folder, domains=domain)
        question_id += 1
        track, row["question"] = send("question", case["question"], question_id, scope)
    row["trials"] = {}
    for key, fixture in case["trials"].items():
        expected = fixture["reply"]
        reply = receive(track, key, fixture["facts"], expected["state"], work=folder, domains=domain)
        if reply["decoded"]["fields"] != {**expected, "context": question_id}:
            raise ValueError(f"receiver changed evidence at {case['id']}/{key}")
        row["trials"][key] = reply
    if domain:
        row["scope_refusal"] = scope_refusal(track, question_id, domain, folder)
    if "quoted_question" in case:
        track, row["quoted_question"] = send("quote", case["quoted_question"], ident + 2, None)
        fixture = case["quote_trial"]
        row["quote_reply"] = receive(track, "quote", fixture["facts"], fixture["expected"], work=folder)
    if "checks" in case:
        declaration = policy.read(heard["decoded"]["fields"]["value"])
        checks = {"applicability": declaration.applicability(),
                  "consequence": {"act": "ask", "ask": declaration.consequence}}
        row["checks"] = {}
        for offset, (key, body) in enumerate(checks.items(), 2):
            fixture = case["checks"][key]
            if body != fixture["question"]:
                raise ValueError(f"decoded declaration changed its {key}")
            track, asked = send(key, body, ident + offset, None)
            replies = {name: receive(track, f"{key}-{name}", trial["facts"], trial["expected"], work=folder)
                       for name, trial in fixture["trials"].items()}
            row["checks"][key] = {"question": asked, "trials": replies}
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=sorted(IDS), help="replace named recordings in an existing full run")
    options = parser.parse_args()
    audit = audit_current()
    corpus = audit["frozen_corpus_sha256"]
    cases = [row for row in audit["requalified"] if row["id"] in IDS]
    if {row["id"] for row in cases} != IDS:
        raise ValueError("contextual cohort missing from the frozen audit")
    items = list(enumerate(cases))
    old, source = {}, None
    if options.case:
        source = MEDIA.read_bytes()
        prior = json.loads(source)
        old = {row["id"]: row for row in prior["exchanges"]}
        if old.keys() != IDS or len(prior["exchanges"]) != len(IDS) or prior["corpus_sha256"] != corpus:
            raise ValueError("selective recording needs a full run of the same frozen cohort")
        items = [(index, row) for index, row in items if row["id"] in options.case]
    with ThreadPoolExecutor(max_workers=4) as pool:
        replacement = {row["id"]: row for row in pool.map(record, items)}
    saved = {**old, **replacement}
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference sender and independent receiver", "model_tokens": None,
              "command": ["python", "examples/language/contextual_language_demo.py"],
              "corpus_sha256": corpus, "exchanges": [saved[row["id"]] for row in cases]}
    if source is not None:
        report["replacement"] = {"prior_report_sha256": sha256(source).hexdigest(),
                                 "command": [*report["command"], *sys.argv[1:]], "cases": list(replacement)}
    save(MEDIA, report)
    print(f"Recovered {len(replacement)} contextual readings and {sum(len(row['trials']) for row in replacement.values())} replies.")


if __name__ == "__main__":
    main()
