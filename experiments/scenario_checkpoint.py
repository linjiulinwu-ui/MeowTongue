"""Validate the five reviewed modal readings against decoded cat-call exchanges."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import open_language, scenario
from experiments.commitment_checkpoint import review_cohort
from experiments.contextual_checkpoint import REVIEW
from experiments.polarity_checkpoint import _answers, _frame
from experiments.scenario_cases import IDS

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "runs/language-dev105/scenarios"
MEDIA = ROOT / "experiments/results/scenario-exchanges-dev105.json"


def verify_scenario_exchanges(audit: dict, *, media: Path = MEDIA) -> dict:
    previous = set(REVIEW.read_text(encoding="utf-8").splitlines())
    if previous.intersection(IDS) or len(previous) != 216:
        raise ValueError("the scenario cases must extend the ninth checkpoint")
    manifest = ("\n".join(sorted(previous | IDS)) + "\n").encode()
    active, inspected = review_cohort(audit, manifest, 221, IDS, "provisional scenario audit")
    data = media.read_bytes()
    report = json.loads(data)
    exchanged = report["exchanges"]
    if (report["corpus_sha256"] != audit["frozen_corpus_sha256"] or len(exchanged) != len(IDS)
            or {row["id"] for row in exchanged} != IDS):
        raise ValueError("scenario exchanges differ from the frozen cohort")
    replies = separate = scopes = 0
    signatures = set()
    for row in exchanged:
        case = active[row["id"]]
        domain = case["domains"]
        claim, question = (_frame(row[key]) for key in ("statement", "question"))
        if (row["text"] != case["text"] or claim != open_language.packet(case["statement"], claim["id"], domains=domain)
                or question != open_language.packet(case["question"], question["id"], domains=domain)):
            raise ValueError("scenario recording changed its scope or content")
        parsed = scenario.read(claim["fields"]["value"])
        signature = json.dumps([parsed.basis, parsed.strength, parsed.assumption, parsed.outcome], ensure_ascii=False)
        if signature in signatures or parsed.question() != question["fields"]["value"]:
            raise ValueError("duplicate or changed scenario meaning")
        signatures.add(signature)
        receipt = _frame(row["receipt"])
        if receipt["kind"] != "ack" or receipt["fields"] != {"context": claim["id"], "state": "received",
                                                                "value": {"act": "assert"}}:
            raise ValueError("scenario assertion receipt changed")
        refusal = _frame(row["scope_refusal"])
        if refusal["kind"] != "error" or refusal["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
            raise ValueError("scenario receiver accepted a changed world roster")
        scopes += 1
        replies += _answers(question, row["trials"], case["trials"])
        if row["isolation"].keys() != case["isolation"].keys():
            raise ValueError("missing actual-world isolation trial")
        for key, trace in row["isolation"].items():
            isolated = _frame(trace["question"])
            fixture = case["isolation"][key]
            if isolated != open_language.packet(fixture["question"], isolated["id"]):
                raise ValueError("actual-world question changed")
            separate += _answers(isolated, {key: trace["reply"]}, {key: fixture})
    return {"examined_readings": len(inspected), "new_readings": len(signatures),
            "primary_evidence_trials": sum(case["trials"] for case in inspected),
            "new_acoustic_replies": replies, "actual_world_isolation_checks": separate, "scope_refusals": scopes,
            "corpus_sha256": audit["frozen_corpus_sha256"], "recording_report_sha256": sha256(data).hexdigest()}
