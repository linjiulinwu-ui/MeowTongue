"""Versioned, isolated one-call cues carried by unpitched cat recordings."""

from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
import wave

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

from .meow_compact import RATE, gentle_voice
from .modem import write_wav

PROFILE = "single-meow/1"
CUES = MappingProxyType({"check-in": 3, "acknowledged": 6, "repeat": 7, "wait": 4})
SEND_GAIN = 0.42
SEND_FADE = RATE * 30 // 1000
LEAD_SAMPLES = RATE // 10
TAIL_SAMPLES = RATE // 8
MAX_SECONDS = 3
WINDOW_SIZE = RATE // 50
HOP = RATE // 100
FFT_SIZE = 1024
WINDOW = np.hanning(WINDOW_SIZE)
VOICE_BAND = (np.fft.rfftfreq(FFT_SIZE, 1 / RATE) >= 180) & (np.fft.rfftfreq(FFT_SIZE, 1 / RATE) <= 3300)
MIN_SCORE = 0.86
MIN_MARGIN = 0.10
MIN_COVERAGE = 0.88

Spectrogram = NDArray[np.float64]


def write_cue(cue: str, path: Path) -> None:
    """Write exactly one gentle original-speed cat call with silence at the edges."""
    if cue not in CUES:
        raise ValueError(f"unknown {PROFILE} cue: {cue}")
    call = gentle_voice(CUES[cue]).astype(float)
    fade = np.sin(np.linspace(0, np.pi / 2, SEND_FADE)) ** 2
    call[:SEND_FADE] *= fade
    call[-SEND_FADE:] *= fade[::-1]
    samples = np.pad(np.rint(call * SEND_GAIN).astype("<i2"), (LEAD_SAMPLES, TAIL_SAMPLES))
    write_wav(path, samples, rate=RATE)


def _spectrum(samples: NDArray) -> Spectrogram:
    half = WINDOW_SIZE // 2
    windows = sliding_window_view(np.pad(samples, (half, half)), WINDOW_SIZE)[::HOP]
    return np.abs(np.fft.rfft(windows * WINDOW, n=FFT_SIZE)[:, VOICE_BAND])


@lru_cache(maxsize=1)
def _templates() -> dict[str, Spectrogram]:
    templates = {cue: _spectrum(gentle_voice(asset)) ** .8 for cue, asset in CUES.items()}
    return {cue: template / np.linalg.norm(template) for cue, template in templates.items()}


def _scores(spectrum: Spectrogram) -> dict[str, float]:
    energy = np.r_[0, np.cumsum(np.einsum("ij,ij->i", spectrum, spectrum))]
    if energy[-1] == 0:
        return {}
    features = spectrum ** .8
    squared = np.r_[0, np.cumsum(np.einsum("ij,ij->i", features, features))]
    scores = {}
    for cue, template in _templates().items():
        length = len(template)
        if length > len(features):
            continue
        coverage = energy[length:] - energy[:-length]
        starts = np.flatnonzero(coverage >= energy[-1] * MIN_COVERAGE)
        if starts.size:
            candidates = sliding_window_view(features, length, axis=0)[starts]
            dots = np.einsum("ift,tf->i", candidates, template)
            norms = np.sqrt(squared[starts + length] - squared[starts])
            scores[cue] = float(np.max(dots / norms))
    return scores


def read_cue(path: Path) -> str:
    """Decode one isolated WAV cue or raise ValueError on an uncertain match."""
    with wave.open(str(path), "rb") as wav:
        channels, rate, frames = wav.getnchannels(), wav.getframerate(), wav.getnframes()
        if channels not in (1, 2) or wav.getsampwidth() != 2 or not 8000 <= rate <= 48000:
            raise ValueError("expected mono or stereo PCM16 WAV at 8–48 kHz")
        if not 0 < frames <= MAX_SECONDS * rate:
            raise ValueError(f"expected an isolated {PROFILE} capture of at most {MAX_SECONDS} seconds")
        raw = wav.readframes(frames)
    if len(raw) != 2 * channels * frames:
        raise ValueError("truncated cue WAV")
    samples = np.frombuffer(raw, dtype="<i2").reshape(-1, channels).mean(axis=1)
    if rate != RATE:
        positions = np.arange((frames * RATE + rate // 2) // rate) * (rate / RATE)
        samples = np.interp(positions, np.arange(frames), samples)
    scores = sorted(_scores(_spectrum(samples)).items(), key=lambda item: item[1], reverse=True)
    if not scores:
        raise ValueError(f"no {PROFILE} cue recognized")
    cue, score = scores[0]
    runner_up = scores[1][1] if len(scores) > 1 else 0.0
    if score < MIN_SCORE or score - runner_up < MIN_MARGIN:
        raise ValueError(f"no {PROFILE} cue recognized")
    return cue
