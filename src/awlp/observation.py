"""Compose comparisons of independently observed, same-unit values."""

import argparse
import json
from pathlib import Path

from . import logic, open_language

_SIDE = "?side"
_DOMAIN = "comparison_sides"
_SIDES = ("below", "at_or_above")
_STATES = {(True, False): "true", (False, True): "false", (True, True): "both", (False, False): "unknown"}


def _labels(*values: str) -> None:
    if any(not isinstance(value, str) or not value.strip() or value.startswith("?") for value in values):
        raise ValueError("comparisons require named objects, properties and units")


def threshold(thing: str, attribute: str, unit: str, bound: int, *, minimum: int | None = None) -> tuple[dict, dict]:
    """Collect positive observations on both sides of a strict threshold."""
    _labels(thing, attribute, unit)
    if type(bound) is not int or not -(2**63) <= bound < 2**63:
        raise ValueError("comparison bound must be a signed integer")
    if minimum is not None and (type(minimum) is not int or not -(2**63) <= minimum < 2**63):
        raise ValueError("minimum observation must be a signed integer")
    observed = ["measured", thing, attribute, "?amount", unit]
    arms = []
    for label, op in zip(_SIDES, ("lt", "ge"), strict=True):
        compared = [op, "?amount", bound]
        if minimum is not None:
            compared = ["and", ["ge", "?amount", minimum], compared]
        arms.append(["and", ["eq", _SIDE, label], [logic.OPEN_EXISTS, "?amount", observed, compared]])
    body = {"act": "ask", "ask": ["or", *arms], "bind": {_SIDE: _DOMAIN}}
    return body, {_DOMAIN: list(_SIDES)}


def threshold_state(fields: dict) -> str:
    """Combine evidence for the two clauses in a threshold reply."""
    if not isinstance(fields, dict) or fields.get("state") != "bindings" or not isinstance(fields.get("value"), dict):
        raise ValueError("expected a threshold binding reply")
    rows = fields["value"].get("rows")
    if not isinstance(rows, list) or len(rows) != len(_SIDES):
        raise ValueError("threshold reply must contain both evidence sides")
    states = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("bind"), dict) or set(row["bind"]) != {_SIDE}:
            raise ValueError("invalid threshold evidence binding")
        label, state = row["bind"][_SIDE], row.get("state")
        if (not isinstance(label, str) or label not in _SIDES or label in states
                or not isinstance(state, str) or state not in _STATES.values()):
            raise ValueError("invalid threshold evidence side or state")
        states[label] = state in {"true", "both"}
    return _STATES[(states[_SIDES[0]], states[_SIDES[1]])]


def measured_order(left: str, right: str, attribute: str, unit: str, *, ask: bool = False) -> dict:
    """Express that the left object has a greater observation on the same scale."""
    _labels(left, right, attribute, unit)
    if left == right:
        raise ValueError("measured order requires distinct objects")
    formula = [logic.OPEN_EXISTS, "?left", ["measured", left, attribute, "?left", unit],
               [logic.OPEN_EXISTS, "?right", ["measured", right, attribute, "?right", unit],
                ["gt", "?left", "?right"]]]
    return {"act": "ask", "ask": formula} if ask else {"act": "assert", "claim": formula}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    below = modes.add_parser("below", help="ask for observed evidence below and at or above a bound")
    below.add_argument("thing")
    below.add_argument("--bound", required=True, type=int)
    below.add_argument("--minimum", type=int, help="lowest valid observation for the selected property")
    below.add_argument("--domains-out", required=True, type=Path)
    greater = modes.add_parser("greater", help="express a greater observation on the same scale")
    greater.add_argument("left")
    greater.add_argument("right")
    greater.add_argument("--ask", action="store_true")
    for mode in (below, greater):
        mode.add_argument("--property", required=True)
        mode.add_argument("--unit", required=True)
        mode.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "below":
            if args.out.resolve() == args.domains_out.resolve():
                raise ValueError("write the command and public domain to different files")
            body, domains = threshold(args.thing, args.property, args.unit, args.bound, minimum=args.minimum)
        else:
            body, domains = measured_order(args.left, args.right, args.property, args.unit, ask=args.ask), None
        open_language.packet(body, 0, domains=domains)
        args.out.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if domains is not None:
            args.domains_out.write_text(json.dumps(domains, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
