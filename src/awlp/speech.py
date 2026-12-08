"""Send unseen UTF-8 utterances through a synchronized AWLP audio frame."""
from importlib.resources import files
from pathlib import Path
import secrets
import wave

import numpy as np

from . import codec, modem

PREAMBLE = bytes.fromhex("d17e03ba5f20c64d")
MEDIA = "text/plain; charset=utf-8"
MAX_CAPTURE_SECONDS = 300


def message(text: str) -> codec.Message:
    if not text:
        raise ValueError("the utterance is empty")
    return {"version": 1, "id": secrets.randbits(32), "kind": "data",
            "fields": {"media": MEDIA, "content": text}}


def content(packet: codec.Message) -> str:
    fields = packet["fields"]
    if packet["kind"] != "data" or fields.get("media") != MEDIA:
        raise ValueError("expected an AWLP UTF-8 utterance")
    return fields["content"]


def model_reply(packet: codec.Message, instructions: str) -> codec.Message:
    """Let the receiver decide how to respond to the text recovered from audio."""
    from .agents import llm_chat

    prompt = ("Respond to the received message in its language. Preserve conditions, numbers and "
              "negations. If a premise is missing, ask a short clarifying question. Reply briefly "
              "because the answer will be carried by sound.")
    text = llm_chat(prompt + ("\n\n" + instructions if instructions else ""), content(packet))
    reply = message(text)
    reply["fields"]["context"] = packet["id"]
    return reply


def write_fast(packet: codec.Message, path: Path) -> None:
    frame = codec.encode(packet)
    data = PREAMBLE + len(frame).to_bytes(2, "big") + frame
    asset = files("awlp").joinpath("assets", "meow-3.wav")
    with asset.open("rb") as stream, wave.open(stream) as source:
        meow = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")[::3]
    rest = np.zeros(modem.RATE // 4, dtype="<i2")
    modem.write_wav(path, np.concatenate((rest, meow, rest, modem.modulate(data), rest)))


def _capture(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as source:
        rate, channels, frames = source.getframerate(), source.getnchannels(), source.getnframes()
        if (source.getsampwidth() != 2 or channels not in (1, 2) or not 8000 <= rate <= 48000
                or not 0 < frames <= MAX_CAPTURE_SECONDS * rate):
            raise ValueError("expected up to five minutes of mono or stereo PCM16 WAV")
        raw = source.readframes(frames)
        if len(raw) != 2 * channels * frames:
            raise ValueError("truncated audio recording")
    samples = np.frombuffer(raw, dtype="<i2")
    if channels == 2:
        samples = samples.reshape(-1, 2).mean(axis=1)
    if rate == modem.RATE:
        return samples
    positions = np.arange(frames * modem.RATE // rate) * (rate / modem.RATE)
    return np.interp(positions, np.arange(frames), samples)


def _decisions(samples: np.ndarray) -> np.ndarray:
    """Compare tone strength for every 32-sample window."""
    index = np.arange(samples.size)
    energies = []
    for frequency in modem.FREQUENCIES:
        tone = np.exp((-2j * np.pi * frequency / modem.RATE) * index)
        summed = np.concatenate(([0j], np.cumsum(samples * tone)))
        energies.append(np.abs(summed[modem.WIDTH:] - summed[:-modem.WIDTH]))
    return energies[1] > energies[0]


def read_fast(path: Path) -> codec.Message:
    decisions = _decisions(_capture(path))
    for phase in range(0, modem.WIDTH, 8):
        bits = decisions[phase::modem.WIDTH]
        for alignment in range(8):
            data = np.packbits(bits[alignment:]).tobytes()
            offset = data.find(PREAMBLE)
            while offset >= 0:
                start = offset + len(PREAMBLE) + 2
                size = int.from_bytes(data[start - 2:start], "big")
                if 7 <= size <= codec.LIMIT and start + size <= len(data):
                    try:
                        return codec.decode(data[start:start + size])
                    except ValueError:
                        pass
                offset = data.find(PREAMBLE, offset + 1)
    raise ValueError("no speech frame passed CRC")
