"""Incremental receiver for continuous mono PCM without a growing recording."""
from dataclasses import dataclass, field
from math import ceil

import numpy as np

from .meow_compact import (
    COMPACT_PROFILES, NATURAL_CLOCK_SCALES, RATE, SYNC_STEP, CapturedFrame, FrameLayout, MeowProfile,
    _alphabet, _sync_offsets, _sync_shifts, decode_body, header_slots, read_layout, recognize_slot,
)

BLOCK_SECONDS = .25
SEARCH_MARGIN = 6 * SYNC_STEP
PREAMBLE_SAMPLES = 2 * max(profile.slot for profile in COMPACT_PROFILES.values())
MAX_OPENINGS = 12


class _Resampler:
    """Linear conversion with a continuous sample clock across uneven blocks."""

    def __init__(self, rate: int, *, target: int = RATE) -> None:
        if not 8000 <= rate <= 48000:
            raise ValueError("input rate must be between 8000 and 48000 Hz")
        if target <= 0:
            raise ValueError("output rate must be positive")
        self.rate = rate
        self.target = target
        self.received = 0
        self.emitted = 0
        self.last: np.int16 | None = None

    def feed(self, pcm: np.ndarray) -> np.ndarray:
        if self.rate == self.target or not pcm.size:
            return pcm
        start = self.received
        self.received += pcm.size
        if self.last is not None:
            pcm = np.concatenate(([self.last], pcm))
            start -= 1
        self.last = pcm[-1]
        end = ((self.received - 1) * self.target) // self.rate + 1
        positions = np.arange(self.emitted, end, dtype=np.int64) * self.rate - start * self.target
        self.emitted = end
        data = np.interp(positions / self.target, np.arange(pcm.size), pcm)
        return np.rint(data).astype("<i2")

    def finish(self) -> np.ndarray:
        end = self.received * self.target // self.rate
        tail = np.full(max(0, end - self.emitted), self.last or 0, dtype="<i2")
        self.emitted = end
        return tail


@dataclass
class _Candidate:
    carrier: str
    profile: MeowProfile
    start: int
    scale: float
    symbols: list[int | None] = field(default_factory=list)
    layout: FrameLayout | None = None
    elapsed: int = 0

    @property
    def next_position(self) -> float:
        return self.start + self.elapsed * self.scale

    @property
    def next_sample(self) -> int:
        return int(self.next_position)

    def advance(self, audio: np.ndarray, base: int, references: np.ndarray) -> CapturedFrame | None:
        window = self.profile.analysis_samples
        while True:
            position = self.next_position
            if self.layout is not None and len(self.symbols) == self.layout.total_slots:
                end = round(position)
                if end > base + audio.size:
                    return None
                packet = decode_body(self.symbols[self.layout.header_slots:], self.layout, self.profile)
                return CapturedFrame(self.start / RATE, end / RATE, self.carrier, packet)
            stop = ceil(position + (window - 1) * self.scale) + 1
            if stop > base + audio.size:
                return None
            first = int(position)
            offset = first - base
            assert offset >= 0
            samples = audio[offset:stop - base]
            if self.scale != 1.0:
                grid = position - first + np.arange(window, dtype=float) * self.scale
                samples = np.interp(grid, np.arange(samples.size), samples)
            symbol = recognize_slot(samples, self.profile, references)
            index = len(self.symbols)
            if index < 2 and symbol != self.profile.preamble[index]:
                raise ValueError("candidate preamble does not match")
            self.symbols.append(symbol)
            self.elapsed += self.profile.call_samples(symbol)
            if self.layout is None and len(self.symbols) == header_slots(self.profile):
                self.layout = read_layout(self.symbols.__getitem__, self.profile)


