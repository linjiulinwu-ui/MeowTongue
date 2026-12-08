"""Audit the frozen cohort at the 30 percent logical coverage checkpoint."""

from collections.abc import Collection
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

from awlp import open_language
from awlp.logic import OPEN_EXISTS, QUANTIFIERS
from experiments.logic_checkpoint import _canonical
from experiments.question_cases import IDS

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-30.ids"
MEDIA = ROOT / "experiments/results/question-exchanges-dev86.json"


def _formula(value: object, variables: dict[str, str]) -> object:
    if isinstance(value, str):
        return variables.get(value, value)
    if not isinstance(value, list):
        return value
    operator, *parts = value
    if operator == OPEN_EXISTS:
        binder, *nested = parts
        name = f"?{len(variables)}"
        local = variables | {binder: name}
        return [operator, name, *(_formula(child, local) for child in nested)]
    if operator in QUANTIFIERS:
        *prefix, binders, body = parts
        names = {key: f"?{len(variables) + index}" for index, key in enumerate(sorted(binders))}
        return [operator, *prefix, {names[key]: domain for key, domain in binders.items()},
                _formula(body, variables | names)]
    children = [_formula(part, variables) for part in parts]
    if operator in {"and", "or"}:
        children = [term for child in children
                    for term in (child[1:] if isinstance(child, list) and child[0] == operator else [child])]
        if len({_canonical(child) for child in children}) != len(children):
            raise ValueError(f"redundant {operator} branch at the third checkpoint")
        children.sort(key=_canonical)
    return [operator, *children]


def _signature(case: dict) -> str:
    body = next(case[key] for key in ("statement", "request", "utterance", "claim", "question") if key in case)
    binding = body.get("bind", {})
    names = {key: f"?{index}" for index, key in enumerate(sorted(binding))}
    shape = {key: _formula(value, names) for key, value in body.items() if key not in {"bind", "define", "gloss"}}
    if binding:
        shape["bind"] = {names[key]: domain for key, domain in binding.items()}
    if "define" in body:
        shape["define"] = []
        for definition in body["define"]:
            params = {name: f"?{index}" for index, name in enumerate(definition["params"])}
            shape["define"].append({"name": definition["name"], "arity": len(params),
                                    "body": _formula(definition["body"], params)})
    domains = case.get("domains", case.get("known_nonexhaustive_domain", {}))
    return _canonical({"shape": shape, "domains": {name: sorted(values, key=_canonical) for name, values in domains.items()}})


def active_cases(audit: dict) -> dict:
    retired = {case["id"] for case in audit["removed_from_accuracy_count"]}
    active = {case["id"]: case for case in audit["examined"] if case["id"] not in retired}
    active.update({case["id"]: case for case in audit["baseline_replacements"]})
    active.update({case["id"]: case for case in audit["requalified"]})
    return active


def _audio_cases(active: dict, exchanges: list[dict], *, identifiers: Collection[str] = IDS) -> int:
    if len(exchanges) != len(identifiers) or {row["id"] for row in exchanges} != set(identifiers):
        raise ValueError("checkpoint lacks recordings of its binding questions")
    replies = 0
    for row in exchanges:
        source = active[row["id"]]
        request = row["question"]["decoded"]
        expected = open_language.packet(source["question"], request["id"], domains=source["domains"])
        if row["text"] != source["text"] or request != expected:
            raise ValueError("binding question changed between source and recording")
        if set(row["trials"]) != set(source["trials"]):
            raise ValueError("binding question has missing audio trials")
        for name, result in row["trials"].items():
            response = result["decoded"]
            if (response["kind"] != "ack" or response["fields"] != {
                    **source["trials"][name]["reply"], "context": request["id"]}
                    or result["original_speed_seconds"] <= 0):
                raise ValueError("binding reply changed between source and recording")
            replies += 1
        mismatch = row["mismatched_scope"]["decoded"]
        if mismatch["kind"] != "error" or mismatch["fields"] != {
                "context": request["id"], "detail": "domain-mismatch"}:
            raise ValueError("binding scope mismatch was not rejected")
    return replies


def third_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    selected = review.read_bytes()
    identifiers = selected.decode("utf-8").splitlines()
    active = active_cases(audit)
    if (len(identifiers) != 72 or len(set(identifiers)) != 72 or not set(identifiers) <= active.keys()
            or len(active) != audit["counted"] or not set(IDS) <= set(identifiers)):
        raise ValueError("invalid frozen cohort at the third checkpoint")
    shapes, texts, rows = set(), set(), []
    for ident in identifiers:
        case = active[ident]
        signature = _signature(case)
        text = unicodedata.normalize("NFC", case["text"]).rstrip("。？！.!?").strip()
        if signature in shapes or text in texts:
            raise ValueError(f"duplicate expression or text at the third checkpoint: {ident}")
        if not case["trials"]:
            raise ValueError(f"no executable evidence at the third checkpoint: {ident}")
        shapes.add(signature)
        texts.add(text)
        rows.append({"id": ident, "text": case["text"], "shape_sha256": sha256(signature.encode()).hexdigest(),
                     "evidence_trials": len(case["trials"])})
    recorded = media.read_bytes()
    frames = json.loads(recorded)
    if frames["corpus_sha256"] != audit["frozen_corpus_sha256"]:
        raise ValueError("binding audio uses a different frozen corpus")
    replies = _audio_cases(active, frames["exchanges"])
    return {"audited_gate": 30, "examined_count": len(rows), "evidence_trials": sum(row["evidence_trials"] for row in rows),
            "audio_evidence_trials": replies, "audio_scope_refusals": len(IDS),
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"], "review_sha256": sha256(selected).hexdigest(),
            "audio_report_sha256": sha256(recorded).hexdigest(), "examined": rows}
