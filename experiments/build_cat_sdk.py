"""Build the self-contained cat-dictionary SDK without publishing anything."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json

from cat_dictionary_binary import Codebook
from cat_keyboard import FONT_FAMILY, FONT_FILE, export_font
from cat_pinyin import BASES, GAP, RATE, ROOT, SOURCE, WORD_GAP, clips, dictionary_font, spelling
from cat_pinyin_spectrum import prepare


VERSION = "1.0.0"
NAME = "awlp-cat-dictionary"
SOURCE_SDK = ROOT / "sdk/cat-dictionary"
OUTPUT = ROOT / "runs/cat-sdk" / NAME
ARCHIVE = OUTPUT.parent / f"{NAME}-{VERSION}.zip"


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf8")


def build():
    source_bytes = SOURCE.read_bytes()
    source = json.loads(source_bytes)
    if (len(source["entries"]), len(source["words"])) != (3000, 91):
        raise ValueError("Expected the reviewed dictionary edition")
    codebook = Codebook(source["entries"])
    entries = [{"glyphs": row["character"], "meaning": row["meaning_zh"], "index": row["index"],
                "pinyin": spelling(row["index"]), "bits": codebook.encode(row["character"]),
                "codepoint": row["codepoint"], "notes": row["construction_zh"]} for row in source["entries"]]
    by_glyph = {row["glyphs"]: row for row in entries}
    words = []
    for word in source["words"]:
        glyphs = word["spelling"]
        assert glyphs == "".join(part["character"] for part in word["components"])
        words.append({"glyphs": glyphs, "meaning": word["meaning_zh"], "index": None,
                      "pinyin": " ".join(by_glyph[glyph]["pinyin"] for glyph in glyphs),
                      "bits": codebook.encode(glyphs), "notes": word["definition_zh"]})

    original_font = dictionary_font(source).read_bytes()
    if sha256(original_font).hexdigest() != source["font_sha256"]:
        raise ValueError("Source font differs from the reviewed edition")
    font = export_font(original_font, source["entries"])
    voices, _, _ = prepare(ROOT / "experiments/assets", BASES, clips())
    info = {"sdkVersion": VERSION, "dictionaryVersion": source["version"],
            "dictionarySha256": sha256(source_bytes).hexdigest(), "audioProfile": "recording-spectrum-v1",
            "signs": len(entries), "words": len(words), "rate": RATE, "fontFamily": FONT_FAMILY}
    dictionary = {"info": info, "entries": entries, "words": words}
    data = {**dictionary, "gap": len(GAP), "wordGap": len(WORD_GAP),
            "clips": {name: b64encode(pcm).decode("ascii") for name, pcm in voices.items()}}
    engine = (SOURCE_SDK / "engine.js").read_bytes()
    factory = engine + b"\nconst sdk = makeCatDictionary(" + json_bytes(data) + b");\n"
    exports = b"info, entries, words, search, compose, identify, encode, decode, pack, unpack, renderWav"
    common = b'if (typeof module === "object" && module.exports) module.exports = sdk;\n'
    common += b"else globalThis.AWLPCatDictionary = sdk;\n"
    files = {
        "index.js": b"(() => {\n" + factory + common + b"})();\n",
        "index.mjs": factory + b"export const {" + exports + b"} = sdk;\nexport default sdk;\n",
        "dictionary.json": json_bytes(dictionary),
        f"assets/{FONT_FILE}": font,
        "assets/font.css": f'@font-face {{ font-family: "{FONT_FAMILY}"; src: url("./{FONT_FILE}") format("truetype"); }}\n'.encode(),
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "AUDIO-NOTICES.md": (ROOT / "src/awlp/assets/README.md").read_bytes(),
        "package.json": json_bytes({"name": NAME, "version": VERSION, "private": True,
                                    "main": "./index.js", "module": "./index.mjs",
                                    "types": "./index.d.ts",
                                    "exports": {".": {"types": "./index.d.ts", "import": "./index.mjs",
                                                      "require": "./index.js"},
                                                "./assets/*": "./assets/*", "./dictionary.json": "./dictionary.json"}}),
    }
    for name in ("README.md", "index.d.ts", "example.html"):
        files[name] = (SOURCE_SDK / name).read_bytes()
    files["manifest.json"] = json_bytes({"info": info, "files": {
        name: {"sha256": sha256(content).hexdigest(), "bytes": len(content)} for name, content in files.items()
    }})
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with ZipFile(ARCHIVE, "w") as archive:
        for name, content in files.items():
            destination = OUTPUT / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            archive.writestr(ZipInfo(f"{NAME}/{name}"), content, compress_type=ZIP_DEFLATED)
    print(f"{ARCHIVE.name}: {ARCHIVE.stat().st_size} bytes, {len(entries)} signs, {len(words)} words")


if __name__ == "__main__":
    build()
