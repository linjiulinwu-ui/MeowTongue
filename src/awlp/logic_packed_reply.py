"""Compact evidence-bearing scalar replies and binding tables."""

from . import codec
from .logic import MAX_RESULTS
from .logic_dialogue import ID_MASK, MAX_TURN_OFFSET, SESSION
from .logic_evidence import BINDING_EVIDENCE, STATES, evidence_code, evidence_name
from .logic_packed_question import MARKER, _Reader, _Writer, _text, _uint

HAS_SESSION = 64
RELATIVE = 128
EVIDENCE_ESCAPE = 255
STATE_MASK = 7
EVIDENCE_MASK = 56
BINDINGS_STATE = STATES.index("bindings")


class _ReplyWriter(_Writer):
    def __init__(self, words: tuple[str, ...]) -> None:
        super().__init__(words)
        self._proof_ids: dict[str, int] = {}

    def proofs(self, proofs: list) -> bytes:
        output = bytearray(_uint(len(proofs)))
        for proof in proofs:
            if not isinstance(proof, str):
                raise ValueError("invalid packed proof identifier")
            code = evidence_code(proof)
            if code is not None and code != EVIDENCE_ESCAPE:
                output.append(code)
            else:
                output.append(EVIDENCE_ESCAPE)
                reference = self._proof_ids.get(proof)
                if reference is None:
                    self._proof_ids[proof] = len(self._proof_ids) + 1
                    output.extend(b"\0" + _text(proof))
                else:
                    output.extend(_uint(reference))
        return bytes(output)

    def evidence(self, value: dict) -> tuple[int, bytes]:
        state = value.get("state")
        if state not in STATES[:BINDINGS_STATE]:
            raise ValueError("invalid packed reply state")
        flags = STATES.index(state)
        parts = []
        for index, key in enumerate(BINDING_EVIDENCE, 3):
            if key not in value:
                continue
            items = value[key]
            if not isinstance(items, list):
                raise ValueError("invalid packed evidence list")
            flags |= 1 << index
            if key == "need":
                parts.append(_uint(len(items)) + b"".join(self.formula(item) for item in items))
            else:
                parts.append(self.proofs(items))
        return flags, b"".join(parts)

    def table(self, rows: list) -> bytes:
        if not isinstance(rows, list) or len(rows) > MAX_RESULTS:
            raise ValueError("invalid packed replies table")
        if not rows:
            return b"\0\0"
        if not isinstance(rows[0], dict) or not isinstance(first := rows[0].get("bind"), dict):
            raise ValueError("invalid packed reply binding")
        if not 1 <= len(first) <= 8 or any(not isinstance(name, str) or not name.startswith("?") for name in first):
            raise ValueError("invalid packed reply columns")
        columns = sorted(first)
        output = bytearray(_uint(len(rows)) + bytes((len(columns),)))
        output.extend(b"".join(self.term(name) for name in columns))
        for row in rows:
            if (not isinstance(row, dict) or row.keys() - {"bind", "state", *BINDING_EVIDENCE}
                    or not isinstance(binding := row.get("bind"), dict) or binding.keys() != first.keys()
                    or any(type(value) not in (str, int) for value in binding.values())):
                raise ValueError("invalid packed reply binding")
            flags, details = self.evidence(row)
            output.append(flags)
            output.extend(b"".join(self.term(binding[name]) for name in columns))
            output.extend(details)
        return bytes(output)


