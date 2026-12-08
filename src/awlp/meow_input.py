"""IO adapters for the incremental cat-audio receiver."""
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
import json
import sys
from time import sleep
from typing import BinaryIO, TextIO

import numpy as np

from .logic import Atom, Language
from .logic_dialogue import (
    ASK, ASK_DEFINED, ASK_INDEXED, DEFINE, OPEN, REVISE, SCOPED_OPEN, SESSION, SUPPLY, SUPPLY_DELTA, Responder,
)
from .meow_compact import COMPACT_PROFILES, RATE, CapturedFrame, compact_pcm
from .meow_live import BLOCK_SECONDS, LiveDecoder, _Resampler


def _write(frames: Iterable[CapturedFrame], output: TextIO) -> None:
    for frame in frames:
        print(json.dumps(asdict(frame)), file=output, flush=True)


def iter_pcm(source: BinaryIO, rate: int) -> Iterator[CapturedFrame]:
    """Read little-endian signed 16-bit mono PCM, yielding before EOF."""
    decoder = LiveDecoder(rate)
    read = getattr(source, "read1", source.read)
    remaining = b""
    while data := read(2 * int(rate * BLOCK_SECONDS)):
        raw = remaining + data
        whole = len(raw) // 2 * 2
        if whole:
            yield from decoder.feed(np.frombuffer(raw[:whole], dtype="<i2"))
        remaining = raw[whole:]
    if remaining:
        raise ValueError("PCM input ended in the middle of a sample")
    yield from decoder.finish()


def listen_pcm(source: BinaryIO, output: TextIO, rate: int) -> None:
    _write(iter_pcm(source, rate), output)


def _response(responder: Responder, frame: CapturedFrame,
              word_ids: bool, dense_logic: bool, compact_bindings: bool, packed_replies: bool = False,
              compact_session: bool = False
              ) -> Iterator[bytes] | None:
    message = frame.message
    kind, fields = message["kind"], message["fields"]
    action = fields.get("action")
    if ((kind == "hello" and action in (OPEN, SCOPED_OPEN))
            or (kind == "request" and action in (ASK, ASK_DEFINED, ASK_INDEXED, DEFINE, SUPPLY, SUPPLY_DELTA, REVISE))
            or (kind == "close" and SESSION in fields)):
        reply = responder.receive(message)
        return compact_pcm(reply, profile=COMPACT_PROFILES[frame.carrier], word_ids=word_ids,
                           dense_logic=dense_logic, compact_bindings=compact_bindings,
                           packed_replies=packed_replies,
                           compact_turns=responder.compact_turns, compact_open=responder.compact_open,
                           compact_session=compact_session)
    return None


def respond_pcm(source: BinaryIO, output: BinaryIO, rate: int, knowledge: Language, *,
                word_ids: bool = False, dense_logic: bool = False, compact_bindings: bool = False,
                packed_replies: bool = False, compact_session: bool = False,
                askable: frozenset[Atom] | None = None) -> None:
    """Answer one negotiated dialogue, with PCM as the only peer transport."""
    responder = Responder(knowledge, askable=askable)
    for frame in iter_pcm(source, rate):
        blocks = _response(responder, frame, word_ids, dense_logic, compact_bindings, packed_replies, compact_session)
        if blocks is None:
            continue
        write_pcm(blocks, output)


def write_pcm(blocks: Iterable[bytes], output: BinaryIO) -> None:
    for block in blocks:
        view = memoryview(block)
        while view:
            count = output.write(view)
            if not count:
                raise OSError("PCM output stream stopped accepting data")
            view = view[count:]
        output.flush()


def _device(value: str | None) -> str | int | None:
    return int(value) if value is not None and value.isdecimal() else value


