"""Read-only actions on a previously received, explicitly referenced fact."""
import secrets

from .codec import Message


ACTIONS = ("grid.admit/1", "evidence.describe/1")
SOURCES = ("observed", "reported", "inferred")


def decide(request: Message, fact: Message | None) -> Message:
    """Resolve one request within a caller-selected two-party exchange.

    Inputs must be validated by the semantic decoder. The reply always cites
    the request. A missing fact produces a targeted, recoverable error.
    """
    fields = request["fields"]
    target = fields.get("context")
    reply_id = secrets.randbits(32)
    while reply_id in (request["id"], target):
        reply_id = secrets.randbits(32)

    def reply(kind: str, **values: object) -> Message:
        return dict(version=1, id=reply_id, kind=kind,
                    fields={"context": request["id"], **values})

    if request["kind"] != "request" or fields.get("action") not in ACTIONS:
        return reply("error", detail="unsupported-action")
    if target is None or target == request["id"]:
        return reply("error", detail="invalid-reference")
    if fact is None or fact["id"] != target:
        return reply("error", detail="missing-context", value=target)
    if fact["kind"] != "fact":
        return reply("error", detail="expected-fact")
    claim = fact["fields"]
    if fields["action"] == "evidence.describe/1":
        source = claim.get("x-evidence-mode")
        if "x-evidence-mode" not in claim:
            return reply("ack", state="unspecified")
        if source not in SOURCES:
            return reply("error", detail="unsupported-evidence-mode")
        return reply("ack", state="described", value=source)

    point = claim["value"]
    if (claim["subject"] != "grid-observation" or not isinstance(point, dict)
            or any(type(point.get(axis)) is not int for axis in ("x", "y"))
            or "confidence" not in claim):
        return reply("error", detail="invalid-grid-observation")
    admitted = all(0 <= point[k] <= 99 for k in ("x", "y")) and claim["confidence"] >= .8
    return reply("ack", state="accepted" if admitted else "rejected")
