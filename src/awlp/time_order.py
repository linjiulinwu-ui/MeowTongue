"""Ask about actual event order and derive it from local endpoint evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import logic, open_language
from .time_language import instant


def question(earlier: str, later: str) -> dict:
    """Build an AWLP question about two identified events in a strict order."""
    if any(not isinstance(event, str) or not event.strip() or event.startswith("?") for event in (earlier, later)):
        raise ValueError("order requires two identified events")
    if earlier == later:
        raise ValueError("an event cannot strictly precede itself")
    body = {"act": "ask", "ask": ["before", earlier, later]}
    open_language.packet(body, 0)
    return body


def offset(earlier: str, later: str, seconds: int, *, ask: bool = False) -> dict:
    """Express an occurrence at an exact positive offset from an observed end."""
    if any(not isinstance(event, str) or not event.strip() or event.startswith("?") for event in (earlier, later)):
        raise ValueError("offset requires two identified events")
    if earlier == later:
        raise ValueError("offset requires a distinct end and occurrence event")
    if type(seconds) is not int or not 0 < seconds < 2**63:
        raise ValueError("offset must be a positive number of integer seconds")
    measured = [logic.OPEN_EXISTS, "?end", ["ends_at", earlier, "?end"],
                [logic.OPEN_EXISTS, "?taken", ["occurs_at", later, "?taken"],
                 ["eq", "?taken", ["add", "?end", seconds]]]]
    body = {"act": "ask", "ask": measured} if ask else {"act": "assert", "claim": measured}
    open_language.packet(body, 0)
    return body


def with_order_rules(knowledge: dict, earlier: str, later: str, candidate_instants: list[str]) -> dict:
    """Add support and rebuttal rules for the identified pair's observed endpoints."""
    ordering = question(earlier, later)["ask"]
    if not isinstance(candidate_instants, list) or not candidate_instants:
        raise ValueError("order requires a nonempty list of candidate instants")
    timestamps = sorted({instant(value) for value in candidate_instants})
    existing = logic.Language(knowledge, lexicon=open_language.lexicon())
    pair_key = sha256(json.dumps([earlier, later], ensure_ascii=False).encode()).hexdigest()[:20]
    domain_name = f"order_{pair_key}"
    if domain_name in existing.domains and existing.domains[domain_name] != timestamps:
        raise ValueError("the order pair already has a different endpoint domain")
    domains = {**existing.domains, domain_name: timestamps}
    variables = {"?end": domain_name, "?start": domain_name}
    predicates = [["ends_at", earlier, "?end"], ["starts_at", later, "?start"]]
    rules = [
        {"id": f"order:{pair_key}:{op}", "vars": variables,
         "if": ["and", *predicates, [op, "?end", "?start"]], "then": conclusion}
        for op, conclusion in (("lt", ordering), ("ge", ["not", ordering]))
    ]
    existing_rules = {rule["id"]: rule for rule in existing.rules}
    program = dict(knowledge, domains=domains, rules=[*existing.rules])
    for rule in rules:
        previous = existing_rules.get(rule["id"])
        if previous is None:
            program["rules"].append(rule)
        elif previous != rule:
            raise ValueError("a local rule conflicts with the generated order rule")
    logic.Language(program, lexicon=open_language.lexicon())
    return program


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    ask = modes.add_parser("ask", help="write a v1 question about two identified events")
    offset_mode = modes.add_parser("offset", help="write an exact offset from an actual end to an actual occurrence")
    offset_mode.add_argument("--seconds", type=int, required=True)
    offset_mode.add_argument("--ask", action="store_true", help="ask for support instead of sending a statement")
    rules = modes.add_parser("rules", help="add local proof rules based on actual end and start observations")
    rules.add_argument("--times", required=True, type=Path, help="JSON candidate instants with explicit offsets")
    rules.add_argument("--knowledge", type=Path, help="local logic facts and rules in JSON")
    for command in (ask, rules, offset_mode):
        command.add_argument("earlier")
        command.add_argument("later")
        command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "ask":
            result = question(args.earlier, args.later)
        elif args.mode == "offset":
            result = offset(args.earlier, args.later, args.seconds, ask=args.ask)
        else:
            times = json.loads(args.times.read_text(encoding="utf-8-sig"))
            knowledge = json.loads(args.knowledge.read_text(encoding="utf-8-sig")) if args.knowledge else {}
            result = with_order_rules(knowledge, args.earlier, args.later, times)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