def _speaker_rate(sd, speaker: str | None) -> int:
    """Prefer carrier-rate output and fall back to a supported native rate."""
    selected = _device(speaker)
    try:
        sd.check_output_settings(device=selected, channels=1, dtype="int16", samplerate=RATE)
    except sd.PortAudioError:
        native = round(sd.query_devices(selected, "output")["default_samplerate"])
        sd.check_output_settings(device=selected, channels=1, dtype="int16", samplerate=native)
        return native
    return RATE


@contextmanager
def _audio_input(device: str | None, rate: int | None):
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ValueError("install AWLP's audio extra to listen through a microphone") from exc
    selected = _device(device)
    try:
        if rate is None:
            rate = round(sd.query_devices(selected, "input")["default_samplerate"])
        decoder = LiveDecoder(rate)
        frames = int(rate * BLOCK_SECONDS)
        with sd.RawInputStream(device=selected, channels=1, dtype="int16", samplerate=rate, blocksize=frames) as mic:
            yield sd, mic, decoder, frames
    except sd.PortAudioError as exc:
        raise ValueError(f"audio device failed: {exc}") from exc


def _mic_frames(mic, decoder: LiveDecoder, size: int, diagnostics: TextIO) -> list[CapturedFrame]:
    data, overflow = mic.read(size)
    if overflow:
        decoder.discontinuity()
        print("awlp-meow: microphone input gap, resynchronizing", file=diagnostics, flush=True)
    return decoder.feed(np.frombuffer(data, dtype=np.int16))


def play_microphone_turn(sd, mic, decoder: LiveDecoder, speaker: str | None,
                         blocks: Iterable[bytes], diagnostics: TextIO, *, delay: float = 0,
                         output_rate: int = RATE) -> None:
    """Switch from input to output and resume listening once playback has drained."""
    mic.stop()
    try:
        decoder.discontinuity()
        if delay:
            sleep(delay)
        underflow = False
        with sd.RawOutputStream(device=_device(speaker), channels=1, dtype="int16", samplerate=output_rate) as out:
            for block in _speaker_pcm(blocks, output_rate):
                underflow |= out.write(block)
        if underflow:
            print("awlp-meow: speaker output gap", file=diagnostics, flush=True)
    finally:
        mic.start()


def _speaker_pcm(blocks: Iterable[bytes], rate: int) -> Iterator[bytes]:
    if rate == RATE and sys.byteorder == "little":
        yield from blocks
        return
    converter = _Resampler(RATE, target=rate)
    for block in blocks:
        pcm = converter.feed(np.frombuffer(block, dtype="<i2"))
        if pcm.size:
            yield pcm.astype(np.int16, copy=False).tobytes()
    tail = converter.finish()
    if tail.size:
        yield tail.astype(np.int16, copy=False).tobytes()


def listen_microphone(output: TextIO, diagnostics: TextIO, device: str | None, rate: int | None) -> None:
    """Listen to an explicitly opened microphone through PortAudio."""
    with _audio_input(device, rate) as (_, mic, decoder, size):
        try:
            while True:
                _write(_mic_frames(mic, decoder, size, diagnostics), output)
        except KeyboardInterrupt:
            _write(decoder.finish(), output)


def respond_microphone(knowledge: Language, diagnostics: TextIO, device: str | None,
                       speaker: str | None, rate: int | None, *, word_ids: bool = False,
                       dense_logic: bool = False, compact_bindings: bool = False,
                       packed_replies: bool = False, delay: float = .35) -> None:
    """Listen and play replies in alternating microphone and speaker turns."""
    responder = Responder(knowledge)
    with _audio_input(device, rate) as (sd, mic, decoder, size):
        try:
            while True:
                for frame in _mic_frames(mic, decoder, size, diagnostics):
                    blocks = _response(responder, frame, word_ids, dense_logic, compact_bindings, packed_replies)
                    if blocks is None:
                        continue
                    play_microphone_turn(sd, mic, decoder, speaker, blocks, diagnostics, delay=delay)
                    break
        except KeyboardInterrupt:
            return
