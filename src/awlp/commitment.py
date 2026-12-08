"""Quote a commitment and query its record, trigger and performance independently."""

import json

from . import codec, logic, open_language

_PREFIX = "awlp-commitment/1:"
CHECK = "?check"


def assertion(speaker: str, recipient: str, goal: list, *, when: list | None = None) -> dict:
    """Use the existing promises relation with a closed, canonical commitment value."""
    for role in (speaker, recipient):
        if not isinstance(role, str) or not role.strip() or role.startswith(("?", _PREFIX)):
            raise ValueError("a commitment needs a resolved speaker and recipient")
    language = logic.Language({}, lexicon=open_language.lexicon())
    language.validate_query(goal)
    content = {"goal": goal}
    if when is not None:
        language.validate_query(when)
        content["when"] = when
    quoted = _PREFIX + json.dumps(codec.canonical(content), ensure_ascii=False, separators=(",", ":"))
    return {"act": "assert", "claim": ["promises", speaker, recipient, quoted]}


def read_assertion(body: dict) -> dict:
    """Recover the quoted formulas from a decoded assertion without executing them."""
    if not isinstance(body, dict) or body.keys() != {"act", "claim"} or body["act"] != "assert":
        raise ValueError("expected a commitment assertion")
    match body["claim"]:
        case ["promises", speaker, recipient, str(quoted)] if quoted.startswith(_PREFIX):
            pass
        case _:
            raise ValueError("expected a quoted commitment")
    try:
        content = json.loads(quoted[len(_PREFIX):])
    except RecursionError as exc:
        raise ValueError("commitment quotation nesting exceeds limit") from exc
    if not isinstance(content, dict) or not {"goal"} <= content.keys() <= {"goal", "when"}:
        raise ValueError("expected a quoted goal and optional trigger")
    if assertion(speaker, recipient, content["goal"], when=content.get("when")) != body:
        raise ValueError("noncanonical commitment quotation")
    return {"speaker": speaker, "recipient": recipient, **content}


def assessment(body: dict) -> tuple[dict, dict[str, list[str]]]:
    """Build one scoped question whose rows each require their own evidence."""
    decoded = read_assertion(body)
    checks = {"有承诺记录": body["claim"], "行动满足所承诺内容": decoded["goal"]}
    if "when" in decoded:
        checks["条件已发生"] = decoded["when"]
    formula = ["or", *(["and", ["eq", CHECK, label], claim] for label, claim in checks.items())]
    return {"act": "ask", "bind": {CHECK: "commitment_checks"}, "ask": formula}, {"commitment_checks": list(checks)}
