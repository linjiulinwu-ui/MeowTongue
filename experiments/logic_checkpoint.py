"""Verify the second frozen-logic checkpoint against the reviewed meanings and WAV exchanges."""

from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-20-review.txt"
MEDIA = ROOT / "experiments/results/facility-exchange-dev78.json"
OUTPUT = ROOT / "experiments/results/logic-checkpoint-dev78.json"


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _formula(value: object, scope: dict) -> object:
    if isinstance(value, str):
        return scope.get(value, value)
    if not isinstance(value, list):
        return value
    op, *parts = value
    if op == "exists.open":
        binder, *body = parts
        name = f"?{len(scope)}"
        return [op, name, *(_formula(child, scope | {binder: name}) for child in body)]
    if op in {"exists", "forall"}:
        binders, body = parts
        new_names = {variable: f"?{len(scope) + n}" for n, variable in enumerate(sorted(binders))}
        return [op, {new_names[k]: v for k, v in binders.items()}, _formula(body, scope | new_names)]
    children = [_formula(part, scope) for part in parts]
    if op in {"and", "or"}:
        children = [term for child in children for term in
                    (child[1:] if isinstance(child, list) and child[0] == op else [child])]
        if len({_canonical(child) for child in children}) != len(children):
            raise ValueError(f"redundant {op} branch in a counted expression")
        children.sort(key=_canonical)
    return [op, *children]


def _boundary_checks(expected: dict, recorded: dict) -> int:
    if (recorded["text"] != expected["text"] or recorded["agreement"] != expected["agreement"]
            or recorded["primary"]["decoded"]["fields"]["value"] != expected["statement"]
            or recorded["assertion_receipt"]["decoded"]["fields"]["value"] != {"act": "assert"}
            or recorded["question"]["decoded"]["fields"]["value"] != expected["question"]
            or set(recorded["trials"]) != set(expected["trials"])):
        raise ValueError("facility recording does not verify the checkpoint expression")
    question_id = recorded["question"]["decoded"]["id"]
    for key, fixture in expected["trials"].items():
        replay = recorded["trials"][key]
        fields = replay["reply"]["decoded"]["fields"]
        if (replay["receiver_facts"] != fixture["facts"] or replay["decision"] != fixture["expected"]
                or fields["context"] != question_id or fields["state"] != fixture["expected"]
                or fields["value"] != fixture["received"]["value"]):
            raise ValueError(f"facility recording lost evidence in {expected['id']} {key}")
    return len(expected["trials"])


def second_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    """Recheck the 48 selected examples using their active, repaired representations."""
    raw = review.read_bytes()
    marks = {}
    for line in raw.decode("utf-8-sig").splitlines():
        ident, decision, note = line.split("|", 2)
        if ident in marks or not note.strip():
            raise ValueError("invalid edited reading notes for the 20% logic checkpoint")
        marks[ident] = (decision, note)
    retired = {case["id"] for case in audit["removed_from_accuracy_count"]}
    active = {case["id"]: case for case in audit["examined"] if case["id"] not in retired}
    active.update({case["id"]: case for case in audit["baseline_replacements"]})
    active.update({case["id"]: case for case in audit["requalified"]})
    if len(marks) != 48 or len(active) != audit["counted"] or not marks.keys() <= active.keys():
        raise ValueError("the 20% logic checkpoint does not cover 48 unique frozen cases")
    rows = []
    proof_trials = 0
    signatures = set()
    statements = set()
    for ident, (decision, note) in marks.items():
        case = active[ident]
        body = case.get("statement") or case.get("request") or case.get("utterance")
        if body is None:
            body = {"act": "assert", "claim": case["claim"]["claim"]}
        domains = case.get("domains", case.get("known_nonexhaustive_domain", {}))
        signature = _canonical({"body": {key: _formula(value, {}) for key, value in body.items()}, "domains": domains})
        normalized_text = unicodedata.normalize("NFC", case["text"]).rstrip("。？！.!?").strip()
        if signature in signatures or normalized_text in statements:
            raise ValueError(f"duplicate active expression at the 20% logic checkpoint: {ident}")
        signatures.add(signature)
        statements.add(normalized_text)
        proof_trials += len(case["trials"])
        rows.append({"id": ident, "text": case["text"], "decision": decision, "review": note,
                     "utterance": body, "fixture_count": len(case["trials"])})
    new = {row["id"] for row in rows if row["decision"] == "facility"}
    sound = media.read_bytes()
    exchanges = json.loads(sound)["exchanges"]
    if new != {"03-17", "10-17"} or len(exchanges) != len(new) or {row["id"] for row in exchanges} != new:
        raise ValueError("the second checkpoint is missing recordings of its two new expressions")
    sound_trials = sum(_boundary_checks(active[case["id"]], case) for case in exchanges)
    return {"audited_gate": 20, "examined_count": len(rows), "evidence_trials": proof_trials,
            "audio_evidence_trials": sound_trials, "duplicate_expressions": 0,
            "duplicate_statements": 0, "review_counts": dict(Counter(row["decision"] for row in rows)),
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"],
            "review_sha256": sha256(raw).hexdigest(), "audio_report_sha256": sha256(sound).hexdigest(),
            "examined": rows}


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from awlp import __version__
    from experiments.language_progress import audit_current

    result = second_checkpoint(audit_current())
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "model_tokens": None,
              "command": ["python", "experiments/logic_checkpoint.py"], **result}
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Checked {result['examined_count']} frozen expressions and {result['audio_evidence_trials']} actual WAV replies.")


if __name__ == "__main__":
    main()
