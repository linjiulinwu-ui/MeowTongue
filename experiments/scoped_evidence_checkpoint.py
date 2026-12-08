"""Audit the 70 percent cohort and evidence from actual audio round trips."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import open_language
from experiments.anchored_cause_cases import CAUSES
from experiments.commitment_checkpoint import review_cohort
from experiments.measured_readings import COMPARISONS, COUNTS
from experiments.polarity_checkpoint import _answers, _frame

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-70.ids"
MEDIA = ROOT / "experiments/results/scoped-evidence-exchanges-dev98.json"
WORK = ROOT / "runs/language-dev98/scoped-evidence"
IDS = COUNTS.keys() | COMPARISONS.keys() | CAUSES.keys()


def seventh_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    manifest = review.read_bytes()
    active, inspected = review_cohort(audit, manifest, 168, IDS, "seventh")
    source = media.read_bytes()
    report = json.loads(source)
    rows = report["exchanges"]
    if (report["corpus_sha256"] != audit["frozen_corpus_sha256"]
            or len(rows) != len(IDS) or {row["id"] for row in rows} != IDS):
        raise ValueError("recorded scoped evidence cohort differs from the frozen corpus")
    replies = refusals = 0
    for row in rows:
        case = active[row["id"]]
        statement = _frame(row["primary"])
        question = _frame(row["question"])
        domains = case["domains"]
        if (row["text"] != case["text"] or statement != open_language.packet(case["statement"], statement["id"], domains=domains)
                or question != open_language.packet(case["question"], question["id"], domains=domains)):
            raise ValueError(f"scoped recording changed the reviewed formula or scope: {row['id']}")
        receipt = _frame(row["receipt"])
        if receipt["kind"] != "ack" or receipt["fields"] != {"context": statement["id"], "state": "received",
                                                             "value": {"act": "assert"}}:
            raise ValueError(f"scoped recording changed the assertion receipt: {row['id']}")
        replies += _answers(question, row["trials"], case["trials"])
        if domains:
            refusal = _frame(row["scope_refusal"])
            if refusal["kind"] != "error" or refusal["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
                raise ValueError(f"receiver accepted a modified scope: {row['id']}")
            refusals += 1
    return {"audited_gate": 70, "examined_count": len(inspected), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(case["trials"] for case in inspected), "new_acoustic_replies": replies,
            "speech_act_receipts": len(rows), "scope_refusals": refusals, "frozen_corpus_sha256": audit["frozen_corpus_sha256"],
            "review_sha256": sha256(manifest).hexdigest(), "recording_report_sha256": sha256(source).hexdigest(),
            "examined": inspected}