class _ReplyReader(_Reader):
    def __init__(self, body: bytes, words: tuple[str, ...]) -> None:
        super().__init__(body, words)
        self._proof_ids: list[str] = []

    def proofs(self) -> list[str]:
        proofs = []
        for _ in range(self.uint(14)):
            code = self.read(1)[0]
            if code != EVIDENCE_ESCAPE:
                value = evidence_name(code)
            elif (reference := self.uint(14)) == 0:
                value = self.text()
                self._proof_ids.append(value)
            elif reference <= len(self._proof_ids):
                value = self._proof_ids[reference - 1]
            else:
                raise ValueError("invalid packed proof reference")
            proofs.append(value)
        return proofs

    def evidence(self, flags: int) -> dict:
        index = flags & STATE_MASK
        if index >= BINDINGS_STATE:
            raise ValueError("invalid packed reply state")
        value: dict = {"state": STATES[index]}
        for bit, key in enumerate(BINDING_EVIDENCE, 3):
            if flags & (1 << bit):
                value[key] = [self.formula() for _ in range(self.uint(14))] if key == "need" else self.proofs()
        return value

    def table(self) -> list[dict]:
        rows, width = self.uint(10), self.read(1)[0]
        if rows > MAX_RESULTS or width > 8 or bool(rows) != bool(width):
            raise ValueError("invalid packed replies table")
        columns = [self.term(0) for _ in range(width)]
        if (any(not isinstance(name, str) or not name.startswith("?") for name in columns)
                or sorted(set(columns)) != columns):
            raise ValueError("invalid packed reply columns")
        table = []
        for _ in range(rows):
            flags = self.read(1)[0]
            if flags & (HAS_SESSION | RELATIVE):
                raise ValueError("invalid packed binding flags")
            members = [self.term(0) for _ in columns]
            if any(type(item) not in (str, int) for item in members):
                raise ValueError("invalid packed reply members")
            table.append({**self.evidence(flags), "bind": dict(zip(columns, members, strict=True))})
        return table


def pack(message: codec.Message, words: tuple[str, ...], *, compact_turns: bool = False) -> bytes | None:
    fields = message["fields"]
    if (message["kind"] != "ack"
            or set(fields) not in ({"context", "state", "value"}, {"context", "state", "value", SESSION})):
        return None
    value, state = fields["value"], fields["state"]
    if not isinstance(value, dict):
        return None
    writer = _ReplyWriter(words)
    try:
        if state == "bindings" and set(value) == {"rows"}:
            flags, body = BINDINGS_STATE, writer.table(value["rows"])
        elif value.get("state") == state and not set(value) - {"state", *BINDING_EVIDENCE}:
            flags, body = writer.evidence(value)
        else:
            return None
    except (ValueError, TypeError):
        return None

    context, ident, session = fields["context"], message["id"], fields.get(SESSION)
    if SESSION in fields and not codec.natural(session):
        return None
    if session is not None:
        flags |= HAS_SESSION
        if compact_turns:
            offset, anchor = (ident - session) & ID_MASK, (context - session) & ID_MASK
            if 0 <= anchor < offset <= MAX_TURN_OFFSET:
                explicit = anchor != offset - 1
                return (bytes((MARKER, flags | RELATIVE)) + session.to_bytes(4, "big")
                        + _uint(2 * offset + explicit) + (bytes((anchor,)) if explicit else b"") + body)
    return (bytes((MARKER, flags)) + ident.to_bytes(4, "big") + _uint(context)
            + (session.to_bytes(4, "big") if session is not None else b"") + body)


def unpack(body: bytes, words: tuple[str, ...]) -> codec.Message:
    if len(body) < 7 or body[0] != MARKER:
        raise ValueError("invalid packed reply header")
    reader = _ReplyReader(body, words)
    flags = reader.read(1)[0]
    first = int.from_bytes(reader.read(4), "big")
    session = None
    if flags & RELATIVE:
        if not flags & HAS_SESSION:
            raise ValueError("packed relative reply requires a session")
        session = first
        offset, explicit = divmod(reader.uint(9), 2)
        anchor = reader.read(1)[0] if explicit else offset - 1
        if not 0 <= anchor < offset <= MAX_TURN_OFFSET:
            raise ValueError("invalid packed reply offsets")
        ident, context = (session + offset) & ID_MASK, (session + anchor) & ID_MASK
    else:
        ident, context = first, reader.uint(32)
        if flags & HAS_SESSION:
            session = int.from_bytes(reader.read(4), "big")

    index = flags & STATE_MASK
    if index == BINDINGS_STATE:
        if flags & EVIDENCE_MASK:
            raise ValueError("unexpected packed evidence outside bindings rows")
        value = {"rows": reader.table()}
    else:
        value = reader.evidence(flags)
    reader.finish()
    fields = {"context": context, "state": STATES[index], "value": value}
    if session is not None:
        fields[SESSION] = session
    return {"version": 1, "id": ident, "kind": "ack", "fields": fields}
