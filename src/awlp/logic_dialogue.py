"""Stateful, turn-taking logic exchanges between two AWLP endpoints."""
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import secrets
from typing import TextIO
import wave

import msgspec

from . import codec
from .codec import Message
from .lexicon import FIELD, ID_PATTERN, Lexicon
from .logic import Atom, Language, OPEN_EXISTS, QUANTIFIERS
from .logic_exchange import ACTION, DOMAIN_FIELD, answer, fingerprint_domains, referenced_domains

OPEN = "logic.dialogue/1"
SCOPED_OPEN = "logic.dialogue/2"
ASK = "logic.dialogue.ask/1"
DEFINE = "logic.dialogue.define/1"
ASK_DEFINED = "logic.dialogue.ask-defined/1"
ASK_INDEXED = "logic.dialogue.ask-indexed/1"
SUPPLY = "logic.dialogue.supply/1"
SUPPLY_DELTA = "logic.dialogue.supply/2"
REVISE = "logic.dialogue.revise/1"
REVISION_FIELD = "x-awlp-revision"
COMPACT_TURN_FIELD = "x-awlp-compact-turns"
COMPACT_OPEN_FIELD = "x-awlp-compact-open"
DEFINITIONS_FIELD = "x-awlp-definitions"
INDEXED_DEFINITIONS_FIELD = "x-awlp-indexed-definitions"
DEFINITION_REF = "x-awlp-definition-ref"
DEFINITION_CALL = "$def"
BINDINGS_DELTA = "bindings-delta"
SESSION = "x-awlp-session"
DOMAIN_NAMES = "x-awlp-domain-names"
MAX_TURNS = 128
ID_MASK = 2**32 - 1
MAX_TURN_OFFSET = 255
LiteralKey = tuple[bool, Atom]


def _message(ident: int, kind: str, **fields: object) -> Message:
    return {"version": 1, "id": ident, "kind": kind, "fields": fields}


def _new_id(used: set[int], *, compact_session: int | None = None) -> int:
    ident = secrets.randbits(32)
    while ident in used or (compact_session is not None and ((ident - compact_session) & ID_MASK) <= MAX_TURN_OFFSET):
        ident = secrets.randbits(32)
    return ident


@dataclass(frozen=True)
class _DomainScope:
    names: tuple[str, ...]
    fingerprint: str

    @classmethod
    def from_fields(cls, fields: dict) -> "_DomainScope":
        names = fields.get(DOMAIN_NAMES)
        fingerprint = fields.get(DOMAIN_FIELD)
        if (not isinstance(names, list) or not names or
                not all(isinstance(name, str) and name.isidentifier() for name in names)
                or sorted(set(names)) != names
                or not isinstance(fingerprint, str) or not ID_PATTERN.fullmatch(fingerprint)):
            raise ValueError("invalid-dialogue-domain")
        return cls(tuple(names), fingerprint)

    def fields(self) -> dict:
        return {DOMAIN_NAMES: list(self.names), DOMAIN_FIELD: self.fingerprint}

    def matches(self, domains: dict) -> bool:
        return all(name in domains for name in self.names) and self.fingerprint == fingerprint_domains({
            name: domains[name] for name in self.names
        })


def _check_definition_domains(definitions: list[dict], scope: _DomainScope | None) -> None:
    domains = referenced_domains({"ask": [], "define": definitions})
    if not domains <= set(scope.names if scope else ()):
        raise ValueError("domain-not-negotiated")


def _definition_digest(definitions: list[dict], lexicon: Lexicon, scope: _DomainScope | None) -> str:
    data = [lexicon.fingerprint, scope.fingerprint if scope else None, codec.canonical(definitions)]
    return sha256(b"awlp/dialogue-definitions/1\0" + msgspec.msgpack.encode(data)).hexdigest()[:32]


def _map_formula(form: object, atom: Callable[[list], list], depth: int = 0) -> object:
    if not isinstance(form, list) or not form:
        return form
    if depth > 24:
        raise ValueError("value nesting exceeds limit")
    head, *tail = form
    if head in ("and", "or", "not", "implies", "iff"):
        return [head, *(_map_formula(child, atom, depth + 1) for child in tail)]
    if head == OPEN_EXISTS and len(tail) == 3:
        variable, guard, body = tail
        return [head, variable, _map_formula(guard, atom, depth + 1), _map_formula(body, atom, depth + 1)]
    if head in QUANTIFIERS and tail:
        return [*form[:-1], _map_formula(tail[-1], atom, depth + 1)]
    return atom(form)


