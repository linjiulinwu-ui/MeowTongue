"""Export the reviewed cat dictionary as a TTF and a standalone input editor."""

from base64 import b64encode
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from fontTools.ttLib import TTFont

from cat_dictionary_binary import Codebook
from cat_pinyin import ROOT, SOURCE, dictionary_font, spelling


OUTPUT = ROOT / "runs/cat-keyboard"
FONT_FILE = "AWLPCatDictionary.ttf"
FONT_FAMILY = "AWLP Cat Dictionary"


def export_font(raw, entries):
    with TTFont(BytesIO(raw), recalcTimestamp=False) as original:
        expected = {int(row["codepoint"].removeprefix("U+"), 16) for row in entries}
        cmap = original.getBestCmap()
        if len(expected) != 3000 or set(cmap) - {32} != expected:
            raise ValueError("Source font and dictionary codepoints differ")
        if any(f"U+{ord(row['character']):04X}" != row["codepoint"] for row in entries):
            raise ValueError("A source character disagrees with its codepoint")
        glyph_data = {name: original.getTableData(name) for name in ("glyf", "loca", "hmtx", "cmap")}
        names = original["name"]
        for record in list(names.names):
            if record.nameID in {1, 2, 3, 4, 6, 16, 17}:
                names.removeNames(record.nameID, record.platformID, record.platEncID, record.langID)
        for name_id, english, chinese in (
            (1, FONT_FAMILY, "猫猫小字典"),
            (2, "Regular", "常规"),
            (3, "AWLP:AWLPCatDictionary:1", "AWLP:AWLPCatDictionary:1"),
            (4, FONT_FAMILY, "猫猫小字典"),
            (6, "AWLPCatDictionary", "AWLPCatDictionary"),
        ):
            names.setName(english, name_id, 3, 1, 0x409)
            names.setName(chinese, name_id, 3, 1, 0x804)
        result = BytesIO()
        original.save(result, reorderTables=False)
    font_bytes = result.getvalue()
    with TTFont(BytesIO(font_bytes)) as font:
        if any(font.getTableData(name) != table for name, table in glyph_data.items()):
            raise ValueError("Font export changed outlines, metrics or character map")
        assert font.getBestCmap() == cmap
        assert font["name"].getName(1, 3, 1, 0x409).toUnicode() == FONT_FAMILY
        assert font["name"].getName(1, 3, 1, 0x804).toUnicode() == "猫猫小字典"
    return font_bytes


def build():
    raw = SOURCE.read_bytes()
    source = json.loads(raw)
    entries, words = source["entries"], source["words"]
    assert (len(entries), len(words)) == (3000, 91)
    codebook = Codebook(entries)
    original = dictionary_font(source).read_bytes()
    if sha256(original).hexdigest() != source["font_sha256"]:
        raise ValueError("Source font differs from the reviewed edition")
    font = export_font(original, entries)
    readings = {row["character"]: spelling(row["index"]) for row in entries}
    rows = [[row["character"], row["meaning_zh"], f"{row['index']:03d}",
             readings[row["character"]], codebook.encode(row["character"])]
            for row in entries]
    for word in words:
        glyphs = word["spelling"]
        assert glyphs == "".join(part["character"] for part in word["components"])
        rows.append([glyphs, word["meaning_zh"], "", " ".join(readings[glyph] for glyph in glyphs),
                     codebook.encode(glyphs)])
    assert all(codebook.decode(row[4]) == row[0] for row in rows)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    page = template.replace("__FONT__", b64encode(font).decode("ascii")).replace(
        "__ROWS__", json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c"))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / FONT_FILE).write_bytes(font)
    (OUTPUT / "index.html").write_text(page, encoding="utf8")
    report = {"version": source["version"], "date": date.today().isoformat(), "seed": None,
              "model": "deterministic font export and cat dictionary index", "model_tokens": None,
              "command": "python -X utf8 experiments/cat_keyboard.py", "environment": {"PYTHONPATH": "src;."},
              "source_dictionary_sha256": sha256(raw).hexdigest(), "source_font_sha256": sha256(original).hexdigest(),
              "font_sha256": sha256(font).hexdigest(), "font_family": FONT_FAMILY, "font_bytes": len(font),
              "signs": len(entries), "words": len(words), "identical_font_tables": ["glyf", "loca", "hmtx", "cmap"],
              "packed_bytes_per_pair": 3, "audio_seconds": None}
    (OUTPUT / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"{len(entries)} font glyphs; {len(rows)} keyboard candidates; all binary spellings verified")


if __name__ == "__main__":
    build()
