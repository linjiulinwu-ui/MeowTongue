"""Compile emotion annotations and recorded-cat delivery without changing AWLP framing."""
import argparse
import hashlib
import json
from pathlib import Path
import wave

import numpy as np

from awlp import cat_voice, speech
from cat_pinyin import GAP, ROOT, SOURCE, RATE, clips, render, spelling, write_wav
from cat_dictionary_binary import Codebook


PROFILE = ROOT / "data/cat-dictionary/emotion-v1.json"
VOICES = ROOT / "evidence/emotion"
FIELDS = {"schema", "glyphs", "state", "intent", "voice", "intensity"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class EmotionLanguage:
    def __init__(self):
        self.profile = read_json(PROFILE)
        source = read_json(SOURCE)
        self.codebook = Codebook(source["entries"])
        self.readings = {row["character"]: spelling(row["index"]) for row in source["entries"]}
        self.glosses = {}
        for row in source["entries"] + source["words"]:
            self.glosses.setdefault(row["meaning_zh"], set()).add(row.get("character") or row.get("spelling"))
        self.syllables = clips()

    def make(self, terms, *, state, intent, voice, intensity):
        glyphs = []
        for term in terms:
            variants = self.glosses.get(term, set())
            if len(variants) != 1:
                raise ValueError(f"Unknown or ambiguous dictionary term: {term}")
            glyphs.append(next(iter(variants)))
        result = {"schema": self.profile["schema"], "glyphs": "".join(glyphs),
                  "state": state, "intent": intent, "voice": voice, "intensity": intensity}
        self.validate(result)
        return result

    def validate(self, value):
        if not isinstance(value, dict) or value.keys() != FIELDS or value["schema"] != self.profile["schema"]:
            raise ValueError("Invalid emotion message fields or version")
        for field in ("state", "intent", "voice"):
            if value[field] not in self.profile[field + "s"]:
                raise ValueError(f"Unknown {field}")
        if type(value["intensity"]) is not int or not 1 <= value["intensity"] <= 3:
            raise ValueError("Intensity must be an integer from 1 through 3")
        if not isinstance(value["glyphs"], str) or not value["glyphs"]:
            raise ValueError("A message needs cat glyphs")
        self.codebook.encode(value["glyphs"])

    def render(self, value):
        self.validate(value)
        reading = " ".join(self.readings[glyph] for glyph in value["glyphs"])
        body = render(reading, self.syllables)
        voice = value["voice"]
        if voice == "meow":
            return body
        with wave.open(str(VOICES / f"{voice}.wav"), "rb") as clip:
            if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (RATE, 1, 2):
                raise ValueError(f"Incorrect PCM format for {voice}")
            sound = np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2")
        gain = (0.48, 0.70, 1.0)[value["intensity"] - 1]
        accent = np.rint(sound * gain).astype("<i2").tobytes()
        return accent + GAP + body

    def send(self, value, wav, ident):
        self.validate(value)
        payload = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        cat_voice.compile_score(cat_voice.frame(payload, ident=ident)).write(wav)

    def receive(self, wav):
        decoded = json.loads(speech.content(cat_voice.read(wav)))
        self.validate(decoded)
        return decoded


def demo(location):
    language = EmotionLanguage()
    location.mkdir(parents=True, exist_ok=True)
    tested = []
    neutral = language.make(["我", "怕"], state="fear", intent="express", voice="meow", intensity=2)
    warning = {**neutral, "intent": "warn", "voice": "hiss"}
    if language.render(neutral) == language.render(warning):
        raise ValueError("Voice accents must change the listening sample")
    for ident, sample in enumerate(language.profile["examples"], start=601):
        value = language.make(sample["terms"], **{key: sample[key] for key in ("state", "intent", "voice", "intensity")})
        wav = location / (sample["id"] + ".wav")
        pcm = language.render(value)
        write_wav(wav, pcm)
        channel = location / (sample["id"] + "-channel.wav")
        language.send(value, channel, ident)
        if language.receive(channel) != value:
            raise ValueError(f"Carrier round trip failed for {sample['id']}")
        with wave.open(str(channel), "rb") as audio:
            channel_seconds = audio.getnframes() / audio.getframerate()
        tested.append({"id": sample["id"], "text": sample["text"], "terms": sample["terms"], "payload": value,
                       "bits": language.codebook.encode(value["glyphs"]),
                       "utf8_json_bytes": len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf8")),
                       "expressive_seconds": len(pcm) / (2 * RATE),
                       "carrier_seconds": channel_seconds, "carrier_wav_sha256": hashlib.sha256(channel.read_bytes()).hexdigest()})
    print(json.dumps({"version":"meowtongue.emotion/1", "date":"2026-12-08", "seed":None,
                      "command":"python -X utf8 experiments/cat_emotion.py",
                      "model":"deterministic reference encoder and decoder", "model_tokens":None,
                      "same_glyphs_with_different_delivery": neutral["glyphs"] == warning["glyphs"],
                      "examples":tested}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/emotion-demo")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--send", nargs=2, type=Path, metavar=("PAYLOAD_JSON", "OUTPUT_WAV"))
    modes.add_argument("--receive", type=Path, metavar="INPUT_WAV")
    parser.add_argument("--id", type=int, default=600)
    command = parser.parse_args()
    if command.send:
        payload, wav = command.send
        EmotionLanguage().send(read_json(payload), wav, command.id)
    elif command.receive:
        print(json.dumps(EmotionLanguage().receive(command.receive), ensure_ascii=False))
    else:
        demo(command.out)
