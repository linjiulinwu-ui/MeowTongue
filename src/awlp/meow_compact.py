"""AWLP packets carried by recorded cat calls."""
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import wave
import zlib

import numpy as np

from . import codec, logic_session_wire, logic_wire, meow_fec, text_wire
from .meow import RATE, VOICES, _read_voice

SPEEDS = (0.88, 0.96, 1.04, 1.12)
SYNC_STEP = RATE // 100
SYNC_SHIFTS = (0, -SYNC_STEP // 2, SYNC_STEP // 2)
RHYTHM_SYNC_SHIFTS = (*SYNC_SHIFTS, -SYNC_STEP, SYNC_STEP)
SCAN_BLOCK = RATE * 12
FRAME_WINDOW = 1200
WINDOW = np.hanning(FRAME_WINDOW)
TEXT_RAW, TEXT_ZLIB = 6, 7
DENSE_RAW, DENSE_ZLIB = 8, 9
BINDINGS_RAW, BINDINGS_ZLIB = 10, 11
QUESTION_RAW, QUESTION_ZLIB = 12, 13
SESSION_RAW, SESSION_ZLIB = 14, 15
NATURAL_CALLS = 8
NATURAL_CLOCK_SCALES = (1.0, 0.9999, 1.0001, 0.9998, 1.0002)
GENTLE_CUTOFF = 1900
GENTLE_HALF_TAPS = 120
GENTLE_ORIGINAL_GAIN = .12
GENTLE_PEAK = 6000
RHYTHM_RESCUE_POWER = .8
BRIEF_FADE = RATE // 40
BRIEF_EXCERPT = 420 * RATE // 1000


@dataclass(frozen=True)
class MeowProfile:
    slot: int
    excerpt: int
    starts: tuple[int, ...]
    offsets: tuple[int, ...]
    preamble: tuple[int, int]
    compact_sense_ids: bool = False
    protected: bool = False
    natural: bool = False
    gentle: bool = False
    decision_samples: int = 0
    tail_guard: int = 0

    @property
    def analysis_samples(self) -> int:
        return self.decision_samples or self.slot

    def call_samples(self, symbol: int | None) -> int:
        if not self.decision_samples:
            return self.slot
        if symbol is None:
            raise ValueError("a variable-length call must be recognized")
        recording, timing = divmod(symbol, len(self.offsets))
        length = _natural_lengths()[recording] + self.offsets[timing] + self.tail_guard
        return (length + SYNC_STEP - 1) // SYNC_STEP * SYNC_STEP


@dataclass(frozen=True)
class CapturedFrame:
    """A validated frame and its estimated extent in a recording."""

    start_seconds: float
    end_seconds: float
    carrier: str
    message: codec.Message


@dataclass(frozen=True)
class FrameLayout:
    header_slots: int
    payload_symbols: int
    total_slots: int
    control: int


STANDARD = MeowProfile(22_080, 14_400, (960, 8_640, 2_640, 480), (0, 1440, 2880, 4320), (63, 0))
SHORT = MeowProfile(14_160, 9_120, (600, 13_200, 2_400, 600), (0, 960, 1920, 2880), (3, 60),
                    compact_sense_ids=True)
PROTECTED = replace(SHORT, preamble=(12, 50), protected=True)
NATURAL = MeowProfile(37_920, 0, (), tuple(range(0, 7680, 960)), (49, 60),
                      compact_sense_ids=True, natural=True)
GENTLE = replace(NATURAL, preamble=(25, 57), gentle=True)
RHYTHM = replace(GENTLE, slot=35_520, offsets=tuple(range(0, 5760, 720)), preamble=(57, 25),
                 decision_samples=16_320, tail_guard=720)
BRIEF = replace(RHYTHM, slot=BRIEF_EXCERPT + RHYTHM.offsets[-1] + RHYTHM.tail_guard,
                excerpt=BRIEF_EXCERPT, starts=(0,) * NATURAL_CALLS, preamble=(10, 52), decision_samples=0)
PROTECTED_BRIEF = replace(BRIEF, preamble=(43, 17), protected=True)
COMPACT_PROFILES = {"meow": STANDARD, "short-meow": SHORT, "protected-meow": PROTECTED,
                    "natural-meow": NATURAL, "gentle-meow": GENTLE, "rhythmic-meow": RHYTHM,
                    "brief-meow": BRIEF, "protected-brief-meow": PROTECTED_BRIEF}
_VOICE_PROFILES = {PROTECTED: SHORT, PROTECTED_BRIEF: BRIEF}
SLOT = STANDARD.slot


@lru_cache(maxsize=len(COMPACT_PROFILES))
def _window_indices(size: int) -> np.ndarray:
    starts = np.arange(0, size - FRAME_WINDOW + 1, 480)
    return starts[:, None] + np.arange(FRAME_WINDOW)


def _feature(slot: np.ndarray, *, power: float = 1.0) -> np.ndarray:
    windows = slot[_window_indices(slot.size)] * WINDOW
    spectrum = np.abs(np.fft.rfft(windows, n=2048))[:, 18:256]
    if power != 1.0:
        spectrum = spectrum ** power
    feature = spectrum.ravel()
    return feature / max(np.linalg.norm(feature), 1)


def gentle_voice(index: int) -> np.ndarray:
    """Render one quieter, softened recording at its source speed and length."""
    original = _read_voice(index).astype(float)
    taps = np.arange(-GENTLE_HALF_TAPS, GENTLE_HALF_TAPS + 1)
    nyquist_fraction = 2 * GENTLE_CUTOFF / RATE
    kernel = np.sinc(nyquist_fraction * taps) * np.hanning(taps.size)
    kernel /= kernel.sum()
    filtered = np.convolve(original, kernel, mode="same")
    blended = GENTLE_ORIGINAL_GAIN * original + (1 - GENTLE_ORIGINAL_GAIN) * filtered
    fade = np.linspace(0, 1, GENTLE_HALF_TAPS)
    blended[:fade.size] *= fade
    blended[-fade.size:] *= fade[::-1]
    blended *= GENTLE_PEAK / np.max(np.abs(blended))
    return np.rint(blended).astype("<i2")


def brief_voice(index: int) -> np.ndarray:
    """Take the beginning of the softened call at its natural pitch and speed."""
    start = BRIEF.starts[index]
    clip = gentle_voice(index)[start:start + BRIEF.excerpt].astype(float)
    fade = np.sin(np.linspace(0, np.pi / 2, BRIEF_FADE)) ** 2
    clip[:BRIEF_FADE] *= fade
    clip[-BRIEF_FADE:] *= fade[::-1]
    return np.rint(clip).astype("<i2")


@lru_cache(maxsize=1)
def _natural_lengths() -> tuple[int, ...]:
    return tuple(_read_voice(index).size for index in range(NATURAL_CALLS))


def _clips(profile: MeowProfile) -> Iterator[np.ndarray]:
    if profile.natural:
        for index in range(NATURAL_CALLS):
            if profile == BRIEF:
                yield brief_voice(index)
            elif profile.gentle:
                yield gentle_voice(index)
            else:
                clip = _read_voice(index)
                yield np.rint(clip.astype(float) * (10_000 / 14_000)).astype("<i2")
        return
    fade = np.sin(np.linspace(0, np.pi / 2, RATE // 40)) ** 2
    for sound, start in enumerate(profile.starts):
        excerpt = VOICES[sound][start:start + profile.excerpt]
        for speed in SPEEDS:
            coordinates = np.arange(0, profile.excerpt - 1, speed)
            clip = np.interp(coordinates, np.arange(profile.excerpt), excerpt)
            clip[:fade.size] *= fade
            clip[-fade.size:] *= fade[::-1]
            clip *= 10_000 / np.max(np.abs(clip))
            yield np.rint(clip).astype("<i2")


@lru_cache(maxsize=len(COMPACT_PROFILES))
def _alphabet(profile: MeowProfile = STANDARD) -> tuple[np.ndarray, np.ndarray]:
    if base := _VOICE_PROFILES.get(profile):
        return _alphabet(base)
    slots = np.zeros((64, profile.slot), dtype="<i2")
    for voice, clip in enumerate(_clips(profile)):
        for timing, offset in enumerate(profile.offsets):
            symbol = voice * len(profile.offsets) + timing
            slots[symbol, offset:offset + clip.size] = clip
    return slots, np.stack([_feature(slot[:profile.analysis_samples]) for slot in slots])


@lru_cache(maxsize=2)
def _rescue_templates(profile: MeowProfile) -> np.ndarray:
    slots, _ = _alphabet(profile)
    return np.stack([_feature(slot[:profile.analysis_samples], power=RHYTHM_RESCUE_POWER) for slot in slots])


def _pack(raw: bytes) -> np.ndarray:
    values = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.uint16)
    high, mid, low = values.T
    groups = (high >> 2, (high & 3) << 4 | mid >> 4, (mid & 15) << 2 | low >> 6, low & 63)
    return np.column_stack(groups).astype(np.uint8).ravel()


def _unpack(symbols: np.ndarray) -> bytes:
    a, b, c, d = symbols.reshape(-1, 4).T
    return np.column_stack((a << 2 | b >> 4, b << 4 | c >> 2, c << 6 | d)).tobytes()


def _payload(message: codec.Message, symbolic: bool, profile: MeowProfile,
             word_ids: bool, compact_text: bool, dense_logic: bool = False,
             compact_bindings: bool = False, compact_questions: bool = False,
             han_text: bool = False, compact_turns: bool = False, compact_open: bool = False,
             packed_questions: bool = False, packed_replies: bool = False,
             compact_session: bool = False) -> tuple[int, bytes]:
    frame = codec.encode(message)
    body = frame[len(codec.MAGIC):]
    choices = [(0, body), (1, zlib.compress(body))]
    if symbolic and (logical := logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids)) is not None:
        choices += [(2, logical), (3, zlib.compress(logical))]
    if symbolic and (word_ids or dense_logic):
        indexed = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids, word_ids=True)
        if indexed is not None:
            choices += [(4, indexed), (5, zlib.compress(indexed))]
    if symbolic and dense_logic:
        dense = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids, dense_words=True)
        if dense is not None:
            choices.extend(((DENSE_RAW, dense), (DENSE_ZLIB, zlib.compress(dense))))
    if symbolic and compact_turns:
        turns = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids,
                                  dense_words=True, compact_turns=True)
        if turns is not None:
            choices.extend(((DENSE_RAW, turns), (DENSE_ZLIB, zlib.compress(turns))))
    if symbolic and compact_open:
        opening = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids,
                                    dense_words=True, compact_open=True)
        if opening is not None:
            choices.extend(((DENSE_RAW, opening), (DENSE_ZLIB, zlib.compress(opening))))
    if symbolic and (compact_bindings or packed_replies):
        packed = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids, compact_bindings=True)
        if packed is not None:
            choices.extend(((BINDINGS_RAW, packed), (BINDINGS_ZLIB, zlib.compress(packed))))
    if symbolic and packed_replies:
        reply = logic_wire.encode(message, frame, compact_turns=compact_turns, packed_replies=True)
        if reply is not None:
            choices.extend(((BINDINGS_RAW, reply), (BINDINGS_ZLIB, zlib.compress(reply))))
    if symbolic and (compact_questions or packed_questions):
        question = logic_wire.encode(message, frame, sense_ids=profile.compact_sense_ids, compact_questions=True)
        if question is not None:
            choices.extend(((QUESTION_RAW, question), (QUESTION_ZLIB, zlib.compress(question))))
    if symbolic and packed_questions:
        scoped = logic_wire.encode(message, frame, packed_questions=True)
        if scoped is not None:
            choices.extend(((QUESTION_RAW, scoped), (QUESTION_ZLIB, zlib.compress(scoped))))
    if symbolic and compact_session:
        session = logic_session_wire.encode(message, frame, sense_ids=profile.compact_sense_ids)
        if session is not None:
            choices.extend(((SESSION_RAW, session), (SESSION_ZLIB, zlib.compress(session))))
    if compact_text or han_text:
        for text in text_wire.encode(message, frame, han=han_text):
            choices.extend(((TEXT_RAW, text), (TEXT_ZLIB, zlib.compress(text))))
    # Prefer the original wire format when alternatives occupy the same slot count.
    return min(choices, key=lambda choice: ((len(choice[1]) + 2) // 3, choice[0]))


def compact_symbols(message: codec.Message, *, symbolic: bool = True,
                    profile: MeowProfile = STANDARD, word_ids: bool = False,
                    compact_text: bool = False, dense_logic: bool = False,
                    compact_bindings: bool = False, compact_questions: bool = False,
                    han_text: bool = False, compact_turns: bool = False, compact_open: bool = False,
                    packed_questions: bool = False, packed_replies: bool = False,
                    compact_session: bool = False) -> tuple[int, ...]:
    """Compile the existing preamble, header, payload and parity into acoustic symbols."""
    encoding, payload = _payload(message, symbolic, profile, word_ids, compact_text, dense_logic,
                                 compact_bindings, compact_questions, han_text, compact_turns, compact_open,
                                 packed_questions, packed_replies, compact_session)
    padding = -len(payload) % 3
    control = padding + 3 * encoding
    groups = (len(payload) + padding) // 3
    header = [control, groups >> 6, groups & 63]
    data = _pack(payload + bytes(padding))
    if profile.protected:
        header = meow_fec.protect_group(header)
        data = np.asarray(meow_fec.protect_payload(data.tolist()), dtype=np.uint8)
    return (*profile.preamble, *header, *map(int, data))


def symbols_pcm(symbols: Sequence[int], profile: MeowProfile) -> Iterator[bytes]:
    """Render a validated symbol sequence as mono PCM16LE at 24 kHz."""
    slots, _ = _alphabet(profile)
    for start in range(0, len(symbols), 32):
        block = list(symbols[start:start + 32])
        if profile.decision_samples:
            yield b"".join(slots[code, :profile.call_samples(code)].tobytes() for code in block)
        else:
            yield slots[block].tobytes()


def compact_pcm(message: codec.Message, *, symbolic: bool = True,
                profile: MeowProfile = STANDARD, word_ids: bool = False,
                compact_text: bool = False, dense_logic: bool = False,
                compact_bindings: bool = False, compact_questions: bool = False,
                han_text: bool = False, compact_turns: bool = False, compact_open: bool = False,
                packed_questions: bool = False, packed_replies: bool = False,
                compact_session: bool = False) -> Iterator[bytes]:
    """Emit mono PCM16LE blocks of recorded cat calls at 24 kHz."""
    symbols = compact_symbols(message, symbolic=symbolic, profile=profile, word_ids=word_ids,
                              compact_text=compact_text, dense_logic=dense_logic, compact_bindings=compact_bindings,
                              compact_questions=compact_questions, han_text=han_text, compact_turns=compact_turns,
                              compact_open=compact_open, packed_questions=packed_questions,
                              packed_replies=packed_replies, compact_session=compact_session)
    yield from symbols_pcm(symbols, profile)


def _write_pcm_wav(path: Path, blocks: Iterator[bytes]) -> None:
    first = next(blocks)
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        wav.writeframesraw(first)
        for block in blocks:
            wav.writeframesraw(block)


def write_compact(message: codec.Message, path: Path, *, symbolic: bool = True,
                  profile: MeowProfile = STANDARD, word_ids: bool = False,
                  compact_text: bool = False, dense_logic: bool = False,
                  compact_bindings: bool = False, compact_questions: bool = False,
                  han_text: bool = False, compact_turns: bool = False, compact_open: bool = False,
                  packed_questions: bool = False, packed_replies: bool = False,
                  compact_session: bool = False) -> None:
    """Write an AWLP message as cat calls, taking the shortest supported encoding."""
    blocks = compact_pcm(message, symbolic=symbolic, profile=profile, word_ids=word_ids,
                         compact_text=compact_text, dense_logic=dense_logic, compact_bindings=compact_bindings,
                         compact_questions=compact_questions, han_text=han_text, compact_turns=compact_turns,
                         compact_open=compact_open, packed_questions=packed_questions, packed_replies=packed_replies,
                         compact_session=compact_session)
    _write_pcm_wav(path, blocks)


def _recognize(samples: np.ndarray, references: np.ndarray, *, power: float = 1.0) -> int:
    feature = _feature(samples, power=power)
    scores = np.einsum("ij,j->i", references, feature)
    ranked = np.argsort(scores)
    best, second = ranked[-1], ranked[-2]
    if scores[best] < 0.78 or scores[best] - scores[second] < 0.025:
        raise ValueError("could not distinguish a compact meow")
    return int(best)


def _samples(wav: wave.Wave_read, start: float, count: int, step: float = 1.0) -> np.ndarray:
    rate, channels = wav.getframerate(), wav.getnchannels()
    positions = (start + np.arange(count, dtype=float) * step) * (rate / RATE)
    first = int(positions[0])
    if first >= wav.getnframes() or positions[-1] >= wav.getnframes():
        raise ValueError("truncated compact meow")
    wav.setpos(first)
    needed = min(int(np.ceil(positions[-1])) + 1, wav.getnframes()) - first
    raw = wav.readframes(needed)
    if len(raw) != 2 * channels * needed:
        raise ValueError("truncated compact meow")
    samples = np.frombuffer(raw, dtype="<i2")
    if channels == 2:
        samples = samples.reshape(-1, 2).mean(axis=1)
    if rate == RATE and step == 1.0 and positions[0] == first:
        return samples
    return np.interp(positions - first, np.arange(needed), samples)


def _envelope(samples: np.ndarray) -> np.ndarray:
    count = len(samples) // SYNC_STEP * SYNC_STEP
    chunks = samples[:count].astype(float).reshape(-1, SYNC_STEP)
    return np.linalg.norm(chunks, axis=1)


def _sync_offsets(head: np.ndarray, slots: np.ndarray, profile: MeowProfile, *,
                  limit: int | None = 4) -> list[int]:
    received = _envelope(head)
    known = _envelope(np.concatenate([slots[code, :profile.call_samples(code)] for code in profile.preamble]))
    if received.size < known.size:
        return []
    power = np.correlate(received**2, np.ones(known.size), mode="valid")
    scores = np.correlate(received, known, mode="valid")
    scores /= np.linalg.norm(known) * np.sqrt(np.maximum(power, 1))
    offsets = []
    for _ in range(scores.size if limit is None else limit):
        best = int(scores.argmax())
        if scores[best] < .80:
            break
        offsets.append(best * SYNC_STEP)
        scores[max(0, best - 6):best + 7] = 0
    return offsets


def _sync_shifts(profile: MeowProfile) -> tuple[int, ...]:
    return RHYTHM_SYNC_SHIFTS if _VOICE_PROFILES.get(profile, profile) in (RHYTHM, BRIEF) else SYNC_SHIFTS


def header_slots(profile: MeowProfile) -> int:
    return 5 + (meow_fec.CHECKS if profile.protected else 0)


def read_layout(read_symbol: Callable[[int], int | None], meow: MeowProfile) -> FrameLayout:
    if (read_symbol(0), read_symbol(1)) != meow.preamble:
        raise ValueError("invalid compact meow preamble")
    data_start = header_slots(meow)
    header = [read_symbol(index) for index in range(2, data_start)]
    if meow.protected:
        header = meow_fec.recover_group(header)
    control, high, low = map(int, header)
    if not 0 <= control < 3 * (SESSION_ZLIB + 1):
        raise ValueError("invalid compact meow control")
    groups = (high << 6) | low
    symbol_count = 4 * groups
    if not 1 <= groups <= (codec.LIMIT - len(codec.MAGIC) + 2) // 3:
        raise ValueError("invalid compact meow length")
    body_length = meow_fec.protected_length(symbol_count) if meow.protected else symbol_count
    return FrameLayout(data_start, symbol_count, data_start + body_length, control)


def decode_body(body: list[int | None], layout: FrameLayout, meow: MeowProfile) -> codec.Message:
    if meow.protected:
        body = meow_fec.recover_payload(body, layout.payload_symbols)
    values = np.asarray(body, dtype=np.uint8)
    payload = _unpack(values)
    profile, padding = divmod(layout.control, 3)
    if padding:
        if any(payload[-padding:]):
            raise ValueError("invalid compact meow padding")
        payload = payload[:-padding]
    if profile & 1:
        try:
            stream = zlib.decompressobj()
            limit = codec.LIMIT if profile >= 2 else codec.LIMIT - len(codec.MAGIC)
            payload = stream.decompress(payload, limit)
        except zlib.error as exc:
            raise ValueError("invalid compact meow compression") from exc
        if not stream.eof or stream.unused_data:
            raise ValueError("invalid compressed compact meow payload")
    if profile in (TEXT_RAW, TEXT_ZLIB):
        return text_wire.decode(payload)
    if profile in (SESSION_RAW, SESSION_ZLIB):
        return logic_session_wire.decode(payload, sense_ids=meow.compact_sense_ids)
    if profile >= 2:
        return logic_wire.decode(payload, sense_ids=meow.compact_sense_ids, word_ids=profile >= 4,
                                 dense_words=profile >= DENSE_RAW,
                                 compact_bindings=profile in (BINDINGS_RAW, BINDINGS_ZLIB),
                                 compact_questions=profile in (QUESTION_RAW, QUESTION_ZLIB))
    return codec.decode(codec.MAGIC + payload)


def _available(wav: wave.Wave_read) -> int:
    rate = wav.getframerate()
    if wav.getnchannels() not in (1, 2) or wav.getsampwidth() != 2 or not 8000 <= rate <= 48000:
        raise ValueError("expected 8–48 kHz mono or stereo PCM16 WAV")
    return wav.getnframes() * RATE // rate


def _read_at_scale(wav: wave.Wave_read, offset: int, available: int, profile: MeowProfile,
                   references: np.ndarray, scale: float) -> tuple[codec.Message, int]:
    elapsed = 0

    # The layout reader requests symbols in wire order. A rhythmic call's stride
    # is known once its prefix has identified the recording and onset.
    def read_symbol(_: int) -> int | None:
        nonlocal elapsed
        start = offset + elapsed * scale
        samples = _samples(wav, start, profile.analysis_samples, scale)
        symbol = recognize_slot(samples, profile, references)
        elapsed += profile.call_samples(symbol)
        return symbol

    layout = read_layout(read_symbol, profile)
    if round(offset + layout.total_slots * profile.analysis_samples * scale) > available:
        raise ValueError("invalid compact meow length")
    body = [read_symbol(index) for index in range(layout.header_slots, layout.total_slots)]
    end = round(offset + elapsed * scale)
    if end > available:
        raise ValueError("truncated compact meow frame")
    return decode_body(body, layout, profile), end


def _read_at(wav: wave.Wave_read, offset: int, available: int,
             profile: MeowProfile, references: np.ndarray) -> tuple[codec.Message, int]:
    if not profile.natural:
        return _read_at_scale(wav, offset, available, profile, references, 1.0)
    for scale in NATURAL_CLOCK_SCALES:
        try:
            return _read_at_scale(wav, offset, available, profile, references, scale)
        except ValueError:
            continue
    raise ValueError("no natural meow clock candidate passed CRC")


def recognize_slot(samples: np.ndarray, profile: MeowProfile, references: np.ndarray) -> int | None:
    try:
        return _recognize(samples, references)
    except ValueError:
        base = _VOICE_PROFILES.get(profile, profile)
        if base in (RHYTHM, BRIEF):
            # Speech codecs can change the balance of harmonics. Reweight the same
            # recordings and keep the normal confidence gates and full frame CRC.
            try:
                return _recognize(samples, _rescue_templates(base), power=RHYTHM_RESCUE_POWER)
            except ValueError:
                if not profile.protected:
                    raise
        elif not profile.protected:
            raise
        return None


def read_compact(path: Path, *, profile: MeowProfile = STANDARD) -> codec.Message:
    """Locate and decode one PCM WAV message, then verify its AWLP CRC."""
    slots, references = _alphabet(profile)
    with wave.open(str(path), "rb") as wav:
        available = _available(wav)
        if available < 9 * profile.analysis_samples:
            raise ValueError("compact meow capture is too short")
        head = _samples(wav, 0, min(available, SCAN_BLOCK))
        peaks = _sync_offsets(head, slots, profile)
        shifts = _sync_shifts(profile)
        for offset in dict.fromkeys([0, *(peak + shift for peak in peaks for shift in shifts)]):
            if not 0 <= offset <= available - 9 * profile.analysis_samples:
                continue
            try:
                message, _ = _read_at(wav, offset, available, profile, references)
                return message
            except ValueError:
                continue
    raise ValueError("no compact meow frame passed CRC")


def scan_compact(path: Path) -> Iterator[CapturedFrame]:
    """Find valid compact cat frames throughout a PCM WAV."""
    profiles = tuple(COMPACT_PROFILES.items())
    alphabets = [_alphabet(profile) for _, profile in profiles]
    # Overlap searches so an opening split across a block boundary keeps both calls.
    margin = 6 * SYNC_STEP
    right_margin = margin + 2 * max(profile.slot for _, profile in profiles)
    cursor = 0
    with wave.open(str(path), "rb") as wav:
        available = _available(wav)
        for left in range(0, available, SCAN_BLOCK):
            if left + SCAN_BLOCK < cursor:
                continue
            first = max(0, left - margin)
            last = min(available, left + SCAN_BLOCK + right_margin)
            head = _samples(wav, first, last - first)
            candidates = [(0, index) for index in range(len(profiles))] if left == 0 else []
            for index, (_, profile) in enumerate(profiles):
                slots, _ = alphabets[index]
                offsets = _sync_offsets(head, slots, profile, limit=None)
                candidates.extend((first + offset, index) for offset in offsets
                                  if left <= first + offset < left + SCAN_BLOCK)
            for offset, index in sorted(set(candidates)):
                if offset < cursor:
                    continue
                name, profile = profiles[index]
                _, references = alphabets[index]
                # A 10 ms envelope grid can place the end of the final frame just outside the file.
                for start in (offset + shift for shift in _sync_shifts(profile)):
                    if not 0 <= start <= available - 9 * profile.analysis_samples:
                        continue
                    try:
                        message, end = _read_at(wav, start, available, profile, references)
                    except ValueError:
                        continue
                    cursor = end - 2 * SYNC_STEP
                    yield CapturedFrame(start / RATE, end / RATE, name, message)
                    break
