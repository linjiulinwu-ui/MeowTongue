"""Short binary envelopes for independent open-codebook session frames."""

from functools import lru_cache, partial
from typing import Any

import msgspec

from . import codec, logic_wire

OPEN_LEXICON_V1 = bytes.fromhex("b33b0d0704e951475ba749e2621bcaf8")
OPEN_WORD = 9
HANDSHAKE = 0x80
READY = 0x20
SCOPED = 0x10


@lru_cache(maxsize=1)
def _words() -> tuple[tuple[str, ...], dict[str, int]]:
    from .open_language import lexicon

    catalog = lexicon()
    if catalog.fingerprint != OPEN_LEXICON_V1.hex():
        raise ValueError("compact session v1 requires the original open codebook")
    names = tuple(sorted(catalog.entries)) + ("$def",)
    return names, {word: index for index, word in enumerate(names)}


def _encode_words(value: Any) -> Any:
    if isinstance(value, str) and (index := _words()[1].get(value)) is not None:
        return msgspec.msgpack.Ext(OPEN_WORD, bytes((index,)))
    if isinstance(value, list):
        return [_encode_words(part) for part in value]
    if isinstance(value, dict):
        return {key: _encode_words(part) for key, part in value.items()}
    return value


def _extension(code: int, data: memoryview, *, sense_ids: bool) -> Any:
    if code == OPEN_WORD:
        if len(data) != 1 or data[0] >= len(words := _words()[0]):
            raise ValueError("invalid open codebook word index")
        return words[data[0]]
    return logic_wire._decode_extension(code, data, sense_ids=sense_ids, word_ids=True)


def _handshake(message: codec.Message) -> bytes | None:
    values = logic_wire._fast_handshake_values(message)
    if values is None:
        return None
    _, kind, ident, flags, subject, fingerprint, *scope = values
    ready = kind == logic_wire.FAST_READY_TOKEN
    if fingerprint != OPEN_LEXICON_V1 or subject != (None if ready else "A"):
        return None
    header = HANDSHAKE | (READY if ready else 0) | (SCOPED if scope else 0) | flags
    return bytes((header,)) + ident.to_bytes(4, "big") + (msgspec.msgpack.encode(scope[0]) if scope else b"")


def _turn(message: codec.Message, *, sense_ids: bool) -> bytes | None:
    values = logic_wire._dialogue_values(message)
    relative = None if values is None else logic_wire._relative_turn(values)
    if relative is None:
        return None
    _, token, session, offset, *parts = relative
    header = bytes((token,)) + session.to_bytes(4, "big") + bytes((offset,))
    if not parts:
        return header
    wire_values = logic_wire._encode_extensions(parts, sense_ids, word_ids=True)
    return header + msgspec.msgpack.encode(_encode_words(wire_values))


def encode(message: codec.Message, canonical: bytes, *, sense_ids: bool) -> bytes | None:
    """Select this form only if all original fields round-trip exactly."""
    from .chat_compact import pack_frame
    from .chat_arq import FIELD, pack_wire

    unpack = partial(_unpack, sense_ids=sense_ids)
    if FIELD in message["fields"]:
        return logic_wire._verified_binary(pack_wire(message, sense_ids=sense_ids), canonical, unpack)
    if (chat := logic_wire._verified_binary(pack_frame(message), canonical, unpack)) is not None:
        return chat
    body = _handshake(message) or _turn(message, sense_ids=sense_ids)
    return logic_wire._verified_binary(body, canonical, unpack)


def _unpack(body: bytes, *, sense_ids: bool) -> codec.Message:
    if len(body) < 5:
        raise ValueError("truncated compact session header")
    tag, session = body[0], int.from_bytes(body[1:5], "big")
    if tag >= 0xC0:
        from .chat_arq import WIRE_TAG, unpack_wire
        from .chat_compact import unpack_frame

        if tag == WIRE_TAG:
            return unpack_wire(body, sense_ids=sense_ids)
        return unpack_frame(body)
    remainder = body[5:]
    try:
        if tag & HANDSHAKE:
            if tag & 0x40 or (not tag & SCOPED and remainder):
                raise ValueError("invalid compact session opening")
            ready = bool(tag & READY)
            scope = [msgspec.msgpack.decode(remainder)] if tag & SCOPED else []
            kind = logic_wire.FAST_READY_TOKEN if ready else logic_wire.FAST_OPEN_TOKEN
            return logic_wire._read_fast_handshake(kind, [session, tag & 15, None if ready else "A",
                                                           OPEN_LEXICON_V1, *scope])
        if not remainder or not any(tag - base in logic_wire.TURN_TYPES for base in
                                   (logic_wire.TURN_OFFSET_TOKEN, logic_wire.TURN_ADJACENT_TOKEN)):
            raise ValueError("invalid compact session turn")
        offset, tail = remainder[0], remainder[1:]
        parts = msgspec.msgpack.decode(tail, ext_hook=partial(_extension, sense_ids=sense_ids)) if tail else []
        if not isinstance(parts, list):
            raise ValueError("invalid compact session body")
        return logic_wire._decode_dialogue([-3, tag, session, offset, *parts], word_ids=True)
    except (msgspec.DecodeError, TypeError, IndexError, KeyError, RecursionError) as exc:
        raise ValueError("malformed compact session frame") from exc


def decode(payload: bytes, *, sense_ids: bool) -> codec.Message:
    """Recover and check the CRC over the expanded canonical AWLP message."""
    if not 9 <= len(payload) <= codec.LIMIT:
        raise ValueError("invalid compact session length")
    message = _unpack(payload[:-4], sense_ids=sense_ids)
    if codec.encode(message)[-4:] != payload[-4:]:
        raise ValueError("compact session CRC mismatch")
    return message
