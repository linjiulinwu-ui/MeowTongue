"""Audit the frozen cohort at 40 percent, with scoped signatures and decoded evidence."""

from hashlib import sha256
import json
from pathlib import Path
import unicodedata

from awlp import codec, logic
from experiments.logic_checkpoint import _canonical
from experiments.question_checkpoint import _audio_cases, _signature, active_cases
from experiments.reason_cases import CASES

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-40.ids"
MEDIA = ROOT / "experiments/results/reason-exchanges-dev91.json"


def scoped_signature(case: dict) -> str:
    """Normalize the names of finite domains by their sorted member sets."""
    signature = json.loads(_signature(case))
    scope = signature["domains"]
    inferred: set[str] = set()

    def members(domain: str) -> dict:
        if domain in scope:
            return {"members": scope[domain]}
        inferred.add(domain)
        # Earlier inventory checks derive a single roster from each trial's issued record.
        trials = case["trials"]
        evidence = trials.values() if isinstance(trials, dict) else trials
        staged_scopes = sorted({_canonical(sorted(trial["members"], key=_canonical)) for trial in evidence
                                if isinstance(trial, dict) and isinstance(trial.get("members"), list)})
        if len(inferred) != 1 or not staged_scopes:
            raise ValueError(f"missing scope evidence for {case['id']}: {domain}")
        return {"member_sets": [json.loads(value) for value in staged_scopes]}

    def bindings(items: dict) -> dict:
        return {name: members(domain) for name, domain in items.items()}

    def formula(node: object) -> object:
        if not isinstance(node, list) or not node:
            return node
        if not isinstance(node[0], str):
            return [formula(item) for item in node]
        operator, *parts = node
        if operator in logic.QUANTIFIERS:
            *prefix, bound, body = parts
            return [operator, *prefix, bindings(bound), formula(body)]
        children = [formula(item) for item in parts]
        if operator in {"and", "or"}:
            identities = {_canonical(item) for item in children}
            if len(identities) != len(children):
                raise ValueError("redundant formula branches after domain normalization")
            children.sort(key=_canonical)
        return [operator, *children]

    shape = {}
    for name, value in signature["shape"].items():
        if name == "bind":
            shape[name] = bindings(value)
        elif name == "define":
            shape[name] = [{**entry, "body": formula(entry["body"])} for entry in value]
        else:
            shape[name] = formula(value)
    return _canonical(shape)


def fourth_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    manifest = review.read_bytes()
    ids = manifest.decode("utf-8").splitlines()
    active = active_cases(audit)
    if len(ids) != 96 or len(set(ids)) != 96 or len(active) != audit["counted"] or not set(ids) <= active.keys():
        raise ValueError("invalid frozen cohort at the fourth checkpoint")
    if not CASES.keys() <= set(ids):
        raise ValueError("the fourth checkpoint lacks reviewed reason questions")
    forms, texts, inspected = set(), set(), []
    for ident in ids:
        case = active[ident]
        text = unicodedata.normalize("NFKC", case["text"]).rstrip("。？！.!?").strip()
        structure = scoped_signature(case)
        if text in texts or structure in forms:
            raise ValueError(f"duplicate expression or text at the fourth checkpoint: {ident}")
        if not case["trials"]:
            raise ValueError(f"the fourth checkpoint lacks evidence trials for {ident}")
        forms.add(structure)
        texts.add(text)
        inspected.append({"id": ident, "text": case["text"], "scope": case.get("agreement"),
                          "signature_sha256": sha256(structure.encode()).hexdigest(), "trials": len(case["trials"])})

    raw = media.read_bytes()
    sounds = json.loads(raw)
    if sounds["corpus_sha256"] != audit["frozen_corpus_sha256"]:
        raise ValueError("reason exchange used a different frozen corpus")
    decoded = _audio_cases(active, sounds["exchanges"], identifiers=CASES.keys())
    for recording in sounds["exchanges"]:
        for frame in (recording["question"], *recording["trials"].values(), recording["mismatched_scope"]):
            if frame["original_speed_seconds"] <= 0 or frame["canonical_packet_bytes"] != len(codec.encode(frame["decoded"])):
                raise ValueError("reason exchange has inconsistent acoustic or packet costs")
    return {"audited_gate": 40, "examined_count": len(inspected), "duplicate_expressions": 0,
            "duplicate_texts": 0, "evidence_trials": sum(case["trials"] for case in inspected),
            "reason_questions": len(CASES), "audio_evidence_trials": decoded, "audio_scope_refusals": len(CASES),
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"], "review_sha256": sha256(manifest).hexdigest(),
            "audio_report_sha256": sha256(raw).hexdigest(), "examined": inspected}
