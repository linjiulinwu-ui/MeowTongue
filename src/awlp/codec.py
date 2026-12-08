"""Version 1 semantic dictionary and canonical MessagePack frame."""
import math
import struct
import zlib
from typing import Any

import msgspec

Message = dict[str, Any]
MAGIC = b"AW\x01"
LIMIT = 8192
KINDS = ("hello", "open", "close", "fact", "request", "ack", "status", "error", "data")
FIELDS = ("action", "subject", "x", "y", "confidence", "context", "sender", "versions",
          "value", "state", "detail", "media", "content")
REQUIRED = dict(hello=("sender", "versions"), open=("sender",), close=(), fact=("subject", "value"),
                request=("action",), ack=("context", "state"), status=("state",),
                error=("detail",), data=("media", "content"))


def natural(value: Any) -> bool:
    return type(value) is int and 0 <= value < 2**32


def canonical(value: Any, depth: int = 0) -> Any:
    if depth > 24:
        raise ValueError("value nesting exceeds limit")
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return {k: canonical(value[k], depth + 1) for k in sorted(value)}
    if isinstance(value, list):
        return [canonical(v, depth + 1) for v in value]
    if value is None or isinstance(value, (str, bool)):
        return value
    if type(value) is int and -(2**63) <= value < 2**63:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise ValueError("unsupported JSON value")


def encode(message: Message) -> bytes:
    """Encode an explicitly versioned JSON object, including its CRC."""
    if not isinstance(message, dict) or set(message) != {"version", "id", "kind", "fields"}:
        raise ValueError("expected version, id, kind and fields")
    kind, fields = message["kind"], message["fields"]
    if not natural(message["version"]) or message["version"] != 1 or not natural(message["id"]):
        raise ValueError("invalid version or id")
    if kind not in KINDS or not isinstance(fields, dict) or not set(REQUIRED[kind]) <= fields.keys():
        raise ValueError("unknown kind or missing required fields")
    pairs = []
    for key, value in fields.items():
        if key in FIELDS:
            token = FIELDS.index(key)
        elif isinstance(key, str) and key.startswith("x-") and len(key) > 2:
            token = key
        else:
            raise ValueError("unknown field")
        if key in ("x", "y") and type(value) is not int:
            raise ValueError("integer coordinate required")
        if key == "confidence" and (type(value) not in (int, float) or not 0 <= value <= 1):
            raise ValueError("confidence outside [0, 1]")
        if key == "context" and not natural(value):
            raise ValueError("invalid context")
        if key == "versions" and not (isinstance(value, list) and value and all(map(natural, value))):
            raise ValueError("invalid version list")
        if key in ("action", "subject", "sender", "state", "detail", "media", "content") and not isinstance(value, str):
            raise ValueError("expected string field")
        pairs.append([token, canonical(value)])
    pairs.sort(key=lambda p: (isinstance(p[0], str), p[0]))
    body = MAGIC + msgspec.msgpack.encode([message["id"], KINDS.index(kind), pairs])
    if len(body) + 4 > LIMIT:
        raise ValueError("frame too large")
    return body + struct.pack(">I", zlib.crc32(body))


def decode(frame: bytes) -> Message:
    """Reject malformed, noncanonical, corrupt and unknown-version frames."""
    if not 7 <= len(frame) <= LIMIT or not frame.startswith(MAGIC):
        raise ValueError("unsupported frame")
    if zlib.crc32(frame[:-4]) != int.from_bytes(frame[-4:], "big"):
        raise ValueError("CRC mismatch")
    try:
        ident, kind, pairs = msgspec.msgpack.decode(frame[3:-4])
        fields = {FIELDS[k] if type(k) is int else k: v for k, v in pairs}
        message = dict(version=1, id=ident, kind=KINDS[kind], fields=fields)
        if encode(message) != frame:
            raise ValueError("noncanonical frame")
        return message
    except (IndexError, TypeError, KeyError, msgspec.DecodeError, RecursionError) as exc:
        raise ValueError("malformed body") from exc
