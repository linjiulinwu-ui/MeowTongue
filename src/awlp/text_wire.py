"""Lossless compact envelopes for AWLP v1 UTF-8 text messages."""
from . import codec, han_text
from .speech import MEDIA

CONTEXT = 1
UTF16 = 2
HAN = 4


def encode(message: codec.Message, canonical_frame: bytes, *, han: bool = False) -> tuple[bytes, ...]:
    """Return lossless text options when no fields would be lost."""
    fields = message["fields"]
    if (message["kind"] != "data" or fields.get("media") != MEDIA
            or fields.keys() - {"media", "content", "context"}):
        return ()
    flags = CONTEXT if "context" in fields else 0
    identifiers = message["id"].to_bytes(4, "big")
    if flags:
        identifiers += fields["context"].to_bytes(4, "big")
    checksum = canonical_frame[-4:]
    text = fields["content"]
    choices = (bytes([flags]) + identifiers + text.encode("utf-8") + checksum,
               bytes([flags | UTF16]) + identifiers + text.encode("utf-16-le") + checksum)
    if han:
        return (*choices, bytes([flags | HAN]) + identifiers + han_text.encode(text) + checksum)
    return choices


def decode(payload: bytes) -> codec.Message:
    """Restore the message and verify the CRC of its canonical AWLP frame."""
    if not 9 <= len(payload) <= codec.LIMIT:
        raise ValueError("invalid compact text length")
    flags = payload[0]
    if flags & ~(CONTEXT | UTF16 | HAN) or (flags & UTF16 and flags & HAN):
        raise ValueError("invalid compact text flags")
    start = 9 if flags & CONTEXT else 5
    if len(payload) < start + 4:
        raise ValueError("truncated compact text context")
    raw = payload[start:-4]
    text = han_text.decode(raw) if flags & HAN else raw.decode("utf-16-le" if flags & UTF16 else "utf-8")
    fields = {"media": MEDIA, "content": text}
    if flags & CONTEXT:
        fields["context"] = int.from_bytes(payload[5:9], "big")
    message = dict(version=1, id=int.from_bytes(payload[1:5], "big"), kind="data", fields=fields)
    if codec.encode(message)[-4:] != payload[-4:]:
        raise ValueError("compact text CRC mismatch")
    return message
