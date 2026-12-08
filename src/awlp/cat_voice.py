"""Compile AWLP meaning into programmable scores for the existing recorded-cat carriers."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from . import codec, open_language, speech
from .lexicon import FIELD
from .meow_compact import (
    COMPACT_PROFILES, RATE, SPEEDS, MeowProfile, _write_pcm_wav, compact_symbols, decode_body,
    header_slots, read_compact, read_layout, symbols_pcm,
)

SCORE_FORMAT = "awlp.cat-score/1"
DEFAULT_CARRIER = "brief-meow"
# Cross-profile upper bound for one <=8 KiB frame, including protected slots.
MAX_SYMBOLS = 16_384


def _profile(carrier: str) -> MeowProfile:
    if not isinstance(carrier, str) or carrier not in COMPACT_PROFILES:
        raise ValueError("unknown recorded-cat carrier")
    return COMPACT_PROFILES[carrier]


@dataclass(frozen=True)
class Call:
    symbol: int
    start_sample: int
    slot_samples: int
    voice: int
    speed: float
    voice_offset_samples: int


@dataclass(frozen=True)
class Score:
    """One reproducible cat-call sequence for a named carrier at 24 kHz."""

    carrier: str
    symbols: tuple[int, ...]

    def __post_init__(self) -> None:
        profile = _profile(self.carrier)
        if (not isinstance(self.symbols, tuple) or not header_slots(profile) <= len(self.symbols) <= MAX_SYMBOLS
                or any(type(symbol) is not int or not 0 <= symbol < 64 for symbol in self.symbols)):
            raise ValueError("invalid cat score symbols or length")
        layout = read_layout(self.symbols.__getitem__, profile)
        if layout.total_slots != len(self.symbols):
            raise ValueError("score does not contain exactly one complete frame")
        decode_body(list(self.symbols[layout.header_slots:]), layout, profile)

    @classmethod
    def from_json(cls, data: object) -> "Score":
        if (not isinstance(data, dict) or set(data) != {"schema", "carrier", "symbols"}
                or data["schema"] != SCORE_FORMAT or not isinstance(data["symbols"], list)
                or len(data["symbols"]) > MAX_SYMBOLS):
            raise ValueError("expected an awlp.cat-score/1 object")
        return cls(data["carrier"], tuple(data["symbols"]))

    def to_json(self) -> dict:
        return {"schema": SCORE_FORMAT, "carrier": self.carrier, "symbols": list(self.symbols)}

    def calls(self) -> Iterator[Call]:
        """Yield exact scheduling coordinates for every preamble, data and parity call."""
        profile = _profile(self.carrier)
        start = 0
        for symbol in self.symbols:
            voice, timing = divmod(symbol, len(profile.offsets))
            slots = profile.call_samples(symbol)
            yield Call(symbol, start, slots, voice if profile.natural else voice // len(SPEEDS),
                       1.0 if profile.natural else SPEEDS[voice % len(SPEEDS)], profile.offsets[timing])
            start += slots

    def pcm(self) -> Iterator[bytes]:
        return symbols_pcm(self.symbols, _profile(self.carrier))

    def write(self, wav: Path) -> None:
        _write_pcm_wav(wav, self.pcm())


def compile_score(message: codec.Message, *, carrier: str = DEFAULT_CARRIER, basic: bool = False) -> Score:
    """Choose the shortest existing payload among the enabled formats for this carrier."""
    profile = _profile(carrier)
    efficient = not basic
    symbols = compact_symbols(message, profile=profile, symbolic=efficient, compact_text=efficient,
                              dense_logic=efficient, compact_turns=efficient, compact_open=efficient,
                              packed_questions=efficient, packed_replies=efficient, compact_session=efficient,
                              han_text=efficient)
    return Score(carrier, symbols)


def frame(value: object, *, ident: int | None = None, context: int | None = None,
          domains: dict | None = None) -> codec.Message:
    """Resolve a written value to an existing AWLP packet without changing its wire format."""
    if isinstance(value, dict) and "act" in value:
        return open_language.packet(value, 0 if ident is None else ident, domains=domains, context=context)
    if isinstance(value, str):
        if domains is not None:
            raise ValueError("public domains apply to semantic acts")
        result = speech.message(value)
        result["id"] = 0 if ident is None else ident
        if context is not None:
            result["fields"]["context"] = context
        codec.encode(result)
        return result
    if isinstance(value, dict):
        if ident is not None or context is not None or domains is not None:
            raise ValueError("a complete packet already carries its envelope")
        return codec.decode(codec.encode(value))
    raise ValueError("expected a semantic act, a text string or an AWLP packet")


def read(wav: Path, *, carrier: str = DEFAULT_CARRIER) -> codec.Message:
    return read_compact(wav, profile=_profile(carrier))


def act(message: codec.Message) -> dict:
    fields = message["fields"]
    if (message["kind"] != "request" or fields.get("action") != open_language.ACTION
            or fields.get(FIELD) != open_language.lexicon().fingerprint or not isinstance(fields.get("value"), dict)):
        raise ValueError("this WAV does not contain an open-codebook semantic act")
    return fields["value"]