def index_calls(form: object, names: tuple[str, ...]) -> object:
    """Number only predicate calls, keeping constants, binders and arithmetic intact."""
    slots = {name: slot for slot, name in enumerate(names)}

    def index(atom: list) -> list:
        slot = slots.get(atom[0]) if isinstance(atom[0], str) else None
        return atom if slot is None else [DEFINITION_CALL, slot, *atom[1:]]

    return _map_formula(form, index)


def expand_calls(form: object, names: tuple[str, ...]) -> object:
    """Recover the original predicate names under the confirmed catalog."""
    def expand(atom: list) -> list:
        if atom[0] != DEFINITION_CALL:
            return atom
        if len(atom) < 2 or type(atom[1]) is not int or not 0 <= atom[1] < len(names):
            raise ValueError("invalid-definition-slot")
        return [names[atom[1]], *atom[2:]]

    return _map_formula(form, expand)


def needed_atoms(reply: Message) -> set[tuple]:
    """Read missing atoms from a closed formula or a set of binding rows."""
    result = reply["fields"].get("value", {})
    if not isinstance(result, dict):
        raise ValueError("invalid dialogue result")
    rows = result.get("rows", [result])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("invalid dialogue bindings")
    needed = set()
    for row in rows:
        atoms = row.get("need", [])
        if not isinstance(atoms, list):
            raise ValueError("invalid missing premises")
        for atom in atoms:
            if (not isinstance(atom, list) or not atom or not isinstance(atom[0], str)
                    or not all(type(item) in (str, int) for item in atom)):
                raise ValueError("invalid missing premise")
            needed.add(tuple(atom))
    return needed


def _literal_key(literal: object) -> LiteralKey:
    negated = isinstance(literal, list) and len(literal) == 2 and literal[0] == "not"
    atom = literal[1] if negated else literal
    if (not isinstance(atom, list) or not atom or not isinstance(atom[0], str)
            or not all(type(item) in (str, int) for item in atom)):
        raise ValueError("invalid premise literal")
    return negated, tuple(atom)


def _revision_keys(value: dict) -> tuple[set[LiteralKey], set[LiteralKey]]:
    if (not isinstance(value, dict) or set(value) != {"remove", "add"}
            or not isinstance(value["remove"], list) or not 1 <= len(value["remove"]) <= 128
            or not isinstance(value["add"], list) or len(value["add"]) > 128):
        raise ValueError("revision expects nonempty remove and an add list")
    removed = {_literal_key(item) for item in value["remove"]}
    added = {_literal_key(item) for item in value["add"]}
    if (len(removed) != len(value["remove"]) or len(added) != len(value["add"])
            or any((not negated, atom) not in removed or (negated, atom) in removed
                   for negated, atom in added)):
        raise ValueError("revision additions must reverse a removed literal once")
    return removed, added


def apply_binding_delta(base: Message, update: Message) -> Message:
    """Expand an acoustic table update against its explicitly referenced reply."""
    before, fields = base["fields"], update["fields"]
    value = fields.get("value")
    if (base["kind"] != "ack" or before.get("state") != "bindings"
            or update["kind"] != "ack" or fields.get("state") != BINDINGS_DELTA
            or not codec.natural(fields.get(SESSION)) or not codec.natural(before.get(SESSION))
            or before[SESSION] != fields[SESSION]
            or not isinstance(value, dict) or set(value) != {"base", "rows", "crc32"}
            or not codec.natural(value["base"]) or value["base"] != base["id"]):
        raise ValueError("unmatched binding delta")
    previous = before.get("value")
    previous = previous.get("rows") if isinstance(previous, dict) else None
    if not isinstance(previous, list) or not isinstance(value["rows"], list):
        raise ValueError("invalid binding delta table")
    rows = list(previous)
    last = -1
    for change in value["rows"]:
        if not isinstance(change, list) or len(change) != 2:
            raise ValueError("invalid binding delta row")
        index, row = change
        if (type(index) is not int or not last < index < len(rows)
                or not isinstance(row, dict) or row.get("state") not in ("true", "false", "both", "unknown")
                or "bind" in row):
            raise ValueError("invalid binding delta row")
        if not isinstance(rows[index], dict) or not isinstance(rows[index].get("bind"), dict):
            raise ValueError("invalid binding delta base row")
        rows[index] = {"bind": rows[index]["bind"], **row}
        last = index
    expanded = {**update, "fields": {**fields, "state": "bindings", "value": {"rows": rows}}}
    canonical = codec.encode(expanded)
    if canonical[-4:].hex() != value["crc32"]:
        raise ValueError("binding delta CRC mismatch")
    return codec.decode(canonical)


