"""Express a speaker's stance toward quoted AWLP content using v1 relations."""

import json

from . import codec, logic, open_language


_PREFIX = "awlp-quote/1:"
_SUSPECTED = "倾向怀疑所引命题为真的状态"
_PRIOR_BELIEF = "曾持有所引命题的信念"


def quote(content: list) -> str:
    """Quote a closed formula by value, keeping it out of the receiver's facts."""
    logic.Language({}, lexicon=open_language.lexicon()).validate_query(content)
    return _PREFIX + json.dumps(codec.canonical(content), ensure_ascii=False, separators=(",", ":"))


def unquote(quoted: str) -> list:
    """Recover and validate a canonical quotation without asserting it."""
    if not isinstance(quoted, str) or not quoted.startswith(_PREFIX):
        raise ValueError("missing AWLP quotation")
    try:
        content = json.loads(quoted[len(_PREFIX):])
    except RecursionError as exc:
        raise ValueError("quoted formula nesting exceeds limit") from exc
    if quote(content) != quoted:
        raise ValueError("noncanonical AWLP quotation")
    return content


def _reference(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not value.startswith(("?", _PREFIX))


def assertion(holder: str, content: list, stance: str = "belief", *,
              record: str | None = None, utterance: str | None = None) -> dict:
    """Create a report of a belief, directed suspicion, or prior belief."""
    if not _reference(holder):
        raise ValueError("an attitude needs a resolved holder")
    quoted = quote(content)
    if stance == "belief" and record is None and utterance is None:
        claim = ["believes", holder, quoted]
    elif stance == "suspicion" and _reference(record) and utterance is None:
        claim = ["and", ["instance_of", record, _SUSPECTED], ["agent_of", holder, record],
                 ["describes", record, quoted], ["uncertain_about", holder, quoted]]
    elif stance == "prior-belief" and _reference(record) and _reference(utterance) and record != utterance:
        claim = ["and", ["instance_of", record, _PRIOR_BELIEF], ["agent_of", holder, record],
                 ["describes", record, quoted], ["happens", record], ["before", record, utterance]]
    else:
        raise ValueError("invalid stance or missing attitude record and utterance reference")
    return {"act": "assert", "claim": claim}


def read_assertion(body: dict) -> dict:
    """Recover a stance and its original formula from a decoded attitude assertion."""
    if not isinstance(body, dict) or body.keys() != {"act", "claim"} or body["act"] != "assert":
        raise ValueError("expected an attitude assertion")
    claim = body["claim"]
    if not isinstance(claim, list):
        raise ValueError("invalid attitude claim")
    record = utterance = None
    match claim:
        case ["believes", holder, quoted]:
            stance = "belief"
        case ["and", ["instance_of", record, kind], ["agent_of", holder, _],
              ["describes", _, quoted], ["uncertain_about", _, _]] if kind == _SUSPECTED:
            stance = "suspicion"
        case ["and", ["instance_of", record, kind], ["agent_of", holder, _],
              ["describes", _, quoted], ["happens", _], ["before", _, utterance]] if kind == _PRIOR_BELIEF:
            stance = "prior-belief"
        case _:
            raise ValueError("unknown attitude claim shape")
    content = unquote(quoted)
    if assertion(holder, content, stance, record=record, utterance=utterance) != body:
        raise ValueError("noncanonical or inconsistent attitude assertion")
    return {"holder": holder, "content": content, "stance": stance, "record": record, "utterance": utterance}
