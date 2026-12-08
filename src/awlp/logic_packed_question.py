"""Reversible prefix coding for scoped logic questions."""

from . import codec
from .lexicon import FIELD, ID_PATTERN
from .logic import COUNTING
from .logic_exchange import ACTION, DOMAIN_ACTION, DOMAIN_FIELD, LEXICAL_ACTION

MARKER = 0xC1  # Reserved by MessagePack and unused by the older question envelope.
OPERATIONS = ("and", "or", "not", "implies", "iff", "forall", "exists", *COUNTING,
              "eq", "lt", "le", "gt", "ge")
OPERATION_IDS = {name: 64 + index for index, name in enumerate(OPERATIONS)}
ARITHMETIC = ("add", "sub", "mul")
VARIABLE_WORDS = ("?q_scope", *(f"?q_scope{index}" for index in range(2, 9)),
                  "?q_item", "?q_place", "?q_owner", "?q_courier", "?q_entity",
                  "?q_recipient", "?q_task", "?x", "?p")
TEXT = 164
INTEGER = 163
CUSTOM_PREDICATE = 127
HAS_CONTEXT, HAS_BINDINGS, HAS_PREMISES = 1, 2, 4
ACTION_TYPES = (DOMAIN_ACTION, LEXICAL_ACTION, ACTION)
ACTION_SHIFT = 3


def _uint(value: int) -> bytes:
    output = bytearray()
    while value >= 128:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)
    return bytes(output)


def _text(value: str) -> bytes:
    utf8 = value.encode("utf-8")
    return _uint(len(utf8)) + utf8


def _fingerprint(value: object, table: dict[int, bytes]) -> bytes:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError("invalid question fingerprint")
    digest = bytes.fromhex(value)
    return next((bytes((code,)) for code, reference in table.items() if digest == reference), b"\0" + digest)


def _arity(expected: int, arguments: list) -> None:
    if len(arguments) != expected:
        raise ValueError("invalid packed formula arity")


class _Writer:
    def __init__(self, words: tuple[str, ...]) -> None:
        self.words = {name: index for index, name in enumerate(words + VARIABLE_WORDS)}

    def term(self, value: object) -> bytes:
        if type(value) is str:
            index = self.words.get(value)
            return bytes((index,)) if index is not None else bytes((TEXT,)) + _text(value)
        if type(value) is int:
            if -32 <= value <= 31:
                return bytes((value + 128,))
            unsigned = (value << 1) ^ (value >> 63)
            return bytes((INTEGER,)) + _uint(unsigned)
        if isinstance(value, list) and len(value) == 3 and value[0] in ARITHMETIC:
            return bytes((160 + ARITHMETIC.index(value[0]),)) + self.term(value[1]) + self.term(value[2])
        raise ValueError("unsupported packed term")

    def bindings(self, bindings: object) -> bytes:
        if not isinstance(bindings, dict) or len(bindings) > 8 or any(
            not isinstance(name, str) or not name.startswith("?") or not isinstance(domain, str)
            for name, domain in bindings.items()
        ):
            raise ValueError("invalid packed query bindings")
        return bytes((len(bindings),)) + b"".join(self.term(name) + self.term(bindings[name]) for name in sorted(bindings))

    def formula(self, form: list) -> bytes:
        if not isinstance(form, list) or not form or not isinstance(form[0], str):
            raise ValueError("invalid packed formula")
        name, *args = form
        code = OPERATION_IDS.get(name)
        if code is None:
            if len(args) > 8:
                raise ValueError("invalid packed predicate arity")
            identifier = self.words.get(name)
            head = bytes((identifier,)) if identifier is not None else bytes((CUSTOM_PREDICATE,)) + _text(name)
            return head + bytes((len(args),)) + b"".join(self.term(term) for term in args)
        head = bytes((code,))
        if name in ("and", "or"):
            return head + bytes((len(args),)) + b"".join(self.formula(part) for part in args)
        if name in ("not", "implies", "iff"):
            _arity(1 if name == "not" else 2, args)
            return head + b"".join(self.formula(part) for part in args)
        if name in ("forall", "exists", *COUNTING):
            counted = name in COUNTING
            _arity(3 if counted else 2, args)
            if counted:
                if type(args[0]) is not int or args[0] < 0:
                    raise ValueError("invalid packed count")
                head += _uint(args[0])
            bindings, body = args[-2:]
            return head + self.bindings(bindings) + self.formula(body)
        _arity(2, args)
        return head + self.term(args[0]) + self.term(args[1])


