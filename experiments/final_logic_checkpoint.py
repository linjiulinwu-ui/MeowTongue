"""Close the frozen 240-reading logic benchmark with scoped acoustic evidence."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import open_language, policy
from experiments.commitment_checkpoint import review_cohort
from experiments.contextual_checkpoint import REVIEW as NINTH
from experiments.final_context_cases import CONTEXTS
from experiments.final_policy_cases import POLICIES, UNIVERSALS
from experiments.polarity_checkpoint import _answers, _frame
from experiments.scenario_cases import IDS as SCENARIOS

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data/coverage/corpus.jsonl"
REVIEW = ROOT / "data/coverage/checkpoint-100.ids"
MEDIA = ROOT / "experiments/results/final-logic-exchanges-dev106.json"
WORK = ROOT / "runs/language-dev106/final-logic"
IDS = CONTEXTS.keys() | POLICIES.keys() | UNIVERSALS.keys() | {"07-20", "11-20", "09-18", "12-18"}


def tenth_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    raw = review.read_bytes()
    ninth = set(NINTH.read_text(encoding="utf-8").splitlines())
    existing = ninth | SCENARIOS
    frozen = {json.loads(line)["id"] for line in CORPUS.read_bytes().splitlines()}
    if existing.intersection(IDS) or existing | IDS != frozen or set(raw.decode().splitlines()) != frozen:
        raise ValueError("the tenth checkpoint must cover every frozen ID exactly once")
    active, cohort = review_cohort(audit, raw, len(frozen), IDS, "tenth")
    recorded = media.read_bytes()
    report = json.loads(recorded)
    exchanges = report["exchanges"]
    if (report["corpus_sha256"] != audit["frozen_corpus_sha256"] or len(exchanges) != len(IDS)
            or {row["id"] for row in exchanges} != IDS):
        raise ValueError("final logic recordings omit reviewed readings")

    replies = receipts = scopes = application = separate = 0
    meanings = set()
    for row in exchanges:
        source = active[row["id"]]
        primary, question, receipt = (_frame(row[key]) for key in ("primary", "question", "receipt"))
        domains = source["domains"]
        statement = source["statement"]
        if (row["text"] != source["text"] or primary != open_language.packet(statement, primary["id"], domains=domains)
                or question != open_language.packet(source["question"], question["id"], domains=domains)):
            raise ValueError(f"final logic recordings changed the formula: {row['id']}")
        if (receipt["kind"] != "ack" or receipt["fields"] != {"context": primary["id"], "state": "received",
                                                                "value": {"act": statement["act"]}}):
            raise ValueError("final logic receipt changed the speech act")
        receipts += 1
        replies += _answers(question, row["trials"], source["trials"])
        if domains:
            refusal = _frame(row["scope_refusal"])
            if refusal["kind"] != "error" or refusal["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
                raise ValueError("the receiver accepted a changed benchmark scope")
            scopes += 1
        if "checks" in source:
            declaration = policy.read(primary["fields"]["value"])
            idea = json.dumps([declaration.kind, declaration.scope, declaration.condition, declaration.consequence],
                              ensure_ascii=False)
            if idea in meanings or row["checks"].keys() != source["checks"].keys():
                raise ValueError("duplicated policy meaning or missing policy checks")
            meanings.add(idea)
            for name, check in row["checks"].items():
                expected = source["checks"][name]
                asked = _frame(check["question"])
                if asked != open_language.packet(expected["question"], asked["id"]):
                    raise ValueError("recorded policy check changed meaning")
                checked = _answers(asked, check["trials"], expected["trials"])
                if name == "applicability":
                    application += checked
                else:
                    separate += checked
    return {"audited_gate": 100, "examined_count": len(cohort), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(item["trials"] for item in cohort), "new_acoustic_replies": replies,
            "speech_act_receipts": receipts, "scope_refusals": scopes, "policy_applicability_checks": application,
            "quoted_consequence_checks": separate, "frozen_corpus_sha256": audit["frozen_corpus_sha256"],
            "review_sha256": sha256(raw).hexdigest(), "recording_report_sha256": sha256(recorded).hexdigest(),
            "examined": cohort}