def _binding_delta(base: Message, full: Message) -> Message | None:
    before, fields = base["fields"], full["fields"]
    if before.get("state") != "bindings" or fields.get("state") != "bindings":
        return None
    old, new = (data["value"]["rows"] for data in (before, fields))
    if len(old) != len(new):
        return None
    changes = []
    for index, (previous, current) in enumerate(zip(old, new, strict=True)):
        if previous["bind"] != current["bind"]:
            return None
        if previous != current:
            changes.append([index, {key: value for key, value in current.items() if key != "bind"}])
    complete = codec.encode(full)
    value = {"base": base["id"], "rows": changes, "crc32": complete[-4:].hex()}
    update = {**full, "fields": {**fields, "state": BINDINGS_DELTA, "value": value}}
    if len(codec.encode(update)) >= len(complete):
        return None
    try:
        return update if codec.encode(apply_binding_delta(base, update)) == complete else None
    except ValueError:
        return None


class Responder:
    """Receive one conversation, caching exact retries for the life of the process."""

    def __init__(self, knowledge: Language, *, askable: frozenset[Atom] | None = None) -> None:
        self.knowledge = knowledge
        self._askable = askable
        self.session: int | None = None
        self.closed = False
        self._last: Message | None = None
        self._question: dict | None = None
        self._scope: _DomainScope | None = None
        self._revision = False
        self._definitions_enabled = False
        self._indexed_definitions = False
        self._definitions: tuple[int, list[dict]] | None = None
        self.compact_turns = False
        self.compact_open = False
        self._exchanges: dict[int, tuple[bytes, bytes]] = {}
        self._reply_ids: set[int] = set()

    def receive(self, message: Message) -> Message:
        frame = codec.encode(message)
        ident = message["id"]
        if entry := self._exchanges.get(ident):
            if frame != entry[0]:
                return self._error(ident, "id-conflict")
            if message["kind"] != "close" and self._scope and not self._scope.matches(self.knowledge.domains):
                return self._error(ident, "domain-mismatch")
            return codec.decode(entry[1])
        if ident in self._reply_ids:
            return self._error(ident, "id-conflict")
        if len(self._exchanges) >= MAX_TURNS:
            return self._error(ident, "dialogue-limit")
        fields = message["fields"]
        if message["kind"] == "hello":
            return self._open(message, frame)
        if self.session is None:
            return self._error(ident, "dialogue-not-open")
        if type(fields.get(SESSION)) is not int or fields[SESSION] != self.session:
            return self._error(ident, "wrong-dialogue")
        if self.closed:
            return self._error(ident, "dialogue-closed")
        assert self._last is not None
        if fields.get("context") != self._last["id"]:
            return self._error(ident, "stale-context")
        if message["kind"] == "close":
            reply = self._ack(ident, "closed")
            self.closed = True
            return self._remember(frame, reply)
        if message["kind"] != "request":
            return self._error(ident, "unsupported-dialogue-message")
        if self._scope and not self._scope.matches(self.knowledge.domains):
            return self._error(ident, "domain-mismatch")
        action, value = fields.get("action"), fields.get("value")
        if action == DEFINE:
            return self._define(ident, value, frame)
        if action in (ASK, ASK_DEFINED, ASK_INDEXED):
            if not isinstance(value, dict):
                return self._error(ident, "invalid-logic-question")
            query = value
            if action in (ASK_DEFINED, ASK_INDEXED):
                if not self._definitions_enabled:
                    return self._error(ident, "definitions-not-negotiated")
                reference = fields.get(DEFINITION_REF)
                if self._definitions is None or not codec.natural(reference) or reference != self._definitions[0]:
                    return self._error(ident, "definition-reference-mismatch")
                if "define" in value:
                    return self._error(ident, "invalid-logic-question")
                query = {**value, "define": self._definitions[1]}
                if action == ASK_INDEXED:
                    if not self._indexed_definitions:
                        return self._error(ident, "indexed-definitions-not-negotiated")
                    try:
                        names = tuple(item["name"] for item in self._definitions[1])
                        query["ask"] = expand_calls(value.get("ask"), names)
                    except ValueError as exc:
                        return self._error(ident, str(exc))
        elif action in (SUPPLY, SUPPLY_DELTA):
            query = self._follow_up(value)
            if query is None:
                return self._error(ident, "unrequested-premise")
        elif action == REVISE:
            if not self._revision:
                return self._error(ident, "revision-not-negotiated")
            try:
                query = self._revise(value)
            except ValueError as exc:
                return self._error(ident, str(exc))
        else:
            return self._error(ident, "unsupported-dialogue-action")
        if self._scope:
            try:
                used = referenced_domains(query)
            except ValueError as exc:
                return self._error(ident, str(exc))
            if not used <= set(self._scope.names):
                return self._error(ident, "domain-not-negotiated")
        reply = answer(_message(ident, "request", action=ACTION, value=query), self.knowledge, askable=self._askable)
        if reply["kind"] == "error":
            return self._error(ident, reply["fields"]["detail"])
        reply["id"] = self._reply_id(ident)
        reply["fields"][SESSION] = self.session
        try:
            update = _binding_delta(self._last, reply) if action == SUPPLY_DELTA else None
            saved = self._remember(frame, update or reply, full=reply)
        except ValueError:
            return self._error(ident, "result-too-large")
        self._question = codec.canonical(query)
        return saved

    def _open(self, message: Message, frame: bytes) -> Message:
        ident, fields = message["id"], message["fields"]
        if self.session is not None:
            return self._error(ident, "dialogue-already-open")
        action = fields.get("action")
        versions = {OPEN: 1, SCOPED_OPEN: 2}
        if action not in versions or versions[action] not in fields["versions"]:
            return self._error(ident, "unsupported-dialogue-version")
        if not self.knowledge.lexicon or FIELD not in fields:
            return self._error(ident, "lexicon-required")
        fingerprint = self.knowledge.lexicon.fingerprint
        if fields[FIELD] != fingerprint:
            return self._error(ident, "lexicon-mismatch")
        confirmation = {FIELD: fingerprint}
        definitions = fields.get(DEFINITIONS_FIELD)
        if DEFINITIONS_FIELD in fields:
            if type(definitions) is not int or definitions != 1:
                return self._error(ident, "invalid-definitions-capability")
            confirmation[DEFINITIONS_FIELD] = 1
        indexed = fields.get(INDEXED_DEFINITIONS_FIELD)
        if INDEXED_DEFINITIONS_FIELD in fields:
            if type(indexed) is not int or indexed != 1 or definitions != 1:
                return self._error(ident, "invalid-indexed-definitions-capability")
            confirmation[INDEXED_DEFINITIONS_FIELD] = 1
        compact_open = fields.get(COMPACT_OPEN_FIELD)
        if COMPACT_OPEN_FIELD in fields:
            if type(compact_open) is not int or compact_open != 1:
                return self._error(ident, "invalid-compact-open-capability")
            confirmation[COMPACT_OPEN_FIELD] = compact_open
        compact = fields.get(COMPACT_TURN_FIELD)
        if COMPACT_TURN_FIELD in fields:
            if type(compact) is not int or compact != 1:
                return self._error(ident, "invalid-compact-turn-capability")
            confirmation[COMPACT_TURN_FIELD] = compact
        revision = fields.get(REVISION_FIELD)
        if REVISION_FIELD in fields:
            if type(revision) is not int or revision != 1:
                return self._error(ident, "invalid-revision-capability")
            confirmation[REVISION_FIELD] = revision
        if action == SCOPED_OPEN:
            try:
                scope = _DomainScope.from_fields(fields)
            except ValueError as exc:
                return self._error(ident, str(exc))
            if not scope.matches(self.knowledge.domains):
                return self._error(ident, "domain-mismatch")
            self._scope = scope
            confirmation.update(scope.fields())
        elif DOMAIN_NAMES in fields or DOMAIN_FIELD in fields:
            return self._error(ident, "unsupported-dialogue-version")
        self.session = ident
        self._revision = revision == 1
        self._definitions_enabled = definitions == 1
        self._indexed_definitions = indexed == 1
        self.compact_turns = compact == 1
        self.compact_open = compact_open == 1
        return self._remember(frame, self._ack(ident, "ready", **confirmation))

    def _define(self, ident: int, value: object, frame: bytes) -> Message:
        if not self._definitions_enabled:
            return self._error(ident, "definitions-not-negotiated")
        lexicon = self.knowledge.lexicon
        if lexicon is None:
            return self._error(ident, "lexicon-required")
        if not isinstance(value, list):
            return self._error(ident, "invalid definition list")
        try:
            definitions = codec.canonical(value)
            _check_definition_domains(definitions, self._scope)
            self.knowledge.validate_definitions(definitions)
        except ValueError as exc:
            return self._error(ident, str(exc))
        reply = self._remember(frame, self._ack(
            ident, "defined", value=_definition_digest(definitions, lexicon, self._scope)))
        self._definitions = reply["id"], definitions
        self._question = None
        return reply

    def _follow_up(self, premises: object) -> dict | None:
        if self._question is None or not isinstance(premises, list) or not 1 <= len(premises) <= 128:
            return None
        assert self._last is not None
        needed = needed_atoms(self._last)
        for literal in premises:
            try:
                _, atom = _literal_key(literal)
            except ValueError:
                return None
            if atom not in needed:
                return None
        return {**self._question, "with": [*self._question.get("with", []), *premises]}

    def _revise(self, value: dict) -> dict:
        removed, added = _revision_keys(value)
        active = [] if self._question is None else self._question.get("with", [])
        keys = [_literal_key(literal) for literal in active]
        if self._question is None or not removed <= set(keys):
            raise ValueError("premise-not-active")
        retained = [literal for literal, key in zip(active, keys, strict=True) if key not in removed]
        if added & set(keys):
            raise ValueError("replacement-already-active")
        return {**self._question, "with": [*retained, *value["add"]]}

    def _id(self, incoming: int) -> int:
        return _new_id(self._reply_ids | self._exchanges.keys() | {incoming},
                       compact_session=self.session if self.compact_turns else None)

    def _reply_id(self, incoming: int) -> int:
        if self.compact_turns and self.session is not None:
            offset = (incoming - self.session) & ID_MASK
            adjacent = (incoming + 1) & ID_MASK
            if (offset < MAX_TURN_OFFSET and offset % 2 == 0
                    and adjacent not in self._reply_ids and adjacent not in self._exchanges):
                return adjacent
        return self._id(incoming)

    def _remember(self, incoming: bytes, reply: Message, *, full: Message | None = None) -> Message:
        wire = codec.encode(reply)
        latest = codec.decode(wire if full is None else codec.encode(full))
        self._exchanges[reply["fields"]["context"]] = (incoming, wire)
        self._reply_ids.add(reply["id"])
        self._last = latest
        return reply

    def _ack(self, incoming: int, state: str, **fields: object) -> Message:
        return _message(self._reply_id(incoming), "ack", context=incoming, state=state,
                        **{SESSION: self.session}, **fields)

    def _error(self, incoming: int, detail: str) -> Message:
        fields = {} if self.session is None else {SESSION: self.session}
        return _message(self._id(incoming), "error", context=incoming, detail=detail, **fields)


