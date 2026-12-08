"""Stable state and short proof identifiers used by logic wire formats."""

import re

STATES = ("true", "false", "both", "unknown", "bindings")
BINDING_EVIDENCE = ("support", "refute", "need")
PREMISE_PATTERN = re.compile(r"premise:(0|[1-9][0-9]{0,2})")
EVIDENCE_PATTERN = re.compile(r"([fr])(0|[1-9][0-9]?)")


def evidence_code(value: object) -> int | None:
    if isinstance(value, str):
        if (match := EVIDENCE_PATTERN.fullmatch(value)) and int(match[2]) < 64:
            return int(match[2]) + (64 if match[1] == "r" else 0)
        if (match := PREMISE_PATTERN.fullmatch(value)) and int(match[1]) < 128:
            return 128 + int(match[1])
    return None


def evidence_name(code: int) -> str:
    if code < 64:
        return f"f{code}"
    if code < 128:
        return f"r{code - 64}"
    return f"premise:{code - 128}"
