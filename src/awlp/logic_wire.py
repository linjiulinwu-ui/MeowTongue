"""Reversible semantic tokens for logic.ask/1 over the compact cat carrier."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
import re
from typing import Any

import msgspec

from . import action_exchange, codec, logic_indexed_wire, logic_packed_question, logic_packed_reply
from .lexicon import FIELD, ID_PATTERN
from .logic import COUNTING, MAX_RESULTS
from .logic_evidence import BINDING_EVIDENCE, PREMISE_PATTERN, STATES
from .logic_evidence import evidence_code as _evidence_code, evidence_name as _evidence_name
from .logic_dialogue import (
    ASK, ASK_DEFINED, ASK_INDEXED, BINDINGS_DELTA, COMPACT_OPEN_FIELD, COMPACT_TURN_FIELD, DEFINE, DEFINITION_REF,
    DEFINITIONS_FIELD, DOMAIN_NAMES, ID_MASK, INDEXED_DEFINITIONS_FIELD, MAX_TURN_OFFSET, OPEN, REVISE, REVISION_FIELD,
    SCOPED_OPEN, SESSION, SUPPLY, SUPPLY_DELTA, _DomainScope,
)
from .logic_exchange import ACTION, DOMAIN_ACTION, DOMAIN_FIELD, LEXICAL_ACTION, fingerprint_domains

COMPACT_READY_TOKEN = 14
FAST_OPEN_TOKEN = 15
FAST_READY_TOKEN = 46
DEFINE_TOKEN, DEFINED_TOKEN, ASK_DEFINED_TOKEN = 47, 48, 49
ASK_INDEXED_TOKEN = 50
OPEN_CAPABILITIES = (REVISION_FIELD, COMPACT_TURN_FIELD, DEFINITIONS_FIELD, INDEXED_DEFINITIONS_FIELD)
TURN_OFFSET_TOKEN = 16
TURN_ADJACENT_TOKEN = 32
TURN_TYPES = (2, 3, 4, 5, 6, 9, 10, 11, DEFINE_TOKEN, DEFINED_TOKEN, ASK_DEFINED_TOKEN, ASK_INDEXED_TOKEN)
REFERENCED_QUERY_TOKENS = (ASK_DEFINED_TOKEN, ASK_INDEXED_TOKEN)

OPERATORS = (
    "and", "or", "not", "implies", "iff", "forall", "exists",
    "eq", "lt", "le", "gt", "ge", "add", "sub", "mul",
)
TOKENS = {name: index for index, name in enumerate(OPERATORS)}
ACTION_MARKER = -4
DOMAIN_MARKER = -5
BINDINGS_MARKER = -6
QUESTION_MARKER = -7
DEFINITION_MARKER = -8
SENSE_PATTERN = re.compile(r"(oewn2025:)?oewn-([0-9]{8})-([nvars])")
SENSE_POS = "nvars"
SENSE_EXT = 1
EVIDENCE_FLAG = 1 << 31
WORD_EXT = 2
PREMISE_EXT = 3
PUBLIC_FINGERPRINT_EXT = 4
EVIDENCE_LIST_EXT = 5
COUNT_OPERATOR_EXT = 6
DENSE_INTEGER_EXT = 7
VARIABLE_EXT = 8
PUBLIC_WORDS = (
    "affects", "authorized", "before", "believes", "blocked", "closed", "contains",
    "deliver", "depends_on", "expected", "informed", "located", "oewn_kind_of", "owns",
    "promises", "reachable", "ready", "reports", "sees", "supports", "hub", "lab",
    "east_lab", "junction", "maya", "mei", "sample", "folder", "courier", "review",
    "delivery", "release", "places", "actors", "items", "tasks", "sites",
)
WORD_IDS = {word: ident for ident, word in enumerate(PUBLIC_WORDS)}
# Order is part of the wire format. Each entry occupies one negative fixint.
DENSE_WORDS = (
    "affects", "authorized", "before", "believes", "blocked", "closed", "contains",
    "deliver", "depends_on", "expected", "informed", "located", "oewn_kind_of", "owns",
    "promises", "reachable", "ready", "reports", "sees", "supports", "hub", "lab",
    "room", "rooms", "hour", "quiet", "free", "time", "location", "A", "B", "room.reserve/1",
)
DENSE_IDS = {word: -1 - index for index, word in enumerate(DENSE_WORDS)}
PUBLIC_FINGERPRINTS = (bytes.fromhex("caacca3048ea884dff4054b36fffd64e"),)
PUBLIC_DOMAINS = {
    "actors": ("maya", "mei", "courier"),
    "items": ("sample", "folder"),
    "places": ("hub", "lab", "east_lab", "junction"),
    "tasks": ("review", "delivery", "release"),
}
PUBLIC_DOMAIN_MASKS = {
    mask: bytes.fromhex(fingerprint_domains({
        name: members for index, (name, members) in enumerate(PUBLIC_DOMAINS.items()) if mask & (1 << index)
    }))
    for mask in range(1, 1 << len(PUBLIC_DOMAINS))
}
PUBLIC_DOMAIN_IDS = {fingerprint: mask for mask, fingerprint in PUBLIC_DOMAIN_MASKS.items()}
# V1's variable IDs begin after these 37 words. Appending entries to PUBLIC_WORDS
# for another format must not move the existing IDs here.
PACKED_QUESTION_TABLES = (PUBLIC_WORDS[:37], dict(enumerate(PUBLIC_FINGERPRINTS, 1)), PUBLIC_DOMAIN_MASKS)
MAX_VARIABLE_CODES = 256


def _encode_extensions(value: Any, sense_ids: bool, word_ids: bool, dense_words: bool = False) -> Any:
    if dense_words:
        if isinstance(value, str) and value in DENSE_IDS:
            return DENSE_IDS[value]
        if type(value) is int and -len(DENSE_WORDS) <= value < 0:
            return msgspec.msgpack.Ext(DENSE_INTEGER_EXT, bytes((-value,)))
    if word_ids and isinstance(value, str):
        if value in WORD_IDS:
            return msgspec.msgpack.Ext(WORD_EXT, bytes((WORD_IDS[value],)))
        if (premise := PREMISE_PATTERN.fullmatch(value)) and int(premise[1]) < 128:
            return msgspec.msgpack.Ext(PREMISE_EXT, bytes((int(premise[1]),)))
    if word_ids and isinstance(value, bytes) and value in PUBLIC_FINGERPRINTS:
        return msgspec.msgpack.Ext(PUBLIC_FINGERPRINT_EXT, bytes((PUBLIC_FINGERPRINTS.index(value),)))
    if sense_ids and isinstance(value, str) and (sense := SENSE_PATTERN.fullmatch(value)):
        evidence, digits, pos = sense.groups()
        packed = int(digits) * 8 + SENSE_POS.index(pos)
        if evidence:
            packed |= EVIDENCE_FLAG
        return msgspec.msgpack.Ext(SENSE_EXT, packed.to_bytes(4, "big"))
    if isinstance(value, list):
        if word_ids and len(value) >= 2:
            evidence = [_evidence_code(item) for item in value]
            if all(code is not None for code in evidence):
                return msgspec.msgpack.Ext(EVIDENCE_LIST_EXT, bytes(evidence))
        return [_encode_extensions(item, sense_ids, word_ids, dense_words) for item in value]
    if isinstance(value, dict):
        return {key: _encode_extensions(item, sense_ids, word_ids, dense_words) for key, item in value.items()}
    return value


def _decode_sense(code: int, data: memoryview) -> str:
    if code != SENSE_EXT or len(data) != 4:
        raise ValueError("invalid compact sense extension")
    packed = int.from_bytes(data, "big")
    digits, pos = divmod(packed & (EVIDENCE_FLAG - 1), 8)
    if digits >= 100_000_000 or pos >= len(SENSE_POS):
        raise ValueError("invalid compact sense identifier")
    prefix = "oewn2025:" if packed & EVIDENCE_FLAG else ""
    return f"{prefix}oewn-{digits:08d}-{SENSE_POS[pos]}"


def _decode_extension(code: int, data: memoryview, *, sense_ids: bool, word_ids: bool,
                      dense_words: bool = False, compact_questions: bool = False) -> Any:
    if code == COUNT_OPERATOR_EXT:
        if len(data) != 1 or data[0] >= len(COUNTING):
            raise ValueError("invalid compact count operator")
        return COUNTING[data[0]]
    if sense_ids and code == SENSE_EXT:
        return _decode_sense(code, data)
    if word_ids and len(data) == 1:
        index = data[0]
        if code == WORD_EXT and index < len(PUBLIC_WORDS):
            return PUBLIC_WORDS[index]
        if code == PREMISE_EXT and index < 128:
            return f"premise:{index}"
        if code == PUBLIC_FINGERPRINT_EXT and index < len(PUBLIC_FINGERPRINTS):
            return PUBLIC_FINGERPRINTS[index]
    if word_ids and code == EVIDENCE_LIST_EXT and len(data) >= 2:
        return [_evidence_name(index) for index in data]
    if dense_words and code == DENSE_INTEGER_EXT and len(data) == 1 and 1 <= data[0] <= len(DENSE_WORDS):
        # Keep escaped literal integers distinct from word tokens until the tree is expanded.
        return msgspec.msgpack.Ext(code, bytes(data))
    if compact_questions and code == VARIABLE_EXT and len(data) == 1:
        return _VariableReference(data[0])
    raise ValueError("invalid compact logic extension")


def _decode_dense_words(value: Any) -> Any:
    if type(value) is int and -len(DENSE_WORDS) <= value < 0:
        return DENSE_WORDS[-1 - value]
    if isinstance(value, msgspec.msgpack.Ext):
        return -value.data[0]
    if isinstance(value, list):
        return [_decode_dense_words(item) for item in value]
    if isinstance(value, dict):
        return {key: _decode_dense_words(item) for key, item in value.items()}
    return value


def _encode_tree(value: Any) -> Any:
    if isinstance(value, list):
        children = [_encode_tree(child) for child in value]
        if children and isinstance(children[0], str):
            head = children[0]
            if head in TOKENS:
                children[0] = TOKENS[head]
            elif head in COUNTING:
                children[0] = msgspec.msgpack.Ext(COUNT_OPERATOR_EXT, bytes((COUNTING.index(head),)))
        return children
    return codec.canonical(value)


def _decode_tree(value: Any, depth: int = 0) -> Any:
    if depth > 24:
        raise ValueError("symbolic logic tree exceeds depth limit")
    if isinstance(value, list) and value:
        head, *children = value
        if type(head) is int and 0 <= head < len(OPERATORS):
            head = OPERATORS[head]
        elif isinstance(head, list):
            head = _decode_tree(head, depth + 1)
        return [head, *(_decode_tree(child, depth + 1) for child in children)]
    return value


def _question_values(message: codec.Message) -> list | None:
    fields = message["fields"]
    action = fields.get("action")
    if (message["kind"] != "request" or action not in (ACTION, LEXICAL_ACTION, DOMAIN_ACTION)
            or (action != ACTION) != (FIELD in fields)
            or (action == DOMAIN_ACTION) != (DOMAIN_FIELD in fields)
            or set(fields) - {"action", "context", "value", FIELD, DOMAIN_FIELD}):
        return None
    question = fields.get("value")
    if (not isinstance(question, dict) or "ask" not in question
            or set(question) - {"ask", "bind", "with"}
            or not isinstance(question.get("ask"), list)
            or not isinstance(question.get("bind", {}), dict)
            or not isinstance(question.get("with", []), list)):
        return None
    values = [message["id"], fields.get("context"), _encode_tree(question["ask"])]
    if "bind" in question or "with" in question:
        values.append(codec.canonical(question.get("bind")))
    if "with" in question:
        values.append(_encode_tree(question["with"]))
    if FIELD in fields:
        fingerprint = _fingerprint(fields[FIELD])
        if fingerprint is None:
            return None
        if action == DOMAIN_ACTION:
            domains = _fingerprint(fields[DOMAIN_FIELD])
            if domains is None:
                return None
            return [DOMAIN_MARKER, fingerprint, domains, *values]
        values = [-2, fingerprint, *values]
    return values


@dataclass(frozen=True)
class _VariableReference:
    index: int


def _collect_variables(value: Any, names: set[str]) -> None:
    if isinstance(value, str) and value.startswith("?"):
        names.add(value)
    elif isinstance(value, list):
        for item in value:
            _collect_variables(item, names)
    elif isinstance(value, dict):
        for key, item in value.items():
            _collect_variables(key, names)
            _collect_variables(item, names)


def _index_variables(value: Any, identifiers: dict[str, int]) -> Any:
    if isinstance(value, str) and value in identifiers:
        return msgspec.msgpack.Ext(VARIABLE_EXT, bytes((identifiers[value],)))
    if isinstance(value, list):
        return [_index_variables(item, identifiers) for item in value]
    if isinstance(value, dict):
        return {identifiers.get(key, key): _index_variables(item, identifiers) for key, item in value.items()}
    return value


def _compact_question_values(message: codec.Message) -> list | None:
    native = _question_values(message)
    if native is None:
        return None
    public_domain = None
    if native[0] == DOMAIN_MARKER:
        public_domain = PUBLIC_DOMAIN_IDS.get(native[2])
        if public_domain is not None:
            native[2] = public_domain
    names: set[str] = set()
    _collect_variables(native, names)
    if len(names) > MAX_VARIABLE_CODES or (not names and public_domain is None):
        return None
    ordered = sorted(names)
    table = {name: index for index, name in enumerate(ordered)}
    return [QUESTION_MARKER, ordered, _index_variables(native, table)]


def _answer_values(message: codec.Message) -> list | None:
    fields = message["fields"]
    if message["kind"] != "ack" or set(fields) != {"context", "state", "value"}:
        return None
    state, result = fields["state"], fields["value"]
    if state not in STATES or not isinstance(result, dict):
        return None
    if state == "bindings":
        if set(result) != {"rows"} or not isinstance(result["rows"], list):
            return None
        details = result["rows"]
    else:
        if result.get("state") != state or set(result) - {"state", "support", "refute", "need"}:
            return None
        details = [result.get(key) for key in ("support", "refute", "need")]
        while details and details[-1] is None:
            details.pop()
    return [-1, message["id"], fields["context"], STATES.index(state), codec.canonical(details)]


def _binding_proof(value: Any) -> bytes | list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("invalid binding proof")
    codes = [_evidence_code(item) for item in value]
    return bytes(codes) if all(code is not None for code in codes) else value


def _pack_binding_fields(row: dict) -> tuple[int, list]:
    mask = STATES.index(row["state"])
    evidence = []
    for index, key in enumerate(BINDING_EVIDENCE, 2):
        if key in row:
            mask |= 1 << index
            value = row[key]
            evidence.append(value if key == "need" else _binding_proof(value))
    return mask, evidence


def _binding_values(message: codec.Message) -> list | None:
    fields = message["fields"]
    if (message["kind"] != "ack" or fields.get("state") != "bindings"
            or set(fields) - {"context", "state", "value", SESSION}):
        return None
    result = fields.get("value")
    if not isinstance(result, dict) or set(result) != {"rows"}:
        return None
    rows = result["rows"]
    if not isinstance(rows, list) or len(rows) > MAX_RESULTS:
        return None
    columns = None
    packed_rows = []
    for row in rows:
        if (not isinstance(row, dict) or row.get("state") not in STATES[:4]
                or set(row) - {"bind", "state", *BINDING_EVIDENCE}):
            return None
        binding = row.get("bind")
        if (not isinstance(binding, dict) or not 1 <= len(binding) <= 8
                or any(not isinstance(name, str) or not name.startswith("?") or type(value) not in (str, int)
                       for name, value in binding.items())):
            return None
        if columns is None:
            columns = sorted(binding)
        if binding.keys() != set(columns):
            return None
        try:
            mask, evidence = _pack_binding_fields(row)
        except ValueError:
            return None
        packed_rows.append([mask, *(binding[name] for name in columns), *evidence])
    values = [BINDINGS_MARKER, message["id"], fields["context"], columns or [], packed_rows]
    if SESSION in fields:
        values.append(fields[SESSION])
    return values


def _fingerprint(value: object) -> bytes | None:
    return (bytes.fromhex(value) if isinstance(value, str) and ID_PATTERN.fullmatch(value) else None)


def _scope_values(fields: dict) -> list | None:
    try:
        scope = _DomainScope.from_fields(fields)
    except ValueError:
        return None
    fingerprint = bytes.fromhex(scope.fingerprint)
    return [list(scope.names), PUBLIC_DOMAIN_IDS.get(fingerprint, fingerprint)]


def _delta_values(value: Any) -> list | None:
    if (not isinstance(value, dict) or set(value) != {"base", "rows", "crc32"}
            or not codec.natural(value["base"]) or not isinstance(value["rows"], list)
            or not isinstance(value["crc32"], str) or not re.fullmatch("[0-9a-f]{8}", value["crc32"])):
        return None
    changes = []
    last = -1
    for item in value["rows"]:
        if not isinstance(item, list) or len(item) != 2:
            return None
        index, row = item
        if (type(index) is not int or not last < index < MAX_RESULTS
                or not isinstance(row, dict) or row.get("state") not in STATES[:4]
                or set(row) - {"state", *BINDING_EVIDENCE}):
            return None
        try:
            mask, evidence = _pack_binding_fields(row)
        except ValueError:
            return None
        changes.append([index, mask, *evidence])
        last = index
    return [value["base"], changes, bytes.fromhex(value["crc32"])]


def _dialogue_values(message: codec.Message) -> list | None:
    kind, ident, fields = message["kind"], message["id"], message["fields"]
    context, session = fields.get("context"), fields.get(SESSION)
    if kind == "hello" and fields.get("action") == OPEN and fields.get("versions") == [1]:
        fingerprint = _fingerprint(fields.get(FIELD))
        return [-3, 0, ident, fields["sender"], fingerprint] if fingerprint else None
    if kind == "hello" and fields.get("action") == SCOPED_OPEN and fields.get("versions") == [2]:
        fingerprint = _fingerprint(fields.get(FIELD))
        scope = _scope_values(fields)
        return [-3, 7, ident, fields["sender"], fingerprint, *scope] if fingerprint and scope else None
    if not codec.natural(session) or not codec.natural(context):
        return None
    header = [session, ident, context]
    if kind == "ack" and fields["state"] == "ready":
        fingerprint = _fingerprint(fields.get(FIELD))
        revision = type(fields.get(REVISION_FIELD)) is int and fields[REVISION_FIELD] == 1
        compact = type(fields.get(COMPACT_TURN_FIELD)) is int and fields[COMPACT_TURN_FIELD] == 1
        if compact:
            scope = _scope_values(fields) if DOMAIN_FIELD in fields else []
            return ([-3, COMPACT_READY_TOKEN, session, int(revision), fingerprint, *scope]
                    if fingerprint and scope is not None else None)
        if DOMAIN_FIELD in fields:
            scope = _scope_values(fields)
            return [-3, 13 if revision else 8, *header, fingerprint, *scope] if fingerprint and scope else None
        return [-3, 12 if revision else 1, *header, fingerprint] if fingerprint else None
    if kind == "request" and fields.get("action") == DEFINE:
        declarations = _encode_declarations(fields.get("value"))
        return [-3, DEFINE_TOKEN, *header, declarations] if declarations is not None else None
    if kind == "ack" and fields["state"] == "defined":
        digest = _fingerprint(fields.get("value"))
        return [-3, DEFINED_TOKEN, *header, digest] if digest is not None else None
    if kind == "request" and fields.get("action") in (ASK, ASK_DEFINED, ASK_INDEXED) and "value" in fields:
        base = {**message, "fields": {"action": ACTION, "context": context, "value": fields["value"]}}
        question = _question_values(base)
        if question is None:
            return None
        if fields["action"] == ASK:
            return [-3, 2, *header, *question[2:]]
        reference = fields.get(DEFINITION_REF)
        if not codec.natural(reference):
            return None
        token = ASK_INDEXED_TOKEN if fields["action"] == ASK_INDEXED else ASK_DEFINED_TOKEN
        return [-3, token, *header, None if reference == context else reference, question[2:]]
    if kind == "request" and fields.get("action") in (SUPPLY, SUPPLY_DELTA) and isinstance(fields.get("value"), list):
        token = 3 if fields["action"] == SUPPLY else 9
        return [-3, token, *header, _encode_tree(fields["value"])]
    if kind == "request" and fields.get("action") == REVISE:
        value = fields.get("value")
        if isinstance(value, dict) and set(value) == {"remove", "add"}:
            return [-3, 11, *header, _encode_tree(value["remove"]), _encode_tree(value["add"])]
    if kind == "ack" and fields["state"] == BINDINGS_DELTA:
        delta = _delta_values(fields.get("value"))
        return [-3, 10, *header, *delta] if delta is not None else None
    if kind == "ack" and (reply := _answer_values({**message, "fields": {
        key: value for key, value in fields.items() if key != SESSION
    }})):
        return [-3, 4, *header, *reply[3:]]
    if kind == "close":
        return [-3, 5, *header]
    if kind == "ack" and fields["state"] == "closed":
        return [-3, 6, *header]
    return None


def _relative_turn(values: list) -> list | None:
    if values[0] != -3 or values[1] not in TURN_TYPES:
        return None
    _, kind, session, ident, context, *body = values
    offset, anchor = (ident - session) & ID_MASK, (context - session) & ID_MASK
    if not (1 <= offset <= MAX_TURN_OFFSET and anchor < offset):
        return None
    if kind in REFERENCED_QUERY_TOKENS and body[0] is not None:
        reference_offset = (body[0] - session) & ID_MASK
        if reference_offset >= offset:
            return None
        body[0] = reference_offset
    if anchor == offset - 1:
        return [-3, TURN_ADJACENT_TOKEN + kind, session, offset, *body]
    return [-3, TURN_OFFSET_TOKEN + kind, session, offset, anchor, *body]


def _encode_declarations(definitions: Any) -> list | None:
    if not isinstance(definitions, list):
        return None
    declarations = []
    for item in definitions:
        if (not isinstance(item, dict) or set(item) != {"name", "params", "body"}
                or not isinstance(item["name"], str) or not isinstance(item["params"], list)
                or not isinstance(item["body"], list)):
            return None
        declarations.append([item["name"], codec.canonical(item["params"]), _encode_tree(item["body"])])
    return declarations


def _definition_values(message: codec.Message, *, compact_turns: bool) -> list | None:
    fields = message["fields"]
    value = fields.get("value")
    if (message["kind"] != "request" or fields.get("action") not in (ACTION, LEXICAL_ACTION, DOMAIN_ACTION, ASK)
            or not isinstance(value, dict) or not isinstance(definitions := value.get("define"), list)):
        return None
    base = {**message, "fields": {**fields, "value": {key: part for key, part in value.items() if key != "define"}}}
    question = _question_values(base) or _dialogue_values(base)
    if question is None:
        return None
    if compact_turns:
        question = _relative_turn(question)
        if question is None:
            return None
    declarations = _encode_declarations(definitions)
    return [DEFINITION_MARKER, question, declarations] if declarations is not None else None


def _public_names(mask: int) -> list[str]:
    if mask not in PUBLIC_DOMAIN_MASKS:
        raise ValueError("invalid public opening domain code")
    return [name for index, name in enumerate(PUBLIC_DOMAINS) if mask & (1 << index)]


def _fast_handshake_values(message: codec.Message) -> list | None:
    kind, ident, fields = message["kind"], message["id"], message["fields"]
    if fields.get(COMPACT_OPEN_FIELD) != 1:
        return None
    fingerprint = _fingerprint(fields.get(FIELD))
    if fingerprint is None:
        return None
    if fingerprint in PUBLIC_FINGERPRINTS:
        fingerprint = PUBLIC_FINGERPRINTS.index(fingerprint)
    flags = sum(1 << bit for bit, field in enumerate(OPEN_CAPABILITIES) if fields.get(field) == 1)
    scope = []
    if DOMAIN_FIELD in fields:
        scope_values = _scope_values(fields)
        if not scope_values:
            return None
        names, fingerprint_code = scope_values
        scope = [fingerprint_code if type(fingerprint_code) is int and names == _public_names(fingerprint_code)
                 else scope_values]
    if kind == "hello" and fields.get("action") in (OPEN, SCOPED_OPEN):
        return [-3, FAST_OPEN_TOKEN, ident, flags, fields["sender"], fingerprint, *scope]
    if kind == "ack" and fields["state"] == "ready" and codec.natural(session := fields.get(SESSION)):
        reply = None if ident == ((session + 1) & ID_MASK) else ident
        return [-3, FAST_READY_TOKEN, session, flags, reply, fingerprint, *scope]
    return None


def _action_values(message: codec.Message) -> list | None:
    fields = message["fields"]
    if fields.get("action") != action_exchange.ACTION:
        return None
    try:
        name, args, when = action_exchange.parse_request(message)
    except ValueError:
        return None
    fingerprint = _fingerprint(fields.get(FIELD))
    if FIELD in fields and fingerprint is None:
        return None
    values = [ACTION_MARKER, message["id"], name, codec.canonical(args),
              None if when is None else _encode_tree(when), fields.get("context"), fingerprint]
    while values[-1] is None:
        values.pop()
    return values


def _verified_binary(body: bytes | None, frame: bytes, unpack: Callable[[bytes], codec.Message]) -> bytes | None:
    if body is None or len(body) + 4 > codec.LIMIT:
        return None
    try:
        restored = codec.encode(unpack(body))
    except ValueError:
        return None
    return body + frame[-4:] if restored == frame else None


def encode(message: codec.Message, canonical_frame: bytes, *, sense_ids: bool = False,
           word_ids: bool = False, dense_words: bool = False, compact_bindings: bool = False,
           compact_questions: bool = False, compact_turns: bool = False, compact_open: bool = False,
           packed_questions: bool = False, packed_replies: bool = False) -> bytes | None:
    """Return native logic bytes when the canonical message can be recovered exactly."""
    if packed_replies:
        words = PACKED_QUESTION_TABLES[0]
        body = logic_packed_reply.pack(message, words, compact_turns=compact_turns)
        return _verified_binary(body, canonical_frame, partial(logic_packed_reply.unpack, words=words))
    if packed_questions:
        body = logic_packed_question.pack(message, *PACKED_QUESTION_TABLES)
        words, lexicons, domains = PACKED_QUESTION_TABLES
        return _verified_binary(body, canonical_frame, partial(logic_packed_question.unpack, words=words,
                                                               lexicons=lexicons, domains=domains))
    if compact_turns and dense_words and not (compact_open or compact_questions or compact_bindings):
        body = logic_indexed_wire.pack(message, PUBLIC_WORDS)
        packed = _verified_binary(body, canonical_frame, partial(logic_indexed_wire.unpack, words=PUBLIC_WORDS))
        if packed is not None:
            return packed
    if compact_open:
        values = _fast_handshake_values(message)
    elif compact_questions:
        values = _compact_question_values(message)
    elif compact_bindings:
        values = _binding_values(message)
    else:
        values = _definition_values(message, compact_turns=compact_turns)
        if values is None:
            values = _question_values(message) if message["kind"] == "request" else _answer_values(message)
        if values is None:
            values = _dialogue_values(message)
        if values is None:
            values = _action_values(message)
    if compact_turns and not compact_open and values is not None and values[0] != DEFINITION_MARKER:
        values = _relative_turn(values)
    if values is None:
        return None
    dense_words = dense_words or compact_bindings or compact_questions
    word_ids |= dense_words
    if word_ids and values[0] == -3 and values[1] in (1, 8, 12, 13) and values[2] == values[4]:
        values[4] = None
    if dense_words:
        # The first value is a message ID or an envelope marker, never a word token.
        values = [values[0], *_encode_extensions(values[1:], sense_ids, word_ids, dense_words=True)]
    elif sense_ids or word_ids:
        values = _encode_extensions(values, sense_ids, word_ids)
    payload = msgspec.msgpack.encode(values) + canonical_frame[-4:]
    # Only use the profile for an exactly reversible message, including extensions
    # of the syntax that the reasoning engine may reject separately.
    try:
        recovered = decode(payload, sense_ids=sense_ids, word_ids=word_ids, dense_words=dense_words,
                           compact_bindings=compact_bindings, compact_questions=compact_questions)
    except ValueError:
        return None
    return payload if codec.encode(recovered) == canonical_frame else None


def _decode_question(values: list) -> codec.Message:
    ident, context, formula, *options = values
    if not isinstance(formula, list):
        raise ValueError("invalid symbolic logic formula")
    question = {"ask": _decode_tree(formula)}
    if options and options[0] is not None:
        if not isinstance(options[0], dict):
            raise ValueError("invalid symbolic logic bindings")
        question["bind"] = options[0]
    if len(options) == 2:
        if not isinstance(options[1], list):
            raise ValueError("invalid symbolic logic premises")
        question["with"] = _decode_tree(options[1])
    fields = {"action": ACTION, "value": question}
    if context is not None:
        fields["context"] = context
    return dict(version=1, id=ident, kind="request", fields=fields)


def _decode_answer(values: list) -> codec.Message:
    if len(values) != 5:
        raise ValueError("invalid symbolic logic answer")
    _, ident, context, index, details = values
    if type(index) is not int or not 0 <= index < len(STATES) or not isinstance(details, list):
        raise ValueError("invalid logic answer state")
    state = STATES[index]
    if state == "bindings":
        result = {"rows": details}
    else:
        if len(details) > 3:
            raise ValueError("invalid symbolic logic evidence")
        result = {"state": state, **{key: value for key, value in
                  zip(("support", "refute", "need"), details) if value is not None}}
    return dict(version=1, id=ident, kind="ack", fields=dict(context=context, state=state, value=result))


def _unpack_binding_fields(mask: Any, evidence: list) -> dict:
    if type(mask) is not int or not 0 <= mask < 32:
        raise ValueError("invalid compact bindings row")
    present = [key for index, key in enumerate(BINDING_EVIDENCE, 2) if mask & (1 << index)]
    if len(present) != len(evidence):
        raise ValueError("invalid compact bindings values")
    result = {"state": STATES[mask & 3]}
    for key, value in zip(present, evidence, strict=True):
        if key != "need" and isinstance(value, bytes):
            value = [_evidence_name(code) for code in value]
        if not isinstance(value, list) or (key != "need" and not all(isinstance(item, str) for item in value)):
            raise ValueError("invalid compact bindings evidence")
        result[key] = value
    return result


def _decode_bindings(values: list) -> codec.Message:
    if len(values) not in (5, 6) or values[0] != BINDINGS_MARKER:
        raise ValueError("invalid compact bindings envelope")
    _, ident, context, columns, rows, *session = values
    if (not isinstance(rows, list) or len(rows) > MAX_RESULTS
            or not isinstance(columns, list) or len(columns) > 8
            or not all(isinstance(name, str) and name.startswith("?") for name in columns)
            or sorted(set(columns)) != columns or bool(rows) != bool(columns)):
        raise ValueError("invalid compact bindings table")
    expanded = []
    for row in rows:
        end = 1 + len(columns)
        if not isinstance(row, list) or len(row) < end:
            raise ValueError("invalid compact bindings row")
        members = row[1:end]
        if any(type(member) not in (str, int) for member in members):
            raise ValueError("invalid compact bindings values")
        result = _unpack_binding_fields(row[0], row[end:])
        result["bind"] = dict(zip(columns, members, strict=True))
        expanded.append(result)
    fields = {"context": context, "state": "bindings", "value": {"rows": expanded}}
    if session:
        if not codec.natural(session[0]):
            raise ValueError("invalid compact bindings session")
        fields[SESSION] = session[0]
    return dict(version=1, id=ident, kind="ack", fields=fields)


def _read_fingerprint(raw: object) -> str:
    if not isinstance(raw, bytes) or len(raw) != 16:
        raise ValueError("invalid symbolic lexicon identifier")
    return raw.hex()


def _decode_question_envelope(values: list) -> codec.Message:
    if values[0] == DOMAIN_MARKER:
        _, fingerprint, domains, *question = values
        if not 3 <= len(question) <= 5:
            raise ValueError("invalid symbolic domain question")
        message = _decode_question(question)
        message["fields"].update(action=DOMAIN_ACTION, **{
            FIELD: _read_fingerprint(fingerprint), DOMAIN_FIELD: _read_fingerprint(domains),
        })
        return message
    if values[0] == -2:
        _, fingerprint, *question = values
        if not 3 <= len(question) <= 5:
            raise ValueError("invalid symbolic lexicon identifier")
        message = _decode_question(question)
        message["fields"].update(action=LEXICAL_ACTION, **{FIELD: _read_fingerprint(fingerprint)})
        return message
    if not 3 <= len(values) <= 5:
        raise ValueError("invalid symbolic logic question")
    return _decode_question(values)


def _decode_declarations(definitions: Any) -> list[dict]:
    if not isinstance(definitions, list):
        raise ValueError("invalid compact definitions")
    declarations = []
    for item in definitions:
        if (not isinstance(item, list) or len(item) != 3 or not isinstance(item[0], str)
                or not isinstance(item[1], list) or not isinstance(item[2], list)):
            raise ValueError("invalid compact definition")
        name, params, body = item
        declarations.append({"name": name, "params": params, "body": _decode_tree(body)})
    return declarations


def _decode_definition_question(values: list, *, word_ids: bool) -> codec.Message:
    if len(values) != 3 or not isinstance(values[1], list) or not 3 <= len(values[1]) <= 8:
        raise ValueError("invalid compact definition envelope")
    _, base, definitions = values
    message = _decode_dialogue(base, word_ids=word_ids) if base[0] == -3 else _decode_question_envelope(base)
    fields = message["fields"]
    if message["kind"] != "request" or fields.get("action") not in (ACTION, LEXICAL_ACTION, DOMAIN_ACTION, ASK):
        raise ValueError("definitions require a logic question")
    fields["value"]["define"] = _decode_declarations(definitions)
    return message


def _expand_variables(value: Any, names: list[str]) -> Any:
    if isinstance(value, _VariableReference):
        if not 0 <= value.index < len(names):
            raise ValueError("invalid compact variable index")
        return names[value.index]
    if isinstance(value, list):
        return [_expand_variables(part, names) for part in value]
    if isinstance(value, dict):
        result = {}
        for key, part in value.items():
            target = _expand_variables(_VariableReference(key), names) if type(key) is int else key
            if target in result:
                raise ValueError("duplicate compact variable key")
            result[target] = _expand_variables(part, names)
        return result
    return value


def _decode_compact_question(values: list) -> codec.Message:
    if len(values) != 3 or values[0] != QUESTION_MARKER:
        raise ValueError("invalid compact question envelope")
    _, names, body = values
    if (not isinstance(names, list) or len(names) > MAX_VARIABLE_CODES
            or not all(isinstance(name, str) and name.startswith("?") for name in names)
            or sorted(set(names)) != names or not isinstance(body, list) or not 3 <= len(body) <= 8):
        raise ValueError("invalid compact question variable table")
    body = _expand_variables(body, names)
    if body[0] == DOMAIN_MARKER and type(body[2]) is int:
        domain = PUBLIC_DOMAIN_MASKS.get(body[2])
        if domain is None:
            raise ValueError("invalid public domain code")
        body[2] = domain
    return _decode_question_envelope(body)


def _decode_action(values: list) -> codec.Message:
    if not 4 <= len(values) <= 7:
        raise ValueError("invalid symbolic action length")
    _, ident, name, args, *options = values
    when, context, fingerprint = [*options, *([None] * (3 - len(options)))]
    value = {"do": name, "args": args}
    if when is not None:
        value["when"] = _decode_tree(when)
    fields = {"action": action_exchange.ACTION, "value": value}
    if context is not None:
        fields["context"] = context
    if fingerprint is not None:
        fields[FIELD] = _read_fingerprint(fingerprint)
    packet = dict(version=1, id=ident, kind="request", fields=fields)
    action_exchange.parse_request(packet)
    return packet


def _read_scope(names: object, raw: object) -> dict:
    fingerprint = PUBLIC_DOMAIN_MASKS.get(raw) if type(raw) is int else raw
    return _DomainScope.from_fields({DOMAIN_NAMES: names, DOMAIN_FIELD: _read_fingerprint(fingerprint)}).fields()


def _read_fast_handshake(kind: int, body: list) -> codec.Message:
    if len(body) not in (4, 5):
        raise ValueError("invalid compact opening envelope")
    ident, flags, subject, fingerprint, *scope_parts = body
    if not codec.natural(ident) or type(flags) is not int or not 0 <= flags < 1 << len(OPEN_CAPABILITIES):
        raise ValueError("invalid compact opening fields")
    if type(fingerprint) is int:
        if not 0 <= fingerprint < len(PUBLIC_FINGERPRINTS):
            raise ValueError("invalid public opening lexicon code")
        fingerprint = PUBLIC_FINGERPRINTS[fingerprint]
    fields = {FIELD: _read_fingerprint(fingerprint), COMPACT_OPEN_FIELD: 1}
    fields.update({name: 1 for bit, name in enumerate(OPEN_CAPABILITIES) if flags & (1 << bit)})
    scoped = bool(scope_parts)
    if scoped:
        scope = scope_parts[0]
        if type(scope) is int:
            scope = [_public_names(scope), scope]
        if not isinstance(scope, list) or len(scope) != 2:
            raise ValueError("invalid compact opening domain descriptor")
        fields.update(_read_scope(*scope))
    if kind == FAST_OPEN_TOKEN:
        fields.update(sender=subject, action=SCOPED_OPEN if scoped else OPEN, versions=[2 if scoped else 1])
        return dict(version=1, id=ident, kind="hello", fields=fields)
    fields.update(state="ready", context=ident, **{SESSION: ident})
    return dict(version=1, id=(ident + 1) & ID_MASK if subject is None else subject, kind="ack", fields=fields)


def _read_delta(parts: list) -> dict:
    base, rows, crc = parts
    if not codec.natural(base) or not isinstance(rows, list) or not isinstance(crc, bytes) or len(crc) != 4:
        raise ValueError("invalid compact binding delta")
    changes = []
    last = -1
    for row in rows:
        if not isinstance(row, list) or len(row) < 2 or type(row[0]) is not int or not last < row[0] < MAX_RESULTS:
            raise ValueError("invalid compact binding delta row")
        index, mask, *evidence = row
        changes.append([index, _unpack_binding_fields(mask, evidence)])
        last = index
    return {"base": base, "rows": changes, "crc32": crc.hex()}


def _decode_dialogue(values: list, *, word_ids: bool = False) -> codec.Message:
    _, kind, *body = values
    if type(kind) is not int:
        raise ValueError("invalid dialogue token")
    if kind in (FAST_OPEN_TOKEN, FAST_READY_TOKEN):
        return _read_fast_handshake(kind, body)
    if kind == COMPACT_READY_TOKEN:
        if len(body) not in (3, 5):
            raise ValueError("invalid compact-turn confirmation")
        session, revision, fingerprint, *scope = body
        if not codec.natural(session) or type(revision) is not int or revision not in (0, 1):
            raise ValueError("invalid compact-turn confirmation")
        fields = {"state": "ready", "context": session, SESSION: session, COMPACT_TURN_FIELD: 1,
                  FIELD: _read_fingerprint(fingerprint)}
        if revision:
            fields[REVISION_FIELD] = 1
        if scope:
            fields.update(_read_scope(*scope))
        return dict(version=1, id=(session + 1) & ID_MASK, kind="ack", fields=fields)
    if kind - TURN_ADJACENT_TOKEN in TURN_TYPES or kind - TURN_OFFSET_TOKEN in TURN_TYPES:
        adjacent = kind - TURN_ADJACENT_TOKEN in TURN_TYPES
        kind -= TURN_ADJACENT_TOKEN if adjacent else TURN_OFFSET_TOKEN
        if len(body) < (2 if adjacent else 3):
            raise ValueError("invalid compact-turn header")
        session, offset, *parts = body
        if not codec.natural(session) or type(offset) is not int or not 1 <= offset <= MAX_TURN_OFFSET:
            raise ValueError("invalid compact-turn offset")
        anchor = offset - 1 if adjacent else parts.pop(0)
        if type(anchor) is not int or not 0 <= anchor < offset:
            raise ValueError("invalid compact-turn context")
        if kind in REFERENCED_QUERY_TOKENS and parts and parts[0] is not None:
            if type(parts[0]) is not int or not 0 <= parts[0] < offset:
                raise ValueError("invalid compact definition reference")
            parts[0] = (session + parts[0]) & ID_MASK
        body = [session, (session + offset) & ID_MASK, (session + anchor) & ID_MASK, *parts]
    elif not 0 <= kind <= 13 and kind not in (DEFINE_TOKEN, DEFINED_TOKEN, *REFERENCED_QUERY_TOKENS):
        raise ValueError("invalid dialogue token")
    if kind == 0 and len(body) == 3:
        ident, sender, fingerprint = body
        return dict(version=1, id=ident, kind="hello", fields={
            "sender": sender, "versions": [1], "action": OPEN, FIELD: _read_fingerprint(fingerprint),
        })
    if kind == 7 and len(body) == 5:
        ident, sender, fingerprint, names, scope = body
        return dict(version=1, id=ident, kind="hello", fields={
            "sender": sender, "versions": [2], "action": SCOPED_OPEN,
            FIELD: _read_fingerprint(fingerprint), **_read_scope(names, scope),
        })
    if len(body) < 3 or not codec.natural(body[0]):
        raise ValueError("invalid symbolic dialogue header")
    session, ident, context, *parts = body
    if kind in (1, 8, 12, 13) and word_ids and context is None:
        context = session
    fields = {"context": context, SESSION: session}
    if kind in (12, 13):
        fields[REVISION_FIELD] = 1
    if kind in (1, 12) and len(parts) == 1:
        fields.update(state="ready", **{FIELD: _read_fingerprint(parts[0])})
    elif kind in (8, 13) and len(parts) == 3:
        fingerprint, names, scope = parts
        fields.update(state="ready", **{FIELD: _read_fingerprint(fingerprint), **_read_scope(names, scope)})
    elif kind == 2 and 1 <= len(parts) <= 3:
        message = _decode_question([ident, context, *parts])
        message["fields"].update(action=ASK, **{SESSION: session})
        return message
    elif kind == DEFINE_TOKEN and len(parts) == 1:
        return dict(version=1, id=ident, kind="request", fields={
            **fields, "action": DEFINE, "value": _decode_declarations(parts[0]),
        })
    elif kind == DEFINED_TOKEN and len(parts) == 1:
        fields.update(state="defined", value=_read_fingerprint(parts[0]))
    elif kind in REFERENCED_QUERY_TOKENS and len(parts) == 2:
        reference, query = parts
        reference = context if reference is None else reference
        if not codec.natural(reference) or not isinstance(query, list) or not 1 <= len(query) <= 3:
            raise ValueError("invalid compact defined question")
        message = _decode_question([ident, context, *query])
        action = ASK_INDEXED if kind == ASK_INDEXED_TOKEN else ASK_DEFINED
        message["fields"].update(action=action, **{SESSION: session, DEFINITION_REF: reference})
        return message
    elif kind in (3, 9) and len(parts) == 1 and isinstance(parts[0], list):
        action = SUPPLY if kind == 3 else SUPPLY_DELTA
        return dict(version=1, id=ident, kind="request", fields={
            **fields, "action": action, "value": _decode_tree(parts[0]),
        })
    elif kind == 11 and len(parts) == 2 and all(isinstance(part, list) for part in parts):
        remove, add = map(_decode_tree, parts)
        return dict(version=1, id=ident, kind="request", fields={
            **fields, "action": REVISE, "value": {"remove": remove, "add": add},
        })
    elif kind == 10 and len(parts) == 3:
        fields.update(state=BINDINGS_DELTA, value=_read_delta(parts))
    elif kind == 4 and len(parts) == 2:
        message = _decode_answer([-1, ident, context, *parts])
        message["fields"][SESSION] = session
        return message
    elif kind == 5 and not parts:
        return dict(version=1, id=ident, kind="close", fields=fields)
    elif kind == 6 and not parts:
        fields["state"] = "closed"
    else:
        raise ValueError("invalid symbolic dialogue body")
    return dict(version=1, id=ident, kind="ack", fields=fields)


def decode(payload: bytes, *, sense_ids: bool = False, word_ids: bool = False,
           dense_words: bool = False, compact_bindings: bool = False,
           compact_questions: bool = False) -> codec.Message:
    """Expand tokens and validate the checksum of the original canonical message."""
    if not 5 <= len(payload) <= codec.LIMIT:
        raise ValueError("invalid symbolic logic payload length")
    packed = None
    if compact_questions and payload[0] == logic_packed_question.MARKER:
        packed = logic_packed_question.unpack(payload[:-4], *PACKED_QUESTION_TABLES)
    elif compact_bindings and payload[0] == logic_packed_reply.MARKER:
        packed = logic_packed_reply.unpack(payload[:-4], PACKED_QUESTION_TABLES[0])
    elif dense_words and not (compact_bindings or compact_questions) and payload[0] == logic_indexed_wire.MARKER:
        packed = logic_indexed_wire.unpack(payload[:-4], PUBLIC_WORDS)
    if packed is not None:
        if codec.encode(packed)[-4:] != payload[-4:]:
            raise ValueError("symbolic logic CRC mismatch")
        return packed
    try:
        dense_words = dense_words or compact_bindings or compact_questions
        word_ids |= dense_words
        hook = partial(_decode_extension, sense_ids=sense_ids, word_ids=word_ids, dense_words=dense_words,
                       compact_questions=compact_questions)
        values = msgspec.msgpack.decode(payload[:-4], ext_hook=hook)
        if not isinstance(values, list) or not 3 <= len(values) <= 8:
            raise ValueError("invalid symbolic logic envelope")
        if dense_words:
            if type(values[0]) is not int:
                raise ValueError("invalid dense logic envelope marker")
            values = [values[0], *_decode_dense_words(values[1:])]
        if compact_questions:
            message = _decode_compact_question(values)
        elif compact_bindings:
            message = _decode_bindings(values)
        elif values[0] == ACTION_MARKER:
            message = _decode_action(values)
        elif values[0] == DEFINITION_MARKER:
            message = _decode_definition_question(values, word_ids=word_ids)
        elif values[0] == -3:
            message = _decode_dialogue(values, word_ids=word_ids)
        elif values[0] == -1:
            message = _decode_answer(values)
        else:
            message = _decode_question_envelope(values)
        expanded = codec.encode(message)
    except (msgspec.DecodeError, RecursionError, TypeError) as exc:
        raise ValueError("malformed symbolic logic payload") from exc
    if expanded[-4:] != payload[-4:]:
        raise ValueError("symbolic logic CRC mismatch")
    return message
