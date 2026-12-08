"""Compact live-chat frames and acknowledged session vocabulary."""

from base64 import b64decode, b64encode
from functools import lru_cache
import re
from typing import Any

import msgspec

from . import codec, logic_session_wire
from .chat_definitions import CATALOG_FIELD
from .lexicon import FIELD, ID_PATTERN
from .logic_exchange import DOMAIN_FIELD

PROTOCOL = "open.chat/2"
SHARED_PROTOCOL = "open.chat/3"
VERSION_FIELD = "x-awlp-chat-version"
OPEN_ACT = "open.language/1"
HELLO, READY, ACT, SCOPED_ACT, CLOSE, CLOSED = range(0xC0, 0xC6)
SHARED_HELLO, SHARED_READY, DEFINITION_ACK = 0xC6, 0xC7, 0xC8
PUBLIC_WORD, SESSION_WORD, SESSION_DEFINITION = range(32, 35)
MAX_WORDS = 256
KEYS = ("act", "ask", "bind", "with", "define", "name", "params", "body", "claim", "source",
        "detail", "gloss", "goal", "when")
KEY_CODES = {key: index for index, key in enumerate(KEYS)}
GRAMMAR = ("ask", "assert", "report", "challenge", "correct", "clarify", "define", "propose", "request",
           "and", "or", "not", "implies", "iff", "forall", "exists", "count.atleast", "count.atmost",
           "count.exactly", "eq", "lt", "le", "gt", "ge", "add", "sub", "mul")


@lru_cache(maxsize=1)
def _public_words() -> tuple[tuple[str, ...], dict[str, int]]:
    words = (*logic_session_wire._words()[0], *GRAMMAR)
    return words, {word: index for index, word in enumerate(words)}


def catalog() -> dict:
    """Export the fixed parts of the compact chat wire dictionary."""
    return {
        "protocol": PROTOCOL,
        "shared_protocol": SHARED_PROTOCOL,
        "tags": {"hello": HELLO, "ready": READY, "act": ACT, "scoped_act": SCOPED_ACT,
                 "close": CLOSE, "closed": CLOSED, "shared_hello": SHARED_HELLO, "shared_ready": SHARED_READY,
                 "definition_ack": DEFINITION_ACK},
        "map_keys": list(KEYS),
        "public_words": list(_public_words()[0]),
        "msgpack_extensions": {"public_word": PUBLIC_WORD, "session_word": SESSION_WORD,
                               "session_definition": SESSION_DEFINITION},
        "session_capacity": MAX_WORDS,
    }


def _reference(code: int, index: int) -> msgspec.msgpack.Ext:
    return msgspec.msgpack.Ext(code, bytes((index,)))


def _payload(fields: dict) -> bytes:
    value = fields.get("value")
    if not isinstance(value, str) or len(value) > codec.LIMIT:
        raise ValueError("invalid compact chat payload")
    raw = b64decode(value, validate=True)
    if len(raw) <= 4 or b64encode(raw).decode("ascii") != value:
        raise ValueError("invalid compact chat payload")
    return raw


def _relative(ident: int, offset: int) -> int:
    return (ident + offset) & 0xFFFFFFFF


