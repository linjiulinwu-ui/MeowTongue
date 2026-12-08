"""Audit the 50 percent frozen cohort and its decoded procedure and promise evidence."""

from hashlib import sha256
import json
from pathlib import Path
import unicodedata
from collections.abc import Collection

from awlp import codec, commitment, open_language, procedure_question
from experiments.commitment_cases import CASES
from experiments.logic_checkpoint import _canonical
from experiments.procedure_cases import CASES as PROCEDURES
from experiments.question_checkpoint import _audio_cases, active_cases
from experiments.reason_checkpoint import scoped_signature

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-50.ids"
PROMISE_MEDIA = ROOT / "experiments/results/commitment-exchanges-dev94.json"
METHOD_MEDIA = ROOT / "experiments/results/procedure-exchanges-dev93.json"


def normalized_expression(case: dict) -> str:
    """Unquote commitment contents before comparing logical structure."""
    statement = case.get("statement", {})
    formula = statement.get("claim", [])
    if (len(formula) != 4 or formula[0] != "promises" or not isinstance(formula[-1], str)
            or not formula[-1].startswith("awlp-commitment/1:")):
        return scoped_signature(case)
    parts = commitment.read_assertion(statement)
    for key in ("goal", "when"):
        if key in parts:
            parts[key] = json.loads(scoped_signature({"question": {"act": "ask", "ask": parts[key]}}))["ask"]
    return _canonical(parts)


def _methods(active: dict, recordings: list[dict]) -> tuple[int, int]:
    primary = _audio_cases(active, recordings, identifiers=PROCEDURES.keys())
    steps = 0
    for row in recordings:
        source = active[row["id"]]
        contexts = {}
        for name, reply in row["trials"].items():
            chosen = procedure_question.supported_plan(reply["decoded"], row["question"]["decoded"]["id"])
            if chosen is not None:
                contexts[name] = chosen
        if set(contexts) != {"first-has-evidence", "alternative-has-evidence"} or set(contexts) != row["followups"].keys():
            raise ValueError("step follow-up does not match the heard plan")
        for name, trace in row["followups"].items():
            chosen = contexts[name]
            plan = source["step_followups"][chosen]
            request = trace["question"]["decoded"]
            if trace["plan"] != chosen or request != open_language.packet(plan["question"], request["id"], domains=plan["domains"]):
                raise ValueError("step question does not refer to the heard plan")
            expected = {"ordered"}
            if row["id"] == "05-14" and name == "first-has-evidence":
                expected |= {"changed-order", "missing-position", "another-plan-ordinal", "conflicted-order"}
            if set(trace["trials"]) != expected:
                raise ValueError("step recording has missing evidence trials")
            for key, heard in trace["trials"].items():
                reply = heard["reply"]["decoded"]
                accepted = procedure_question.confirmed_order(reply, request["id"], plan["domains"]["positions"])
                if (reply["fields"] != {**plan["trials"][key]["reply"], "context": request["id"]}
                        or (list(accepted) if accepted else None) != plan["trials"][key]["expected"]):
                    raise ValueError("recorded step reply changed the evidence")
                steps += 1
    return primary, steps


def _promises(active: dict, recordings: list[dict]) -> int:
    replies = _audio_cases(active, recordings, identifiers=CASES.keys())
    for row in recordings:
        source = active[row["id"]]
        packet = row["statement"]["decoded"]
        formula = packet["fields"]["value"]
        if (packet != open_language.packet(source["statement"], packet["id"])
                or commitment.assessment(formula) != (source["question"], source["domains"])):
            raise ValueError("heard commitment changed the independent assessment")
        receipt = row["statement_receipt"]["decoded"]
        if receipt["kind"] != "ack" or receipt["fields"] != {"context": packet["id"], "state": "received", "value": {"act": "assert"}}:
            raise ValueError("heard acknowledgement does not identify the commitment")
        for trace in (row["statement"], row["statement_receipt"], row["question"], row["mismatched_scope"], *row["trials"].values()):
            if trace["original_speed_seconds"] <= 0 or trace["canonical_packet_bytes"] != len(codec.encode(trace["decoded"])):
                raise ValueError("commitment recording has an inconsistent size or duration")
    return replies


def review_cohort(audit: dict, manifest: bytes, count: int, required: Collection[str], checkpoint: str) -> tuple[dict, list[dict]]:
    identifiers = manifest.decode("utf-8").splitlines()
    active = active_cases(audit)
    if (len(identifiers) != count or len(set(identifiers)) != count or len(active) != audit["counted"]
            or not set(required) <= set(identifiers) <= active.keys()):
        raise ValueError(f"invalid frozen cohort at the {checkpoint} checkpoint")
    forms, texts, inspected = set(), set(), []
    for ident in identifiers:
        case = active[ident]
        text = unicodedata.normalize("NFKC", case["text"]).rstrip("。？！.!?").strip()
        form = normalized_expression(case)
        if text in texts or form in forms:
            raise ValueError(f"duplicate expression or text at the {checkpoint} checkpoint: {ident}")
        if not case["trials"]:
            raise ValueError(f"the {checkpoint} checkpoint lacks evidence trials for {ident}")
        texts.add(text)
        forms.add(form)
        inspected.append({"id": ident, "text": case["text"], "trials": len(case["trials"]),
                          "signature_sha256": sha256(form.encode()).hexdigest()})
    return active, inspected


def fifth_checkpoint(audit: dict, *, review: Path = REVIEW, promises: Path = PROMISE_MEDIA,
                     methods: Path = METHOD_MEDIA) -> dict:
    manifest = review.read_bytes()
    active, inspected = review_cohort(audit, manifest, 120, CASES.keys() | PROCEDURES.keys(), "fifth")
    promise_raw, method_raw = promises.read_bytes(), methods.read_bytes()
    promise_report, method_report = json.loads(promise_raw), json.loads(method_raw)
    if any(report["corpus_sha256"] != audit["frozen_corpus_sha256"] for report in (promise_report, method_report)):
        raise ValueError("fifth checkpoint media used a different frozen corpus")
    method_replies, step_replies = _methods(active, method_report["exchanges"])
    promise_replies = _promises(active, promise_report["exchanges"])
    return {"audited_gate": 50, "examined_count": len(inspected), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(row["trials"] for row in inspected), "method_replies": method_replies,
            "procedure_step_replies": step_replies, "commitment_replies": promise_replies, "commitment_receipts": len(CASES),
            "scope_refusals": len(CASES) + len(PROCEDURES), "frozen_corpus_sha256": audit["frozen_corpus_sha256"],
            "review_sha256": sha256(manifest).hexdigest(), "commitment_media_sha256": sha256(promise_raw).hexdigest(),
            "method_media_sha256": sha256(method_raw).hexdigest(), "examined": inspected}