class LiveDecoder:
    """Take PCM16 blocks and report verified messages as soon as they are complete."""

    def __init__(self, rate: int = RATE) -> None:
        self._resampler = _Resampler(rate)
        self._audio = np.empty(0, dtype="<i2")
        self._base = self._search = self._confirmed_end = 0
        self._origin: int | None = 0
        self._candidates: list[_Candidate] = []
        self._references = {carrier: _alphabet(profile) for carrier, profile in COMPACT_PROFILES.items()}
        self._finished = False

    @property
    def buffered_samples(self) -> int:
        """Retained 24 kHz PCM between calls. Pending frames also keep decoded symbols."""
        return self._audio.size

    def discontinuity(self) -> None:
        """Discard pending alignment after a capture device reports dropped input."""
        self._base += self._audio.size
        self._audio = np.empty(0, dtype="<i2")
        self._search = self._confirmed_end = self._base
        self._origin = self._base
        self._candidates.clear()
        self._resampler = _Resampler(self._resampler.rate)

    def feed(self, pcm: np.ndarray) -> list[CapturedFrame]:
        if self._finished:
            raise ValueError("receiver already finished")
        if pcm.ndim != 1 or pcm.dtype.kind != "i" or pcm.dtype.itemsize != 2:
            raise ValueError("expected mono PCM16 samples")
        results = []
        step = int(self._resampler.rate * BLOCK_SECONDS)
        for offset in range(0, pcm.size, step):
            block = self._resampler.feed(pcm[offset:offset + step])
            self._audio = np.concatenate((self._audio, block))
            results.extend(self._process())
        return results

    def finish(self) -> list[CapturedFrame]:
        if self._finished:
            return []
        self._finished = True
        self._audio = np.concatenate((self._audio, self._resampler.finish()))
        results = self._process(final=True)
        self._candidates.clear()
        self._audio = np.empty(0, dtype="<i2")
        return results

    def _find_candidates(self, end: int, final: bool) -> None:
        # Keep right-hand context for peak selection and overlap neighboring search windows.
        last = end if final else end - PREAMBLE_SAMPLES - SEARCH_MARGIN
        if last < self._search:
            return
        first = max(self._base, self._search - SEARCH_MARGIN)
        head = self._audio[first - self._base:]
        for name, profile in COMPACT_PROFILES.items():
            slots, _ = self._references[name]
            offsets = _sync_offsets(head, slots, profile, limit=None)
            shifts = _sync_shifts(profile)
            starts = set()
            for offset in offsets:
                absolute = first + offset
                if self._search <= absolute <= last:
                    starts.update(max(self._base, absolute + shift) for shift in shifts)
            if self._origin is not None:
                starts.add(self._origin)
            scales = NATURAL_CLOCK_SCALES if profile.natural else (1.0,)
            self._candidates.extend(
                _Candidate(name, profile, start, scale) for start in sorted(starts)
                if start >= self._confirmed_end - 2 * SYNC_STEP
                for scale in scales
            )
        self._origin = None
        # Keep the same 10 ms reference grid despite nonuniform input blocks.
        self._search += ((last - self._search) // SYNC_STEP + 1) * SYNC_STEP

    def _process(self, *, final: bool = False) -> list[CapturedFrame]:
        self._find_candidates(self._base + self._audio.size, final)
        active: dict[tuple[str, int], list[_Candidate]] = {}
        result = []
        for candidate in sorted(self._candidates, key=lambda item: item.start):
            if candidate.start < self._confirmed_end - 2 * SYNC_STEP:
                continue
            _, references = self._references[candidate.carrier]
            try:
                frame = candidate.advance(self._audio, self._base, references)
            except ValueError:
                continue
            if frame is None:
                active.setdefault((candidate.carrier, candidate.start), []).append(candidate)
            else:
                self._confirmed_end = round(candidate.next_position)
                result.append(frame)
        openings = [group for (_, start), group in active.items() if start >= self._confirmed_end - 2 * SYNC_STEP]
        # Keep complete clocks together, favouring openings with a valid frame header.
        openings.sort(key=lambda group: (any(item.layout is not None for item in group), group[0].start))
        self._candidates = [item for group in openings[-MAX_OPENINGS:] for item in group]
        keep_from = min([self._search - SEARCH_MARGIN, *(item.next_sample for item in self._candidates)])
        if keep_from > self._base:
            discard = keep_from - self._base
            self._audio = self._audio[discard:].copy()
            self._base = keep_from
        return result
