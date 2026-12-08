"""Check the frozen 80 percent cohort, original-speed WAV exchanges and learned words."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import open_language
from experiments.commitment_checkpoint import review_cohort
from experiments.operational_cases import INSTRUCTIONS, POLICIES
from experiments.polarity_checkpoint import _answers, _frame
from experiments.reason_checkpoint import scoped_signature
from experiments.scoped_word_cases import WORDS

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-80.ids"
MEDIA = ROOT / "experiments/results/operational-exchanges-dev100.json"
SHARED = ROOT / "experiments/results/operational-shared-words-dev100.json"
WORK = ROOT / "runs/language-dev100/operations"
SHARED_WORK = ROOT / "runs/language-dev100/shared-words"
IDS = WORDS.keys() | INSTRUCTIONS.keys() | POLICIES.keys()
SHARED_TRIALS = {(key, "fits-agreed-definition") for key in WORDS} | {
    ("03-15", "different-context-only"), ("05-15", "different-context-only"),
    ("09-15", "category-refuted"), ("11-15", "conflicting-category"), ("12-15", "different-context-only"),
}


def _definition_meanings(active: dict) -> dict[str, list[str]]:
    signatures = {}
    records = {}
    for ident, case in active.items():
        if case.get("statement", {}).get("act") != "define":
            continue
        rows = json.loads(scoped_signature(case))["define"]
        records[ident] = []
        for row in rows:
            content = json.dumps([row["arity"], row["body"]], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            digest = sha256(content.encode()).hexdigest()
            if digest in signatures:
                raise ValueError(f"two names share a normalized definition: {ident} and {signatures[digest]}")
            signatures[digest] = ident
            records[ident].append(digest)
    return records


def _shared_words(active: dict, source: dict) -> int:
    sessions = source["sessions"]
    expected_keys = {f"{ident}/{trial}" for ident, trial in SHARED_TRIALS}
    if sessions.keys() != expected_keys:
        raise ValueError("shared word recordings do not match the declared trial set")
    for ident, label in SHARED_TRIALS:
        case, row = active[ident], sessions[f"{ident}/{label}"]
        history = row["history"]
        declaration = case["statement"]
        question = case["shared_question"]
        expected = case["trials"][label]
        receipt_fields = {key: case["receipt"][key] for key in ("state", "value")}
        expected_fields = {key: expected["reply"][key] for key in ("state", "value")}
        if (row["id"] != ident or row["label"] != label or len(history) != 3
                or history[0]["act"] != declaration or history[0]["outcome"] != receipt_fields
                or history[1]["act"] != question or history[1]["outcome"]["state"] != "unknown"
                or history[2]["act"] != question or history[2]["outcome"] != expected_fields
                or row["catalog"]["definitions"] != declaration["define"]):
            raise ValueError(f"the learned definition or receiver-local evidence changed: {ident}/{label}")
        if set(row["audio"]) != {"a_to_b", "b_to_a"} or any(
                track["seconds"] <= 0 or track["canonical_packet_bytes"] <= 0 for track in row["audio"].values()):
            raise ValueError(f"missing bidirectional PCM for {ident}/{label}")
    return len(sessions)


def eighth_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA, shared: Path = SHARED) -> dict:
    manifest = review.read_bytes()
    active, inspected = review_cohort(audit, manifest, 192, IDS, "eighth")
    meanings = _definition_meanings(active)
    audio_file, shared_file = media.read_bytes(), shared.read_bytes()
    report, learning = json.loads(audio_file), json.loads(shared_file)
    rows = report["exchanges"]
    if (any(item["corpus_sha256"] != audit["frozen_corpus_sha256"] for item in (report, learning))
            or len(rows) != len(IDS) or {row["id"] for row in rows} != IDS):
        raise ValueError("recorded operating-language cohort differs from the frozen corpus")
    replies = requests = definitions = refusals = guards = 0
    for row in rows:
        case = active[row["id"]]
        primary, question = (_frame(row[key]) for key in ("primary", "question"))
        domains = case["domains"]
        if (row["text"] != case["text"] or primary != open_language.packet(case["statement"], primary["id"], domains=domains)
                or question != open_language.packet(case["question"], question["id"], domains=domains)):
            raise ValueError(f"operating-language recording changed the syntax or scope: {row['id']}")
        receipt = _frame(row["receipt"])
        if case["statement"]["act"] == "define":
            expected = case["receipt"]
            definitions += 1
        else:
            expected = {"state": "received", "value": {"act": "request"}}
            requests += 1
        if receipt["kind"] != "ack" or receipt["fields"] != {**expected, "context": primary["id"]}:
            raise ValueError(f"operating-language receipt changed: {row['id']}")
        replies += _answers(question, row["trials"], case["trials"])
        if domains:
            refusal = _frame(row["scope_refusal"])
            if refusal["kind"] != "error" or refusal["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
                raise ValueError(f"receiver accepted a modified scope: {row['id']}")
            refusals += 1
        if "trigger_question" in case:
            guard = _frame(row["trigger_question"])
            if guard != open_language.packet(case["trigger_question"], guard["id"]):
                raise ValueError(f"conditional request trigger changed: {row['id']}")
            guards += _answers(guard, row["trigger_trials"], case["trigger_trials"])
    return {"audited_gate": 80, "examined_count": len(inspected), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(row["trials"] for row in inspected), "new_acoustic_replies": replies,
            "request_receipts": requests, "definition_receipts": definitions, "scope_refusals": refusals,
            "guard_replies": guards, "shared_learning_sessions": _shared_words(active, learning),
            "normalized_definition_bodies": meanings,
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"], "review_sha256": sha256(manifest).hexdigest(),
            "recording_report_sha256": sha256(audio_file).hexdigest(), "learning_report_sha256": sha256(shared_file).hexdigest(),
            "examined": inspected}
