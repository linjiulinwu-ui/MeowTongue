"""Build v1 questions that seek evidence of a conditional counterexample."""

import argparse
import json
from pathlib import Path

from . import open_language


def counterexample_question(rule: dict, domains: dict | None = None, *, mode: str = "rows") -> dict:
    """Ask where a condition has support and its expected result has rebuttal."""
    if not isinstance(rule, dict) or not {"if", "then"} <= rule.keys() <= {"if", "then", "bind"}:
        raise ValueError("condition requires if and then formulas and may include bind")
    if mode not in ("rows", "any"):
        raise ValueError("condition mode must be rows or any")
    bindings = rule.get("bind", {})
    if not isinstance(bindings, dict):
        raise ValueError("condition bindings must map variables to finite domains")
    finding = ["and", rule["if"], ["not", rule["then"]]]
    body = {"act": "ask", "ask": finding}
    if bindings and mode == "any":
        body["ask"] = ["exists", bindings, finding]
    elif bindings:
        body["bind"] = bindings
    open_language.packet(body, 0, domains=domains)
    return body


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rule", type=Path, help="JSON with if, then, and optional bind")
    parser.add_argument("--domains", type=Path, help="JSON mapping scope names to finite domains")
    parser.add_argument("--mode", choices=("rows", "any"), default="rows")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        rule = json.loads(args.rule.read_text(encoding="utf-8-sig"))
        domains = json.loads(args.domains.read_text(encoding="utf-8-sig")) if args.domains else None
        body = counterexample_question(rule, domains, mode=args.mode)
        args.out.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
