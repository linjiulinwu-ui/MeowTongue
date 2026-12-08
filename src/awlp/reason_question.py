"""Compose evidence-scoped why questions from existing AWLP v1 relations."""

from collections.abc import Sequence
from typing import Literal

REASON = "?reason"


def question(target: str, *, mode: Literal["cause", "basis"], conditions: Sequence[list] = (),
             domain: str = "reasons") -> dict:
    """Ask about actual causes or documented premises within a shared candidate domain."""
    if not isinstance(target, str) or not target.strip() or target.startswith("?"):
        raise ValueError("a reason question needs the resolved event or conclusion")
    if not isinstance(domain, str) or not domain.strip():
        raise ValueError("a reason question needs a candidate domain")
    if mode == "cause":
        links = [["happens", target], ["happens", REASON], ["causes", REASON, target]]
    elif mode == "basis":
        links = [["derived_from", target, REASON]]
    else:
        raise ValueError("unknown reason question mode")
    return {"act": "ask", "bind": {REASON: domain}, "ask": ["and", *conditions, *links]}
