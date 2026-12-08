"""Small, reversible envelopes for indexed, grounded dialogue questions."""

from . import codec
from .logic_dialogue import ASK_INDEXED, DEFINITION_CALL, DEFINITION_REF, ID_MASK, MAX_TURN_OFFSET, SESSION

MARKER = 0xC1  # Reserved by MessagePack; old native envelopes cannot start with it.
# On-wire order is fixed. Conjunction and disjunction include a child count.
CONNECTIVES = ("and", "or", "not", "implies", "iff")
CONNECTIVE_ARITY = (None, None, 1, 2, 2)


def _formula_bytes(form: list, words: dict[str, int]) -> bytes:
    if not isinstance(form, list) or not form or not isinstance(form[0], str):
        raise ValueError("expected a packed formula")
    head, *args = form
    if head in CONNECTIVES:
        index = CONNECTIVES.index(head)
        arity = CONNECTIVE_ARITY[index]
        if (arity is not None and len(args) != arity) or len(args) > 63:
            raise ValueError("unsupported packed connective arity")
        prefix = bytes((128 + index, len(args))) if arity is None else bytes((128 + index,))
        return prefix + b"".join(_formula_bytes(arg, words) for arg in args)
    if head == DEFINITION_CALL:
        if not args or type(args[0]) is not int or not 0 <= args[0] < 64:
            raise ValueError("invalid packed definition slot")
        code, *args = args
    else:
        code = 64 + words[head]
    if len(args) > 8:
        raise ValueError("unsupported packed predicate arity")
    terms = []
    for term in args:
        if type(term) is str:
            terms.append(words[term])
        elif type(term) is int and -32 <= term <= 31:
            terms.append(96 + term)
        else:
            raise ValueError("unsupported packed term")
    return bytes((code, len(args), *terms))


def pack(message: codec.Message, words: tuple[str, ...]) -> bytes | None:
    fields = message["fields"]
    if (message["kind"] != "request" or fields.get("action") != ASK_INDEXED
            or set(fields) != {"action", SESSION, "context", DEFINITION_REF, "value"}
            or not isinstance(fields["value"], dict) or set(fields["value"]) != {"ask"}):
        return None
    session, context, reference = fields[SESSION], fields["context"], fields[DEFINITION_REF]
    if not all(map(codec.natural, (session, context, reference))):
        return None
    offset, anchor, slot_ref = ((ident - session) & ID_MASK for ident in (message["id"], context, reference))
    if not 1 <= slot_ref <= anchor < offset <= MAX_TURN_OFFSET:
        return None
    try:
        body = _formula_bytes(fields["value"]["ask"], {word: idx for idx, word in enumerate(words)})
    except (KeyError, ValueError):
        return None
    explicit_context = anchor != offset - 1
    explicit_reference = slot_ref != anchor
    flags = int(explicit_context) | (int(explicit_reference) << 1)
    return (bytes((MARKER, flags)) + session.to_bytes(4, "big") + bytes((offset,))
            + (bytes((anchor,)) if explicit_context else b"")
            + (bytes((slot_ref,)) if explicit_reference else b"") + body)


class _Reader:
    def __init__(self, body: bytes, words: tuple[str, ...]) -> None:
        self.body = body
        self.words = words
        self.position = 7

    def byte(self) -> int:
        if self.position >= len(self.body):
            raise ValueError("truncated packed question")
        value = self.body[self.position]
        self.position += 1
        return value

    def formula(self, depth: int = 0) -> list:
        if depth > 22:
            raise ValueError("packed question nesting exceeds limit")
        opcode = self.byte()
        if 128 <= opcode < 128 + len(CONNECTIVES):
            index = opcode - 128
            count = CONNECTIVE_ARITY[index]
            if count is None:
                count = self.byte()
            if count > 63:
                raise ValueError("invalid packed connective arity")
            return [CONNECTIVES[index], *(self.formula(depth + 1) for _ in range(count))]
        if opcode < 64:
            head = [DEFINITION_CALL, opcode]
        elif opcode - 64 < len(self.words):
            head = [self.words[opcode - 64]]
        else:
            raise ValueError("invalid packed predicate code")
        arity = self.byte()
        if arity > 8:
            raise ValueError("invalid packed predicate arity")
        args = []
        for _ in range(arity):
            term = self.byte()
            if term < len(self.words):
                args.append(self.words[term])
            elif 64 <= term < 128:
                args.append(term - 96)
            else:
                raise ValueError("invalid packed term code")
        return head + args


def unpack(body: bytes, words: tuple[str, ...]) -> codec.Message:
    if len(body) < 8 or body[0] != MARKER or body[1] & ~3:
        raise ValueError("invalid packed question header")
    flags, session, offset = body[1], int.from_bytes(body[2:6], "big"), body[6]
    reader = _Reader(body, words)
    anchor = reader.byte() if flags & 1 else offset - 1
    reference = reader.byte() if flags & 2 else anchor
    if not 1 <= reference <= anchor < offset <= MAX_TURN_OFFSET:
        raise ValueError("invalid packed question offset")
    formula = reader.formula()
    if reader.position != len(body):
        raise ValueError("trailing packed question bytes")
    return {"version": 1, "id": (session + offset) & ID_MASK, "kind": "request", "fields": {
        "action": ASK_INDEXED, SESSION: session, "context": (session + anchor) & ID_MASK,
        DEFINITION_REF: (session + reference) & ID_MASK, "value": {"ask": formula},
    }}
