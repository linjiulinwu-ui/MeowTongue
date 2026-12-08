"""Compile the illustrated dictionary into reversible spelling and recorded cat calls."""

import argparse
from base64 import b64encode
from datetime import date
import hashlib
import json
import wave
from pathlib import Path

from awlp.meow import RATE
from awlp.meow_compact import brief_voice, gentle_voice


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "experiments/results/cat-little-dictionary-3000-dev113.json"
OUTPUT = ROOT / "runs/cat-pinyin"
BASES = ("miau", "miao", "miou", "meou", "mau", "mao", "meao", "miu")
SYLLABLES = tuple(spelling for stem in BASES for spelling in (stem, stem + "~"))
GAP = bytes(2 * RATE * 110 // 1000)
WORD_GAP = GAP * 3


def dictionary_font(source: dict) -> Path:
    """Locate the reviewed font in a source export or a development checkout."""
    filename = source["font_name"]
    packaged = ROOT / "data/cat-dictionary" / filename
    return packaged if packaged.is_file() else ROOT / "runs/cat-script-next-500" / filename


def spelling(index):
    if not 1 <= index <= 4096:
        raise ValueError(f"Character number outside the three-syllable range: {index}")
    digits = f"{index - 1:03x}"
    return "-".join(SYLLABLES[int(digit, 16)] for digit in digits)


def clips():
    return {stem + suffix: render(index).tobytes()
            for index, stem in enumerate(BASES)
            for suffix, render in (("", brief_voice), ("~", gentle_voice))}


def render(reading, voices):
    return WORD_GAP.join(GAP.join(voices[part] for part in word.split("-"))
                         for word in reading.split(" "))


def recover(pcm, voices):
    reverse = {samples: syllable for syllable, samples in voices.items()}
    if len(reverse) != len(voices):
        raise ValueError("The pronunciation inventory has identical recordings")
    # Every short/full clip has a distinct length within its matched prefix.
    # Try longer clips first and require a complete boundary or end of input.
    sizes = sorted({len(samples) for samples in reverse}, reverse=True)
    groups = []
    while pcm:
        syllables = []
        for i in range(3):
            for size in sizes:
                separator = GAP if i < 2 else WORD_GAP
                sound = pcm[:size]
                tail = pcm[size:]
                has_next = len(tail) > len(separator) and tail.startswith(separator)
                if sound in reverse and (has_next or (i == 2 and not tail)):
                    syllables.append(reverse[sound])
                    pcm = tail[len(separator):]
                    break
            else:
                raise ValueError("Unknown cat call or invalid syllable boundary")
        groups.append("-".join(syllables))
    return " ".join(groups)


def compile_dictionary(source):
    entries = source["entries"]
    words = source["words"]
    by_glyph = {entry["character"]: spelling(entry["index"]) for entry in entries}
    assert len(by_glyph) == len(set(by_glyph.values())) == 3000
    rows = [{**entry, "pinyin": by_glyph[entry["character"]]} for entry in entries]
    compounds = []
    for word in words:
        glyphs = word["spelling"]
        assert glyphs == "".join(part["character"] for part in word["components"])
        compounds.append({**word, "pinyin": " ".join(by_glyph[glyph] for glyph in glyphs)})
    assert len(compounds) == 91
    assert len({row["pinyin"] for row in rows + compounds}) == 3091
    return rows, compounds


def write_wav(path, pcm):
    with wave.open(str(path), "wb") as sound:
        sound.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        sound.writeframes(pcm)
    with wave.open(str(path), "rb") as sound:
        assert sound.readframes(sound.getnframes()) == pcm


def write_browser(path, source, entries, words, voices):
    font_path = dictionary_font(source)
    rows = [[row["character"], row["meaning_zh"], f"{row['index']:03}", row["pinyin"], row["seconds"]]
            for row in entries]
    rows += [[row["spelling"], row["meaning_zh"], "", row["pinyin"], row["seconds"]] for row in words]
    data = {"rows": rows, "rate": RATE, "gaps": [len(GAP), len(WORD_GAP)],
            "clips": {key: b64encode(pcm).decode("ascii") for key, pcm in voices.items()}}
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    script_data = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    path.write_text(template.replace("__FONT__", b64encode(font_path.read_bytes()).decode("ascii"))
                    .replace("__DATA__", script_data), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--all-wav", action="store_true", help="write WAVs for all entries")
    parser.add_argument("--clean", action="store_true", help="rebuild voices from the archived recordings")
    args = parser.parse_args()
    if args.out is None:
        args.out = OUTPUT.with_name("cat-pinyin-clean") if args.clean else OUTPUT
    raw = SOURCE.read_bytes()
    source = json.loads(raw)
    entries, words = compile_dictionary(source)
    original = clips()
    voices = original
    if args.clean:
        from cat_pinyin_spectrum import BAND_HZ, prepare

        voices, references, measurements = prepare(ROOT / "experiments/assets", BASES, original)
    args.out.mkdir(parents=True, exist_ok=True)
    audio = args.out / "audio"
    audio.mkdir(exist_ok=True)
    if args.clean:
        comparison = args.out / "comparison"
        comparison.mkdir(exist_ok=True)
        reading = next(row["pinyin"] for row in words if row["meaning_zh"] == "猫窝")
        for label, templates in (("source", references), ("previous", original), ("clean", voices)):
            write_wav(comparison / f"cat-nest-{label}.wav", render(reading, templates))
            for number, syllable in enumerate(voices):
                write_wav(comparison / f"sound-{number:02}-{label}.wav", templates[syllable])
    inventory = []
    for number, (syllable, pcm) in enumerate(voices.items()):
        filename = f"sound-{number:02}.wav"
        write_wav(audio / filename, pcm)
        inventory.append({"pinyin": syllable, "file": "audio/" + filename,
                          "seconds": len(pcm) / (2 * RATE),
                          "recording": f"meow-{number // 2}.wav",
                          "pcm_sha256": hashlib.sha256(pcm).hexdigest()})

    for row in entries + words:
        reading = row["pinyin"]
        pcm = render(reading, voices)
        assert recover(pcm, voices) == reading, reading
        row["seconds"] = len(pcm) / (2 * RATE)
        row["pcm_sha256"] = hashlib.sha256(pcm).hexdigest()
        if args.all_wav or row["meaning_zh"] in {"猫", "爪", "窝", "猫窝"}:
            filename = reading.replace(" ", "_") + ".wav"
            write_wav(audio / filename, pcm)
            row["audio"] = "audio/" + filename

    report = {"version": "0.2.0.dev113", "pinyin_version": 1,
              "audio_profile": "recording-spectrum-v1" if args.clean else "gentle-v1",
              "source": str(SOURCE.relative_to(ROOT)),
              "source_sha256": hashlib.sha256(raw).hexdigest(), "rate_hz": RATE,
              "inventory": inventory, "entries": entries, "words": words}
    (args.out / "dictionary.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    write_browser(args.out / "index.html", source, entries, words, voices)
    audit = {"version": report["version"], "date": date.today().isoformat(), "seed": None,
             "model": "deterministic AWLP reference compiler, recorded cat calls",
             "model_tokens": None, "command": "python -X utf8 experiments/cat_pinyin.py",
             "environment": {"PYTHONPATH": "src;."}, "source_sha256": report["source_sha256"],
             "syllables": len(inventory), "characters": len(entries), "compounds": len(words),
             "pcm_round_trips": len(entries) + len(words),
             "dictionary_json_bytes": (args.out / "dictionary.json").stat().st_size,
             "character_audio_seconds": [min(row["seconds"] for row in entries),
                                         max(row["seconds"] for row in entries)],
             "compound_audio_seconds": [min(row["seconds"] for row in words),
                                        max(row["seconds"] for row in words)],
             "inventory": inventory}
    audit["audio_profile"] = report["audio_profile"]
    if args.clean:
        audit["command"] += " --clean"
        audit["band_hz"] = BAND_HZ
        audit["source_recordings"] = measurements
    if args.all_wav:
        audit["command"] += " --all-wav"
        wav_paths = [audio.parent / item["file"] for item in inventory]
        wav_paths += [audio.parent / row["audio"] for row in entries + words]
        audit["wav_files"] = len(wav_paths)
        audit["wav_bytes"] = sum(path.stat().st_size for path in wav_paths)
    (args.out / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")
    print(f"{len(inventory)} syllables, {len(entries)} signs, {len(words)} compounds; 3091 PCM round trips")


if __name__ == "__main__":
    main()
