"""Aligned mono PCM16 BFSK transport shared by every payload format."""
import math
import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

RATE = 8000
WIDTH = 32
MAX_BYTES = 16384
FREQUENCIES = (1000, 2000)
PHASE = 2 * np.pi * np.arange(WIDTH)[:, None] * FREQUENCIES / RATE
TONES = np.sin(PHASE).T
BASIS = np.exp(-1j * PHASE)
PCM = NDArray[np.int16]


def modulate(data: bytes) -> PCM:
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("invalid payload length")
    bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8))
    return np.rint(12000 * TONES[bits]).astype("<i2").ravel()


def demodulate(samples: PCM) -> bytes:
    if samples.ndim != 1 or not 0 < samples.size <= MAX_BYTES * WIDTH * 8 or samples.size % (8 * WIDTH):
        raise ValueError("expected whole bytes of aligned symbols")
    symbols = samples.reshape(-1, WIDTH)
    # Chunk the correlations to bound working memory for long captures.
    bits = np.empty(len(symbols), dtype=np.uint8)
    for start in range(0, len(bits), 2048):
        window = symbols[start:start + 2048]
        energy = np.abs(window @ BASIS)
        bits[start:start + len(window)] = energy[:, 1] > energy[:, 0]
    return np.packbits(bits).tobytes()


def noisy(samples: PCM, snr_db: float, rng: np.random.Generator) -> PCM:
    if not math.isfinite(snr_db) or abs(snr_db) > 200:
        raise ValueError("SNR must be finite and within +/-200 dB")
    signal = samples.astype(float)
    sigma = np.sqrt(np.mean(signal**2) * 10**(-snr_db / 10))
    return np.clip(np.rint(signal + rng.normal(0, sigma, signal.size)), -32768, 32767).astype("<i2")


def write_wav(path: Path, samples: PCM, *, rate: int = RATE) -> None:
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        f.writeframes(samples.astype("<i2", copy=False).tobytes())


def read_wav(path: Path) -> PCM:
    with wave.open(str(path), "rb") as f:
        size = f.getnframes()
        if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, RATE):
            raise ValueError("expected mono 8 kHz PCM16")
        if not 0 < size <= MAX_BYTES * WIDTH * 8 or size % (WIDTH * 8):
            raise ValueError("invalid capture length")
        raw = f.readframes(size)
        if len(raw) != 2 * size:
            raise ValueError("truncated WAV")
        return np.frombuffer(raw, dtype="<i2")