class _Reader:
    def __init__(self, data: bytes, words: tuple[str, ...]) -> None:
        self.data = data
        self.words = words + VARIABLE_WORDS
        self._offset = 1

    def read(self, size: int) -> bytes:
        end = self._offset + size
        if end > len(self.data):
            raise ValueError("truncated packed scoped question")
        value = self.data[self._offset:end]
        self._offset = end
        return value

    def uint(self, bits: int = 64) -> int:
        value = 0
        for shift in range(0, bits, 7):
            digit = self.read(1)[0]
            value |= (digit & 127) << shift
            if digit < 128 and value < 1 << bits and (shift == 0 or digit != 0):
                return value
            if digit < 128:
                break
        raise ValueError("invalid packed unsigned integer")

    def text(self) -> str:
        return self.read(self.uint(14)).decode("utf-8")

    def fingerprint(self, table: dict[int, bytes]) -> str:
        selector = self.read(1)[0]
        if selector == 0:
            return self.read(16).hex()
        if selector not in table:
            raise ValueError("unknown packed fingerprint selector")
        return table[selector].hex()

    def term(self, depth: int) -> str | int | list:
        if depth > 22:
            raise ValueError("packed term nesting exceeds limit")
        token = self.read(1)[0]
        if token < len(self.words):
            return self.words[token]
        if 96 <= token < 160:
            return token - 128
        if 160 <= token < 163:
            return [ARITHMETIC[token - 160], self.term(depth + 1), self.term(depth + 1)]
        if token == INTEGER:
            unsigned = self.uint()
            return (unsigned >> 1) ^ -(unsigned & 1)
        if token == TEXT:
            return self.text()
        raise ValueError("unknown packed term")

    def bindings(self) -> dict[str, str]:
        count = self.read(1)[0]
        if count > 8:
            raise ValueError("invalid packed query bindings")
        bindings = {}
        for _ in range(count):
            name, domain = self.term(0), self.term(0)
            if (not isinstance(name, str) or not name.startswith("?") or name in bindings
                    or not isinstance(domain, str)):
                raise ValueError("invalid packed query binding")
            bindings[name] = domain
        return bindings

    def formula(self, depth: int = 0) -> list:
        if depth > 22:
            raise ValueError("packed formula nesting exceeds limit")
        token = self.read(1)[0]
        if 64 <= token < 64 + len(OPERATIONS):
            op = OPERATIONS[token - 64]
            if op in ("and", "or", "not", "implies", "iff"):
                count = self.read(1)[0] if op in ("and", "or") else (1 if op == "not" else 2)
                return [op, *(self.formula(depth + 1) for _ in range(count))]
            if op in ("forall", "exists", *COUNTING):
                threshold = [self.uint(63)] if op in COUNTING else []
                return [op, *threshold, self.bindings(), self.formula(depth + 1)]
            return [op, self.term(depth + 1), self.term(depth + 1)]
        if token < len(self.words):
            name = self.words[token]
        elif token == CUSTOM_PREDICATE:
            name = self.text()
        else:
            raise ValueError("unknown packed predicate")
        count = self.read(1)[0]
        if count > 8:
            raise ValueError("invalid packed predicate arity")
        return [name, *(self.term(depth + 1) for _ in range(count))]

    def finish(self) -> None:
        if self._offset != len(self.data):
            raise ValueError("trailing packed question bytes")


def pack(message: codec.Message, words: tuple[str, ...],
         lexicons: dict[int, bytes], domains: dict[int, bytes]) -> bytes | None:
    fields = message["fields"]
    action = fields.get("action")
    if message["kind"] != "request" or action not in ACTION_TYPES:
        return None
    required = {"action", "value"}
    if action != ACTION:
        required.add(FIELD)
    if action == DOMAIN_ACTION:
        required.add(DOMAIN_FIELD)
    if not required <= fields.keys() <= required | {"context"}:
        return None
    query = fields["value"]
    if (not isinstance(query, dict) or "ask" not in query or query.keys() - {"ask", "bind", "with"}
            or not isinstance(query.get("with", []), list)):
        return None
    writer = _Writer(words)
    flags = ((ACTION_TYPES.index(action) << ACTION_SHIFT)
             | (HAS_CONTEXT if "context" in fields else 0) | (HAS_BINDINGS if "bind" in query else 0)
             | (HAS_PREMISES if "with" in query else 0))
    try:
        return (bytes((MARKER, flags)) + _uint(message["id"])
                + (_uint(fields["context"]) if flags & HAS_CONTEXT else b"")
                + (_fingerprint(fields[FIELD], lexicons) if action != ACTION else b"")
                + (_fingerprint(fields[DOMAIN_FIELD], domains) if action == DOMAIN_ACTION else b"")
                + (writer.bindings(query["bind"]) if flags & HAS_BINDINGS else b"")
                + writer.formula(query["ask"])
                + (bytes((len(query["with"]),)) + b"".join(writer.formula(item) for item in query["with"])
                   if flags & HAS_PREMISES else b""))
    except (ValueError, TypeError):
        return None


def unpack(body: bytes, words: tuple[str, ...],
           lexicons: dict[int, bytes], domains: dict[int, bytes]) -> codec.Message:
    if len(body) < 5 or body[0] != MARKER:
        raise ValueError("invalid packed scoped question header")
    reader = _Reader(body, words)
    flags = reader.read(1)[0]
    mode = flags >> ACTION_SHIFT
    if mode >= len(ACTION_TYPES):
        raise ValueError("unknown packed scoped question flags")
    ident = reader.uint(32)
    action = ACTION_TYPES[mode]
    fields: dict = {"action": action}
    if flags & HAS_CONTEXT:
        fields["context"] = reader.uint(32)
    if action != ACTION:
        fields[FIELD] = reader.fingerprint(lexicons)
    if action == DOMAIN_ACTION:
        fields[DOMAIN_FIELD] = reader.fingerprint(domains)
    query: dict = {}
    if flags & HAS_BINDINGS:
        query["bind"] = reader.bindings()
    query["ask"] = reader.formula()
    if flags & HAS_PREMISES:
        query["with"] = [reader.formula() for _ in range(reader.read(1)[0])]
    reader.finish()
    fields["value"] = query
    return {"version": 1, "id": ident, "kind": "request", "fields": fields}