def pack_frame(message: codec.Message) -> bytes | None:
    """Return the stateless acoustic envelope, leaving symbols for the session to expand."""
    ident = message["id"]
    header = ident.to_bytes(4, "big")
    kind, fields = message["kind"], message["fields"]
    value = fields.get("value")
    fingerprint = logic_session_wire.OPEN_LEXICON_V1.hex()
    if type(value) is int and 1 <= value <= 32 and fields.get(FIELD) == fingerprint:
        if kind == "hello":
            mode = (fields.get("sender"), fields.get("versions"))
            if mode in ((PROTOCOL, [2]), (SHARED_PROTOCOL, [3])):
                return bytes((SHARED_HELLO if mode[0] == SHARED_PROTOCOL else HELLO,)) + header + bytes((value,))
        if kind == "ack" and fields.get("state") == "ready" and fields.get("context") == _relative(ident, -1):
            return bytes((SHARED_READY if fields.get(VERSION_FIELD) == 3 else READY,)) + header + bytes((value,))
    if kind == "close" and fields.get("context") == _relative(ident, -2):
        return bytes((CLOSE,)) + header
    if kind == "ack" and fields == {"context": _relative(ident, -1), "state": "closed"}:
        return bytes((CLOSED,)) + header
    if (kind == "ack" and fields.get("state") == "definition-checked" and fields.get(VERSION_FIELD) == 3
            and fields.get("context") == _relative(ident, -1) and isinstance(value, dict)
            and isinstance(digest := value.get("definition_digest"), str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
        return bytes((DEFINITION_ACK,)) + header + bytes.fromhex(digest)
    if kind == "request" and fields.get("action") == PROTOCOL and fields.get("context") == _relative(ident, -2):
        scope = fields.get(DOMAIN_FIELD)
        if scope is not None and (not isinstance(scope, str) or ID_PATTERN.fullmatch(scope) is None):
            return None
        try:
            raw = _payload(fields)
        except ValueError:
            return None
        if scope is not None:
            return bytes((SCOPED_ACT,)) + header + bytes.fromhex(scope) + raw
        return bytes((ACT,)) + header + raw
    return None


def unpack_frame(body: bytes) -> codec.Message:
    """Expand the envelope without any session-local aliases."""
    if len(body) < 5:
        raise ValueError("truncated compact chat envelope")
    tag, ident, tail = body[0], int.from_bytes(body[1:5], "big"), body[5:]
    fingerprint = logic_session_wire.OPEN_LEXICON_V1.hex()
    if tag in (HELLO, SHARED_HELLO) and len(tail) == 1 and 1 <= tail[0] <= 32:
        shared = tag == SHARED_HELLO
        kind, fields = "hello", {"sender": SHARED_PROTOCOL if shared else PROTOCOL,
                                "versions": [3 if shared else 2], "value": tail[0], FIELD: fingerprint}
    elif tag in (READY, SHARED_READY) and len(tail) == 1 and 1 <= tail[0] <= 32:
        kind, fields = "ack", {"context": _relative(ident, -1), "state": "ready", "value": tail[0], FIELD: fingerprint}
        if tag == SHARED_READY:
            fields[VERSION_FIELD] = 3
    elif tag == CLOSE and not tail:
        kind, fields = "close", {"context": _relative(ident, -2)}
    elif tag == CLOSED and not tail:
        kind, fields = "ack", {"context": _relative(ident, -1), "state": "closed"}
    elif tag == DEFINITION_ACK and len(tail) == 32:
        kind, fields = "ack", {"context": _relative(ident, -1), "state": "definition-checked", VERSION_FIELD: 3,
                               "value": {"act": "define", "definition_digest": tail.hex()}}
    elif tag in (ACT, SCOPED_ACT) and len(tail) > 4 + (16 if tag == SCOPED_ACT else 0):
        kind, fields = "request", {"context": _relative(ident, -2), "action": PROTOCOL}
        if tag == SCOPED_ACT:
            fields[DOMAIN_FIELD], tail = tail[:16].hex(), tail[16:]
        fields["value"] = b64encode(tail).decode("ascii")
    else:
        raise ValueError("malformed compact chat envelope")
    return {"version": 1, "id": ident, "kind": kind, "fields": fields}


class Vocabulary:
    """Learn names and exact definition lists from acknowledged speech acts only."""

    def __init__(self) -> None:
        self.words: list[str] = []
        self.word_ids: dict[str, int] = {}
        self.definitions: list[list] = []
        self.definition_ids: dict[bytes, int] = {}

    def confirm(self, body: dict) -> None:
        canon = codec.canonical(body)
        if "define" in canon:
            definitions = canon["define"]
            signature = msgspec.msgpack.encode(definitions)
            if signature not in self.definition_ids and len(self.definitions) < MAX_WORDS:
                self.definition_ids[signature] = len(self.definitions)
                self.definitions.append(definitions)
        self._learn(canon)

    def _learn(self, value: Any) -> None:
        if isinstance(value, str):
            if (len(value.encode("utf-8")) >= 4 and value not in _public_words()[1]
                    and value not in self.word_ids and len(self.words) < MAX_WORDS):
                self.word_ids[value] = len(self.words)
                self.words.append(value)
        elif isinstance(value, (dict, list)):
            for part in value.values() if isinstance(value, dict) else value:
                self._learn(part)

    def _encode(self, value: Any) -> Any:
        if isinstance(value, str):
            if (index := _public_words()[1].get(value)) is not None and len(value.encode("utf-8")) > 2:
                return _reference(PUBLIC_WORD, index)
            if (index := self.word_ids.get(value)) is not None:
                return _reference(SESSION_WORD, index)
        elif isinstance(value, dict):
            return {KEY_CODES.get(key, key): self._encode(part) for key, part in value.items()}
        elif isinstance(value, list):
            return [self._encode(part) for part in value]
        return value

    def _extension(self, code: int, data: memoryview) -> Any:
        tables = {PUBLIC_WORD: _public_words()[0], SESSION_WORD: self.words, SESSION_DEFINITION: self.definitions}
        if len(data) != 1 or code not in tables or data[0] >= len(tables[code]):
            raise ValueError("unknown compact chat reference")
        return tables[code][data[0]]

    def _decode_keys(self, value: Any) -> Any:
        if isinstance(value, dict):
            # Cached definitions already use expanded keys. All other decoded keys must be unique.
            result = {}
            for key, part in value.items():
                if type(key) is int and 0 <= key < len(KEYS):
                    key = KEYS[key]
                if not isinstance(key, str) or key in result:
                    raise ValueError("invalid compact chat key")
                result[key] = self._decode_keys(part)
            return result
        if isinstance(value, list):
            return [self._decode_keys(part) for part in value]
        return value

    def pack(self, message: codec.Message) -> codec.Message:
        """Use shorter references when possible. Attach the expanded message's CRC."""
        fields = message["fields"]
        act = fields["value"]
        inner = self._encode(act)
        if "define" in act:
            signature = msgspec.msgpack.encode(act["define"])
            if (index := self.definition_ids.get(signature)) is not None:
                inner[KEY_CODES["define"]] = _reference(SESSION_DEFINITION, index)
        raw = codec.encode(message)[-4:] + msgspec.msgpack.encode(inner)
        scope = {DOMAIN_FIELD: fields[DOMAIN_FIELD]} if DOMAIN_FIELD in fields else {}
        compact = {**message, "fields": {"context": fields["context"], "action": PROTOCOL, **scope,
                                          "value": b64encode(raw).decode("ascii")}}
        # The string envelope can be larger than the original frame for a very long, unshared act.
        try:
            codec.encode(compact)
        except ValueError:
            return message
        return compact

    def expand(self, message: codec.Message, *, catalog_id: str | None = None) -> codec.Message:
        """Restore the original open act before evaluating it or remembering its vocabulary."""
        fields = message["fields"]
        if fields.get("action") != PROTOCOL:
            return message
        if message["kind"] != "request" or fields.keys() - {"action", "value", "context", DOMAIN_FIELD}:
            raise ValueError("invalid compact speech act envelope")
        raw = _payload(fields)
        try:
            body = self._decode_keys(msgspec.msgpack.decode(raw[4:], ext_hook=self._extension))
        except (msgspec.DecodeError, RecursionError) as exc:
            raise ValueError("invalid compact speech act body") from exc
        restored = {**message, "fields": {**fields, "action": OPEN_ACT, FIELD: logic_session_wire.OPEN_LEXICON_V1.hex(),
                                           "value": body}}
        if catalog_id is not None:
            restored["fields"][CATALOG_FIELD] = catalog_id
        if codec.encode(restored)[-4:] != raw[:4]:
            raise ValueError("expanded compact speech act CRC mismatch")
        return restored
