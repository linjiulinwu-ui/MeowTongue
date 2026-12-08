"""Audit the 60 percent frozen corpus and the scoped polarity/order PCM evidence."""

from hashlib import sha256
import json
from pathlib import Path

from awlp import codec, open_language
from experiments.commitment_checkpoint import review_cohort
from experiments.event_order_cases import ORDERS
from experiments.polarity_cases import READINGS

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data/coverage/checkpoint-60.ids"
MEDIA = ROOT / "experiments/results/polarity-order-exchanges-dev96.json"
IDS = READINGS.keys() | ORDERS.keys() | {"01-02", "09-02"}


def _frame(trace: dict) -> dict:
    decoded = trace["decoded"]
    if trace["canonical_packet_bytes"] != len(codec.encode(decoded)) or trace["original_speed_seconds"] <= 0:
        raise ValueError("invalid polarity/order recording size or duration")
    return decoded


def _answers(question: dict, trials: dict, expected: dict) -> int:
    if trials.keys() != expected.keys():
        raise ValueError("missing recorded polarity/order trials")
    for name, trace in trials.items():
        reply = _frame(trace)
        if reply["kind"] != "ack" or reply["fields"] != {**expected[name]["reply"], "context": question["id"]}:
            raise ValueError(f"recorded polarity/order reply changed: {name}")
    return len(trials)


def sixth_checkpoint(audit: dict, *, review: Path = REVIEW, media: Path = MEDIA) -> dict:
    manifest = review.read_bytes()
    active, inspected = review_cohort(audit, manifest, 144, IDS, "sixth")
    source = media.read_bytes()
    report = json.loads(source)
    frames = report["exchanges"]
    if report["corpus_sha256"] != audit["frozen_corpus_sha256"] or len(frames) != len(IDS) or {row["id"] for row in frames} != IDS:
        raise ValueError("recorded polarity/order cohort differs from the frozen corpus")
    replies = receipts = scope_refusals = trigger_replies = 0
    for frame in frames:
        case = active[frame["id"]]
        primary, question = (_frame(frame[key]) for key in ("primary", "question"))
        domains = case["domains"]
        if (frame["text"] != case["text"] or primary != open_language.packet(case["statement"], primary["id"], domains=domains)
                or question != open_language.packet(case["question"], question["id"], domains=domains)):
            raise ValueError("polarity/order recording changed the reviewed speech act or scope")
        act = case["statement"]["act"]
        if act == "ask":
            if primary != question or "receipt" in frame:
                raise ValueError("a polar question changed into a separate speech act")
        else:
            receipt = _frame(frame["receipt"])
            if receipt["kind"] != "ack" or receipt["fields"] != {"context": primary["id"], "state": "received", "value": {"act": act}}:
                raise ValueError("a polarity/order acknowledgement changed the original act")
            receipts += 1
        replies += _answers(question, frame["trials"], case["trials"])
        if domains:
            refused = _frame(frame["scope_refusal"])
            if refused["kind"] != "error" or refused["fields"] != {"context": question["id"], "detail": "domain-mismatch"}:
                raise ValueError("a changed finite scope was accepted")
            scope_refusals += 1
        if "trigger_trials" in case:
            trigger = _frame(frame["trigger_question"])
            if trigger != open_language.packet(case["trigger_question"], trigger["id"]):
                raise ValueError("recorded order trigger changed its precondition")
            trigger_replies += _answers(trigger, frame["trigger_trials"], case["trigger_trials"])
    return {"audited_gate": 60, "examined_count": len(inspected), "duplicate_expressions": 0, "duplicate_texts": 0,
            "evidence_trials": sum(case["trials"] for case in inspected), "new_acoustic_replies": replies,
            "speech_act_receipts": receipts, "scope_refusals": scope_refusals, "trigger_replies": trigger_replies,
            "frozen_corpus_sha256": audit["frozen_corpus_sha256"], "review_sha256": sha256(manifest).hexdigest(),
            "recording_report_sha256": sha256(source).hexdigest(), "examined": inspected}