class Initiator:
    """Track a single outstanding turn and match the reply to that turn."""

    def __init__(self, lexicon: Lexicon, name: str, *, domains: dict | None = None,
                 revision: bool = False, compact_turns: bool = False, compact_open: bool = False,
                 definitions: bool = False, indexed_definitions: bool = False) -> None:
        self.lexicon = lexicon
        self.name = name
        self.session: int | None = None
        self.closed = False
        self._request_revision = revision
        self.can_revise = False
        self._offer_definitions = definitions or indexed_definitions
        self._offer_indexed = indexed_definitions
        self.can_define = False
        self.can_index_definitions = False
        self._definition_ref: int | None = None
        self._definition_names: tuple[str, ...] = ()
        self._offer_compact = compact_turns
        self.compact_turns = False
        self.compact_open = compact_open
        self._next_offset = 2
        self._seen: set[int] = set()
        self._pending: Message | None = None
        self._last: Message | None = None
        self._scope = None
        if domains is not None:
            domains = Language({"domains": domains}).domains
            if not domains:
                raise ValueError("scoped dialogue requires at least one named domain")
            self._scope = _DomainScope(tuple(sorted(domains)), fingerprint_domains(domains))

    def hello(self) -> Message:
        if self.session is not None or self._pending is not None:
            raise ValueError("already opening or using a dialogue")
        common = {FIELD: self.lexicon.fingerprint}
        if self.compact_open:
            common[COMPACT_OPEN_FIELD] = 1
        if self._offer_compact:
            common[COMPACT_TURN_FIELD] = 1
        if self._request_revision:
            common[REVISION_FIELD] = 1
        if self._offer_definitions:
            common[DEFINITIONS_FIELD] = 1
        if self._offer_indexed:
            common[INDEXED_DEFINITIONS_FIELD] = 1
        if self._scope:
            return self._send("hello", sender=self.name, versions=[2], action=SCOPED_OPEN,
                              **common, **self._scope.fields())
        return self._send("hello", sender=self.name, versions=[1], action=OPEN, **common)

    def ask(self, value: dict) -> Message:
        if self._scope and not referenced_domains(value) <= set(self._scope.names):
            raise ValueError("domain-not-negotiated")
        return self._turn("request", action=ASK, value=value)

    def define(self, definitions: list[dict]) -> Message:
        """Propose one ordered catalog to replace the currently active definitions."""
        if not self.can_define:
            raise ValueError("definitions-not-negotiated")
        if (not isinstance(definitions, list) or not definitions
                or any(not isinstance(item, dict) or not isinstance(item.get("name"), str) for item in definitions)):
            raise ValueError("invalid definition list")
        _check_definition_domains(definitions, self._scope)
        return self._turn("request", action=DEFINE, value=definitions)

    def ask_defined(self, value: dict) -> Message:
        """Use the exact declaration confirmed by this peer in the current session."""
        if self._definition_ref is None:
            raise ValueError("no confirmed dialogue definitions")
        if not isinstance(value, dict) or "define" in value:
            raise ValueError("invalid-logic-question")
        if self._scope and not referenced_domains(value) <= set(self._scope.names):
            raise ValueError("domain-not-negotiated")
        action = ASK_DEFINED
        if self.can_index_definitions:
            formula = index_calls(value.get("ask"), self._definition_names)
            if formula != value.get("ask"):
                action, value = ASK_INDEXED, {**value, "ask": formula}
        return self._turn("request", action=action, value=value, **{DEFINITION_REF: self._definition_ref})

    def supply(self, premises: list, *, delta: bool = False) -> Message:
        return self._turn("request", action=SUPPLY_DELTA if delta else SUPPLY, value=premises)

    def revise(self, remove: list, *, add: list | None = None) -> Message:
        """Retract exact temporary literals or atomically reverse their polarity."""
        if not self.can_revise:
            raise ValueError("revision-not-negotiated")
        value = {"remove": remove, "add": [] if add is None else add}
        _revision_keys(value)
        return self._turn("request", action=REVISE, value=value)

    def close(self) -> Message:
        return self._turn("close")

    def _turn(self, kind: str, **fields: object) -> Message:
        if self.session is None or self.closed or self._pending is not None:
            raise ValueError("no open dialogue ready for a turn")
        assert self._last is not None
        return self._send(kind, context=self._last["id"], **{SESSION: self.session}, **fields)

    def _send(self, kind: str, **fields: object) -> Message:
        ident = self._next_id()
        msg = _message(ident, kind, **fields)
        self._pending = codec.decode(codec.encode(msg))
        self._seen.add(msg["id"])
        return msg

    def _next_id(self) -> int:
        if self.compact_turns and self.session is not None:
            while self._next_offset < MAX_TURN_OFFSET:
                ident = (self.session + self._next_offset) & ID_MASK
                self._next_offset += 2
                if ident not in self._seen:
                    return ident
            return _new_id(self._seen, compact_session=self.session)
        return _new_id(self._seen)

    def receive(self, reply: Message) -> Message:
        codec.encode(reply)
        pending, fields = self._pending, reply["fields"]
        if (pending is None or reply["kind"] not in ("ack", "error")
                or fields.get("context") != pending["id"] or reply["id"] in self._seen):
            raise ValueError("unmatched dialogue reply")
        if self.session is not None and (
            type(fields.get(SESSION)) is not int or fields[SESSION] != self.session
        ):
            raise ValueError("unexpected dialogue identifier")
        if reply["kind"] == "ack" and fields.get("state") == BINDINGS_DELTA:
            if pending["fields"].get("action") != SUPPLY_DELTA or self._last is None:
                raise ValueError("unexpected binding delta")
            reply = apply_binding_delta(self._last, reply)
            fields = reply["fields"]
        if reply["kind"] == "ack":
            state = fields["state"]
            expected_session = pending["id"] if pending["kind"] == "hello" else self.session
            if type(fields.get(SESSION)) is not int or fields[SESSION] != expected_session:
                raise ValueError("unexpected dialogue identifier")
            if pending["kind"] == "hello":
                if state != "ready" or fields.get(FIELD) != self.lexicon.fingerprint:
                    raise ValueError("unexpected lexicon confirmation")
                if self._scope and _DomainScope.from_fields(fields) != self._scope:
                    raise ValueError("unexpected domain confirmation")
                if COMPACT_OPEN_FIELD in fields and (not self.compact_open
                        or type(fields[COMPACT_OPEN_FIELD]) is not int or fields[COMPACT_OPEN_FIELD] != 1):
                    raise ValueError("invalid compact-open confirmation")
                if COMPACT_TURN_FIELD in fields and (not self._offer_compact
                        or type(fields[COMPACT_TURN_FIELD]) is not int or fields[COMPACT_TURN_FIELD] != 1
                        or reply["id"] != ((pending["id"] + 1) & ID_MASK)):
                    raise ValueError("invalid compact-turn confirmation")
                if DEFINITIONS_FIELD in fields and (not self._offer_definitions
                        or type(fields[DEFINITIONS_FIELD]) is not int or fields[DEFINITIONS_FIELD] != 1):
                    raise ValueError("invalid definitions confirmation")
                if INDEXED_DEFINITIONS_FIELD in fields and (not self._offer_indexed or DEFINITIONS_FIELD not in fields
                        or type(fields[INDEXED_DEFINITIONS_FIELD]) is not int or fields[INDEXED_DEFINITIONS_FIELD] != 1):
                    raise ValueError("invalid indexed definitions confirmation")
                if REVISION_FIELD in fields:
                    if (not self._request_revision or type(fields[REVISION_FIELD]) is not int
                            or fields[REVISION_FIELD] != 1):
                        raise ValueError("invalid revision confirmation")
                    self.can_revise = True
                self.compact_turns = COMPACT_TURN_FIELD in fields
                self.can_define = DEFINITIONS_FIELD in fields
                self.can_index_definitions = INDEXED_DEFINITIONS_FIELD in fields
                self.session = expected_session
            elif pending["kind"] == "close":
                if state != "closed":
                    raise ValueError("unexpected close reply")
                self.closed = True
            elif pending["fields"].get("action") == DEFINE:
                expected = _definition_digest(pending["fields"]["value"], self.lexicon, self._scope)
                if state != "defined" or fields.get("value") != expected:
                    raise ValueError("unexpected definition confirmation")
                self._definition_ref = reply["id"]
                self._definition_names = tuple(item["name"] for item in pending["fields"]["value"])
            elif state not in ("true", "false", "unknown", "both", "bindings"):
                raise ValueError("unexpected logic result")
            elif not isinstance(fields.get("value"), dict) or (
                state != "bindings" and fields["value"].get("state") != state
            ) or (state == "bindings" and "rows" not in fields["value"]):
                raise ValueError("invalid logic result")
            else:
                needed_atoms(reply)
            self._last = codec.decode(codec.encode(reply))
        self._seen.add(reply["id"])
        self._pending = None
        return reply


def serve(knowledge: Language, source: TextIO, output: TextIO,
          read: Callable[[Path], Message], write: Callable[[Message, Path], None]) -> None:
    """Read WAV jobs. Exact replies are written only to the requested audio file."""
    peer = Responder(knowledge)
    for line in source:
        try:
            job = json.loads(line)
            if not isinstance(job, dict) or set(job) != {"input", "output"}:
                raise ValueError("expected input and output WAV paths")
            incoming, outgoing = Path(job["input"]), Path(job["output"])
            if incoming.resolve() == outgoing.resolve():
                raise ValueError("input and output WAV paths must differ")
            write(peer.receive(read(incoming)), outgoing)
        except (OSError, ValueError, TypeError, EOFError, wave.Error) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}), file=output, flush=True)
        else:
            print('{"ok":true}', file=output, flush=True)
