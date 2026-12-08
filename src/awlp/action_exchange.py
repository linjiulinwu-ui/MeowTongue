"""Guarded action requests with an atomic receipt and effect in local SQLite."""
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import secrets
import sqlite3

from . import codec
from .lexicon import FIELD, Lexicon
from .logic import Language

ACTION = "logic.perform/1"
Arguments = dict[str, str | int]


@dataclass(frozen=True)
class Action:
    """A receiver-owned signature, policy formula and SQLite-only handler."""

    roles: Mapping[str, type[str] | type[int]]
    guard: Callable[[Arguments], list]
    apply: Callable[[sqlite3.Connection, Arguments, int], dict | None]


def request(name: str, args: Arguments, ident: int, *, when: list | None = None,
            context: int | None = None, lexicon: Lexicon | None = None) -> codec.Message:
    """Build a request with an optional sender condition and upstream reference."""
    value = {"do": name, "args": args}
    if when is not None:
        value["when"] = when
    fields = {"action": ACTION, "value": value}
    if context is not None:
        fields["context"] = context
    if lexicon is not None:
        fields[FIELD] = lexicon.fingerprint
    message = dict(version=1, id=ident, kind="request", fields=fields)
    parse_request(message)
    codec.encode(message)
    return message


def parse_request(message: codec.Message) -> tuple[str, Arguments, list | None]:
    """Validate the shared request shape and preserve which fields were supplied."""
    fields = message["fields"]
    if (message["kind"] != "request" or fields.get("action") != ACTION
            or fields.keys() - {"action", "value", "context", FIELD}):
        raise ValueError("invalid-action-request")
    value = fields.get("value")
    if (not isinstance(value, dict) or set(value) - {"do", "args", "when"}
            or not isinstance(value.get("do"), str) or not value["do"]
            or not isinstance(value.get("args"), dict)
            or not all(type(argument) in (str, int) for argument in value["args"].values())
            or not isinstance(value.get("when", ["and"]), list)):
        raise ValueError("invalid-action-request")
    return value["do"], value["args"], value.get("when")


class Responder:
    """A single peer's durable action ledger and receiver-side policy."""

    def __init__(self, knowledge: Language, actions: Mapping[str, Action], ledger: Path) -> None:
        self.knowledge = knowledge
        self.actions = dict(actions)
        self.ledger = ledger
        with closing(sqlite3.connect(ledger)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS awlp_actions "
                       "(id INTEGER PRIMARY KEY, request BLOB NOT NULL, reply BLOB NOT NULL)")

    def receive(self, message: codec.Message) -> codec.Message:
        """Commit the result and any action writes together before returning a reply."""
        wire = codec.encode(message)
        canonical = codec.decode(wire)
        ident = canonical["id"]
        with closing(sqlite3.connect(self.ledger)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT request, reply FROM awlp_actions WHERE id = ?", (ident,)).fetchone()
            if previous is not None:
                return codec.decode(previous[1]) if wire == previous[0] else self._reply(ident, detail="id-conflict")
            reply = self._evaluate(db, canonical)
            db.execute("INSERT INTO awlp_actions VALUES (?, ?, ?)", (ident, wire, codec.encode(reply)))
            return reply

    @staticmethod
    def _reply(context: int, **fields: object) -> codec.Message:
        ident = (context + 1 + secrets.randbelow(2**32 - 1)) % 2**32
        return dict(version=1, id=ident, kind="error" if "detail" in fields else "ack",
                    fields={"context": context, **fields})

    def _evaluate(self, db: sqlite3.Connection, message: codec.Message) -> codec.Message:
        ident, fields = message["id"], message["fields"]
        try:
            name, args, condition = parse_request(message)
        except ValueError as exc:
            return self._reply(ident, detail=str(exc))
        if FIELD in fields:
            lexicon = self.knowledge.lexicon
            if lexicon is None or fields[FIELD] != lexicon.fingerprint:
                return self._reply(ident, detail="lexicon-mismatch" if lexicon else "lexicon-required")
        spec = self.actions.get(name)
        if spec is None:
            return self._reply(ident, detail="unsupported-action")
        if args.keys() != spec.roles.keys() or any(type(args[role]) is not expected
                                                 for role, expected in spec.roles.items()):
            return self._reply(ident, detail="invalid-action-arguments")
        for scope, formula in (("requested", ["and"] if condition is None else condition), ("local", spec.guard(args))):
            try:
                evidence = self.knowledge.query(formula)
            except ValueError:
                return self._reply(ident, detail="invalid-action-condition", value={"check": scope})
            if evidence["state"] != "true":
                return self._reply(ident, state="blocked", value={"check": scope, "evidence": evidence})
        db.execute("SAVEPOINT awlp_effect")
        result = spec.apply(db, args, ident)
        if result is None:
            db.execute("ROLLBACK TO awlp_effect")
        db.execute("RELEASE awlp_effect")
        if result is None:
            return self._reply(ident, state="unavailable")
        return self._reply(ident, state="applied", value=result)
