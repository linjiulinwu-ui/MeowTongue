"""Compile reviewed action senses and their participants into open AWLP clauses."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re

from . import cat_script, cat_voice, omw, open_language, time_language
from .noun_lexicon import SOURCE
from .open_draft import _unique

SCHEMA = "awlp.actions/1"
EVENTS = "action_events"
ACTORS = "action_actors"
_WORD = re.compile(r"[\u3400-\u9fff]{2,6}\Z")
_SENSE = re.compile(r"oewn-[0-9]{8}-v\Z")
_CLAUSE = {"ask": "ask", "assert": "claim", "request": "goal"}


@dataclass(frozen=True)
class Action:
    label: str
    sense: str
    patient_required: bool

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not _WORD.fullmatch(self.label):
            raise ValueError("expected a canonical Chinese action word of two to six characters")
        if not isinstance(self.sense, str) or not _SENSE.fullmatch(self.sense) or type(self.patient_required) is not bool:
            raise ValueError("expected a verb sense and an explicit patient role policy")


class Actions:
    def __init__(self, entries: list[Action]) -> None:
        self.entries = tuple(entries)
        self._labels = {entry.label: entry for entry in entries}
        if len(self._labels) != len(self.entries) or len({entry.sense for entry in self.entries}) != len(self.entries):
            raise ValueError("duplicate action spelling or synonymous sense")

    @classmethod
    def from_json(cls, data: object) -> "Actions":
        if (not isinstance(data, dict) or data.keys() != {"schema", "source", "entries"} or data["schema"] != SCHEMA
                or data["source"] != SOURCE or not isinstance(data["entries"], list)):
            raise ValueError("expected a pinned AWLP action catalog")
        if any(not isinstance(row, dict) or row.keys() != {"label", "sense", "patient_required"} for row in data["entries"]):
            raise ValueError("invalid action catalog row")
        return cls([Action(**row) for row in data["entries"]])

    def to_json(self) -> dict:
        return {"schema": SCHEMA, "source": SOURCE.copy(), "entries": [asdict(item) for item in self.entries]}

    def lookup(self, label: str) -> Action:
        try:
            return self._labels[omw.lookup_key(label)]
        except KeyError as exc:
            raise ValueError(f"action {label!r} is outside this audited catalog") from exc

    def clause(self, label: str, event: str, actor: str, *, patient: str | None = None,
               place: str | None = None, at: str | None = None, mode: str = "ask", ident: int = 1) -> dict:
        """Describe one named event; every participant refers to that same event."""
        if mode not in _CLAUSE:
            raise ValueError("unknown action clause mode")
        _check_names(event, actor, *(item for item in (patient, place) if item is not None))
        formula = self._formula(label, event, actor, patient, place, at)
        return open_language.packet({"act": mode, _CLAUSE[mode]: formula}, ident)

    def who(self, label: str, *, domains: dict, patient: str | None = None,
            place: str | None = None, at: str | None = None, ident: int = 1) -> dict:
        """Look for each candidate actor with at least one matching candidate event."""
        if not isinstance(domains, dict):
            raise ValueError("action question requires a public domain map")
        for domain in (EVENTS, ACTORS):
            members = domains.get(domain)
            if not isinstance(members, list) or not members:
                raise ValueError(f"{domain} must be a nonempty list of identifiers")
            _check_names(*members)
        _check_names(*(item for item in (patient, place) if item is not None))
        formula = self._formula(label, "?event", "?actor", patient, place, at)
        body = {"act": "ask", "ask": ["exists", {"?event": EVENTS}, formula], "bind": {"?actor": ACTORS}}
        return open_language.packet(body, ident, domains=domains)

    def _formula(self, label: str, event: str, actor: str, patient: str | None, place: str | None, at: str | None) -> list:
        action = self.lookup(label)
        if action.patient_required != (patient is not None):
            raise ValueError("supply exactly the patient role defined by this action sense")
        parts = [["happens", event], ["instance_of", event, action.sense], ["agent_of", actor, event]]
        if patient is not None:
            parts.append(["patient_of", patient, event])
        if place is not None:
            parts.append(["located", event, place])
        if at is not None:
            parts.append(["occurs_at", event, time_language.instant(at)])
        return ["and", *parts]


def _check_names(*names: str) -> None:
    if any(not isinstance(name, str) or not name.strip() or name.startswith("?") for name in names):
        raise ValueError("event and participants must be explicit identifiers")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("lookup").add_argument("verb")
    clause = commands.add_parser("clause")
    clause.add_argument("verb")
    clause.add_argument("event")
    clause.add_argument("actor")
    clause.add_argument("--mode", choices=_CLAUSE, default="ask")
    who = commands.add_parser("who", help="ask for actors over shared event and actor candidates")
    who.add_argument("verb")
    who.add_argument("--domains", required=True, type=Path, help="JSON map containing action_events and action_actors")
    for command in (clause, who):
        command.add_argument("--patient")
        command.add_argument("--place")
        command.add_argument("--at")
        command.add_argument("--id", type=int, default=1)
        command.add_argument("--meow", type=Path)
        command.add_argument("--wav", type=Path)
    args = parser.parse_args(argv)
    try:
        entries = Actions.from_json(json.loads(args.catalog.read_text(encoding="utf-8"), object_pairs_hook=_unique))
        if args.action == "lookup":
            result = asdict(entries.lookup(args.verb))
        else:
            params = {"patient": args.patient, "place": args.place, "at": args.at, "ident": args.id}
            if args.action == "clause":
                result = entries.clause(args.verb, args.event, args.actor, mode=args.mode, **params)
            else:
                domains = json.loads(args.domains.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
                result = entries.who(args.verb, domains=domains, **params)
            if args.meow:
                args.meow.write_text(cat_script.encode(result) + "\n", encoding="utf-8")
            if args.wav:
                cat_voice.compile_score(result).write(args.wav)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
