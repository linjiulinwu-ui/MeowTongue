"""Verify the frozen 90 percent cohort and its decoded contextual exchanges."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import open_language
from experiments.commitment_checkpoint import review_cohort
from experiments.contextual_cases import IDS
from experiments.polarity_checkpoint import _answers, _frame

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "runs/language-dev104/contexts"
PREVIOUS = ROOT / "data/coverage/checkpoint-80.ids"
REVIEW = ROOT / "data/coverage/checkpoint-90.ids"
MEDIA = ROOT / "experiments/results/contextual-exchanges-dev104.json"


def ninth_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    manifest = review.read_bytes()
    previous = set(PREVIOUS.read_text(encoding="utf-8").splitlines())
    if previous.intersection(IDS) or set(manifest.decode().splitlines()) != previous | IDS:
        raise ValueError("the ninth checkpoint must retain the eighth cohort and add the reviewed contextual readings")
    active, inspected = review_cohort(audit, manifest, 216, IDS, "ninth")
    raw = media.read_bytes()
    report = json.loads(raw)
    exchanges = report["exchanges"]
    if (report["corpus_sha256"] != audit["frozen_corpus_sha256"]
            or len(exchanges) != len(IDS) or {row["id"] for row in exchanges} != IDS):
        raise ValueError("contextual recordings do not match the frozen cohort")

    replies = receipts = scoped = quoted = 0
    for row in exchanges:
        case = active[row["id"]]
        domains = case["domains"]
        statement = case.get("statement", case["question"])
        primary, question = (_frame(row[key]) for key in ("primary", "question"))
        if (row["text"] != case["text"] or primary != open_language.packet(statement, primary["id"], domains=domains)
                or question != open_language.packet(case["question"], question["id"], domains=domains)):
            raise ValueError(f"contextual recording changed the reviewed formula: {row['id']}")
        act = statement["act"]
        if act == "ask":
            if primary != question or "receipt" in row:
                raise ValueError("a contextual question changed speech act")
        else:
            receipt = _frame(row["receipt"])
            if receipt["kind"] != "ack" or receipt["fields"] != {"context": primary["id"], "state": "received",
                                                                    "value": {"act": act}}:
                raise ValueError("contextual receipt changed the original speech act")
            receipts += 1
        replies += _answers(question, row["trials"], case["trials"])
        if domains:
            refusal = _frame(row["scope_refusal"])
            if refusal["kind"] != "error" or refusal["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
                raise ValueError("contextual receiver used a different domain")
            scoped += 1
        if "quoted_question" in case:
            heard = _frame(row["quoted_question"])
            if heard != open_language.packet(case["quoted_question"], heard["id"]):
                raise ValueError("recording changed quoted content")
            quoted += _answers(heard, {"quote": row["quote_reply"]}, {"quote": case["quote_trial"]})
    return {"audited_gate": 90, "examined_count": len(inspected), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(case["trials"] for case in inspected), "new_acoustic_replies": replies,
            "speech_act_receipts": receipts, "scope_refusals": scoped, "quoted_content_checks": quoted,
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"], "review_sha256": sha256(manifest).hexdigest(),
            "recording_report_sha256": sha256(raw).hexdigest(), "examined": inspected}
