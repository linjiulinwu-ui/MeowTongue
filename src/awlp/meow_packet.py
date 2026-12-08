"""Stream the complete AWLP v1 frame through the four recorded meows."""
from pathlib import Path
import wave

import numpy as np

from . import codec
from .meow import NOTE, RATE, hear_symbols, sing_symbols

HEADER = (2, 3)
SHIFTS = (6, 4, 2, 0)
BATCH_BYTES = 16


def byte_symbols(byte: int) -> tuple[int, ...]:
    return tuple((byte >> shift) & 3 for shift in SHIFTS)


def write_packet(message: codec.Message, path: Path) -> None:
    """Encode a semantic message as a complete mono PCM WAV."""
    payload = codec.encode(message)
    samples = (len(HEADER) + len(SHIFTS) * len(payload)) * NOTE
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, samples, "NONE", ""))
        wav.writeframesraw(sing_symbols(HEADER).tobytes())
        for offset in range(0, len(payload), BATCH_BYTES):
            batch = payload[offset:offset + BATCH_BYTES]
            symbols = tuple(symbol for byte in batch for symbol in byte_symbols(byte))
            wav.writeframesraw(sing_symbols(symbols).tobytes())


def _read_symbols(wav: wave.Wave_read, count: int) -> tuple[int, ...]:
    raw = wav.readframes(count * NOTE)
    if len(raw) != 2 * count * NOTE:
        raise ValueError("truncated packet")
    return hear_symbols(np.frombuffer(raw, dtype="<i2"))


def read_packet(path: Path) -> codec.Message:
    """Decode one WAV, including canonical framing and CRC validation."""
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("expected mono 24 kHz PCM16 WAV")
        count, partial = divmod(wav.getnframes(), NOTE)
        length, extra = divmod(count - len(HEADER), len(SHIFTS))
        if partial or extra or not 7 <= length <= codec.LIMIT:
            raise ValueError("invalid packet duration")
        if _read_symbols(wav, len(HEADER)) != HEADER:
            raise ValueError("unrecognized packet header")
        payload = bytearray()
        for offset in range(0, length, BATCH_BYTES):
            size = min(BATCH_BYTES, length - offset)
            symbols = _read_symbols(wav, size * len(SHIFTS))
            for start in range(0, len(symbols), len(SHIFTS)):
                group = symbols[start:start + len(SHIFTS)]
                payload.append(sum(symbol << shift for symbol, shift in zip(group, SHIFTS, strict=True)))
    return codec.decode(bytes(payload))
