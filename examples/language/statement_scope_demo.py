"""Ask for an exact refund count and follow up from the decoded reply."""

from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, cat_voice, logic, open_language
from examples.language.open_witness_demo import recorded, save
from experiments.language_progress import _received, audit_current
from experiments.statement_inventory import DOMAIN, assess, extra_facts, extra_question, question

WORK = ROOT / "runs/language-dev83/statement-exchange"
RESULT = ROOT / "experiments/results/statement-exchange-dev83.json"


def receive(input_path: Path, output_path: Path, local_path: Path) -> None:
    private = json.loads(local_path.read_bytes())
    state_file = local_path.with_name("state.json")
    state = json.loads(state_file.read_bytes())
    frame = cat_voice.read(input_path)
    version, threshold, members = private["version"], private["threshold"], private["shared_members"]
    domains = {DOMAIN: members}
    formula = question(version, threshold)
    facts = []
    error = None
    match state.get("step"):
        case None:
            expected = {"act": "assert", "claim": formula}
            next_step = "exact"
        case "exact":
            expected = {"act": "ask", "ask": formula}
            result = assess(version, threshold, members, private["statement"].encode("utf-8"),
                            private["statement_pins"], _received)
            if result["reason"] == "issued-statement":
                facts = result["facts"]
            else:
                error = result["reason"]
            next_step = "extra" if error == "scope-membership-mismatch" else "done"
        case "extra":
            if len(members) != threshold:
                raise ValueError("the follow-up needs precisely the five previously referenced witnesses")
            expected = {"act": "ask", "ask": extra_question(version, members)}
            domains = {}
            facts = extra_facts(version, members, private["receipts"].encode("utf-8"), private["receipt_pins"])
            next_step = "done"
        case _:
            raise ValueError("the local count conversation is already closed")
    packet = open_language.packet(expected, frame["id"], domains=domains, context=state.get("previous_reply"))
    if frame != packet:
        raise ValueError("decoded turn does not match the local scope, speech act or previous reply")
    if error is None:
        knowledge = logic.Language({"facts": facts, "domains": domains}, lexicon=open_language.lexicon())
        reply = open_language.answer(frame, knowledge)
        if reply["kind"] != "ack":
            raise ValueError("the reference receiver rejected the open-language turn")
    else:
        reply = {"version": 1, "id": (frame["id"] + 1000) % 2**32, "kind": "error",
                 "fields": {"context": frame["id"], "detail": error}}
    cat_voice.compile_score(reply).write(output_path)
    save(state_file, {"step": next_step, "previous_reply": reply["id"]})


def turn(folder: Path, local: Path, name: str, body: dict, ident: int, *,
         domains: dict | None = None, context: int | None = None) -> dict:
    message = open_language.packet(body, ident, domains=domains, context=context)
    question_path, answer_path = folder / f"{name}.wav", folder / f"{name}-reply.wav"
    glyphs = cat_script.encode(message)
    (folder / f"{name}.meow").write_text(glyphs, encoding="utf-8")
    cat_voice.compile_score(cat_script.decode(glyphs)).write(question_path)
    question_wav = recorded(question_path)
    if question_wav["decoded"] != message:
        raise ValueError("the canonical count wording changed in writing or sound")
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--receive",
                    str(question_path), str(answer_path), str(local)], check=True, timeout=90)
    voice = recorded(answer_path)
    if voice["decoded"]["fields"]["context"] != ident:
        raise ValueError("the WAV reply does not refer to the current question")
    return {"question": question_wav, "reply": voice}


def main() -> None:
    audit = audit_current()
    case = next(row for row in audit["requalified"] if row["id"] == "04-03")
    version, threshold = case["issued_version"], case["threshold"]
    scenarios = {
        "complete-five": ("five-formal-refunds-with-same-original-transaction", None, None),
        "complete-six": ("six-formal-refunds", None, None),
        "complete-four": ("four-formal-refunds", None, None),
        "unclear-line": ("one-additional-line-has-no-classification", None, None),
        "missing-page": ("issued-pdf-missing-page-two", None, None),
        "follow-up-confirms-extra": ("joint-shortlist-of-five-omits-sixth-refund",
                                     "six-distinct-refute-exactly-five", "true"),
        "follow-up-cannot-confirm-extra": ("joint-shortlist-of-five-omits-sixth-refund",
                                           "conflicting-classifications-withhold-sixth-refund", "unknown"),
    }
    exchanges = {}
    for num, (name, (world, bound, extra_state)) in enumerate(scenarios.items(), 831):
        fixture = case["trials"][world]
        members = fixture["members"]
        evidence = {} if bound is None else case["lower_bounds"][bound]
        folder = WORK / name
        receiver = folder / "receiver"
        receiver.mkdir(parents=True, exist_ok=True)
        local = receiver / "local.json"
        save(local, {"version": version, "threshold": threshold, "shared_members": members,
                     "statement": fixture["candidate"], "statement_pins": fixture["local_pins"],
                     "receipts": evidence.get("candidate", ""), "receipt_pins": evidence.get("local_pins", {})})
        save(receiver / "state.json", {})
        domains = {DOMAIN: members}
        claim = turn(folder, local, "assertion", case["statement"], num * 10, domains=domains)
        acknowledged = claim["reply"]["decoded"]
        if acknowledged["fields"].get("value") != {"act": "assert"}:
            raise ValueError("an assertion was not acknowledged as received")
        exact = turn(folder, local, "exact", {"act": "ask", "ask": question(version, threshold)}, num * 10 + 1,
                     domains=domains, context=acknowledged["id"])
        heard = exact["reply"]["decoded"]
        wanted = fixture["result"]
        fields = heard["fields"]
        if wanted["reason"] == "issued-statement":
            if heard["kind"] != "ack" or fields["value"] != wanted["reply"]["value"]:
                raise ValueError("the exact statement result changed over the acoustic channel")
        elif heard["kind"] != "error" or fields["detail"] != wanted["reason"]:
            raise ValueError("the receiver did not withhold exact counting for the disputed scope")
        record = {"local_evidence_sha256": sha256(local.read_bytes()).hexdigest(),
                  "assertion": claim, "exact_question": exact, "known_members": members}
        if fields.get("detail") == "scope-membership-mismatch" and len(members) == threshold:
            followup = turn(folder, local, "extra",
                            {"act": "ask", "ask": extra_question(version, members)}, num * 10 + 2,
                            context=heard["id"])
            answer = followup["reply"]["decoded"]
            if answer["kind"] != "ack" or answer["fields"]["state"] != extra_state:
                raise ValueError("the decoded open response did not preserve the valid lower-bound evidence")
            record["open_followup"] = followup
        elif extra_state is not None:
            raise ValueError("the decoded scope error did not cause a follow-up")
        exchanges[name] = record
    save(RESULT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference processes", "model_tokens": None,
                  "command": ["python", "examples/language/statement_scope_demo.py"],
                  "frozen_corpus_sha256": audit["frozen_corpus_sha256"],
                  "id": case["id"], "text": case["text"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} statement conversations, including two follow-ups triggered by decoded scope errors.")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--receive":
        receive(*map(Path, sys.argv[2:]))
    else:
        main()
