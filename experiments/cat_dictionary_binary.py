"""Audit cat-dictionary sentences and translate the edition's glyphs to and from bits."""

import argparse
from base64 import b64encode
from collections import Counter
from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from cat_pinyin import ROOT, SOURCE, SYLLABLES, dictionary_font, spelling


WIDTH = 12
CASES = Path(__file__).with_name("cat_dictionary_life_cases.txt")
CHECK_CASES = Path(__file__).with_name("cat_dictionary_life_check.txt")
OUTPUT = ROOT / "runs/cat-dictionary-logic"


class Codebook:
    def __init__(self, entries):
        self.to_number = {row["character"]: row["index"] - 1 for row in entries}
        self.to_sign = {number: glyph for glyph, number in self.to_number.items()}
        if len(self.to_sign) != len(entries) or not all(0 <= n < 1 << WIDTH for n in self.to_sign):
            raise ValueError("Invalid or duplicate source identifiers")

    def encode(self, text):
        try:
            return "".join(f"{self.to_number[glyph]:012b}" for glyph in text)
        except KeyError as error:
            raise ValueError(f"Unknown cat glyph U+{ord(error.args[0]):04X}") from error

    def decode(self, bits):
        if len(bits) % WIDTH or set(bits) - {"0", "1"}:
            raise ValueError("Expected complete 12-bit blocks of 0 and 1")
        try:
            return "".join(self.to_sign[int(bits[start:start + WIDTH], 2)]
                           for start in range(0, len(bits), WIDTH))
        except KeyError as error:
            raise ValueError(f"Unassigned dictionary number: {error.args[0] + 1}") from error

    def pack(self, text):
        bits = self.encode(text)
        padded = bits + "0" * (-len(bits) % 8)
        return bytes(int(padded[i:i + 8], 2) for i in range(0, len(padded), 8))

    def unpack(self, data):
        bits = "".join(f"{byte:08b}" for byte in data)
        remainder = len(bits) % WIDTH
        if remainder not in (0, 4) or (remainder and bits[-4:] != "0000"):
            raise ValueError("Invalid 12-bit byte packing or trailing padding")
        return self.decode(bits[:-remainder] if remainder else bits)


def audit_cases(codebook, source, case_file, per_category):
    lexicon = {}
    for row in source["entries"] + source["words"]:
        label = row["meaning_zh"]
        sign = row.get("character") or row["spelling"]
        lexicon.setdefault(label, set()).add(sign)
    cases = []
    for line in case_file.read_text(encoding="utf8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        domain, gloss, expression = (field.strip() for field in line.split("|", 2))
        parts = expression.split()
        missing = [part[1:] for part in parts if part.startswith("?")]
        for concept in missing:
            if concept in lexicon:
                raise ValueError(f"Marked as absent but found in dictionary: {concept}")
        signs = []
        for part in parts:
            if part.startswith("?"):
                continue
            if len(lexicon.get(part, ())) != 1:
                raise ValueError(f"Missing or ambiguous gloss {part!r} for {gloss}")
            signs.append(next(iter(lexicon[part])))
        row = {"category": domain, "chinese": gloss, "terms": parts, "missing": missing,
               "covered": not missing}
        if not missing:
            glyphs = "".join(signs)
            bits = codebook.encode(glyphs)
            data = codebook.pack(glyphs)
            assert codebook.decode(bits) == codebook.unpack(data) == glyphs
            row.update(glyphs=glyphs, glyph_groups=signs, bits=bits,
                       semantic_glyphs=len(glyphs), packed_bytes=len(data))
        cases.append(row)
    counts = Counter(row["category"] for row in cases)
    if len(counts) != 10 or set(counts.values()) != {per_category}:
        raise ValueError(f"Expected ten balanced domains: {counts}")
    return cases


def verify_codebook(codebook, entries, words):
    for row in entries:
        glyph = row["character"]
        bits = codebook.encode(glyph)
        nibbles = [SYLLABLES[int(bits[i:i + 4], 2)] for i in range(0, WIDTH, 4)]
        assert "-".join(nibbles) == spelling(row["index"])
        assert codebook.decode(bits) == codebook.unpack(codebook.pack(glyph)) == glyph
    for row in words:
        glyphs = row["spelling"]
        assert glyphs == "".join(item["character"] for item in row["components"])
        assert codebook.decode(codebook.encode(glyphs)) == codebook.unpack(codebook.pack(glyphs)) == glyphs
    unassigned = next(number for number in range(1 << WIDTH) if number not in codebook.to_sign)
    invalid = ((codebook.decode, "0"), (codebook.decode, "x" * WIDTH),
               (codebook.decode, f"{unassigned:012b}"), (codebook.encode, "猫"),
               (codebook.unpack, b"\x00"), (codebook.unpack, b"\x00\x01"))
    for operation, argument in invalid:
        try:
            operation(argument)
        except ValueError:
            continue
        raise AssertionError(f"Invalid input accepted: {argument!r}")


def write_table(path, font, signs, cases, check):
    def table(headers, rows):
        head = "".join(f"<th>{escape(label)}</th>" for label in headers)
        body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    glyph = lambda text: f'<span class="cat">{escape(text)}</span>'
    def life_table(rows):
        return table(("类别", "生活场景", "猫字", "逐词读法／缺项"),
                     ((escape(row["category"]), escape(row["chinese"]),
                       glyph(" ".join(row.get("glyph_groups", []))),
                       escape(" · ".join(row["terms"]))) for row in rows))
    code = table(("字号", "猫字", "中文义项", "12 位二进制", "猫声拼音"),
                 ((f"{row['index']:03d}", glyph(row["glyph"]), escape(row["meaning_zh"]),
                   f"<code>{row['bits']}</code>", escape(row["pinyin"])) for row in signs))
    total = sum(row["covered"] for row in cases)
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>猫猫小字典 · 生活句与二进制</title>
<style>
@font-face {{font-family:Cat;src:url(data:font/ttf;base64,{b64encode(font).decode('ascii')})}}
body {{background:#f7edd9;color:#321d18;font:16px/1.55 sans-serif;margin:2rem auto;width:min(94%,70rem)}}
h1,h2,a {{color:#922f24}} table {{width:100%;border-collapse:collapse}}
th,td {{text-align:left;padding:.4rem;border-bottom:1px solid #c6a886}}
.cat {{font:1.55rem Cat}} code {{white-space:nowrap}} section {{overflow:auto}}
</style><h1>猫猫小字典 · 生活句与二进制</h1>
<p>生活基准 {total}/{len(cases)}，补充复核 {sum(row["covered"] for row in check)}/{len(check)}。问号标记待补项。</p>
<nav><a href="#cases">生活场景</a> · <a href="#codes">全册码表</a></nav>
<h2 id="cases">生活场景</h2><section>{life_table(cases)}</section>
<h2>补充复核</h2><section>{life_table(check)}</section>
<h2 id="codes">全册码表</h2><section>{code}</section></html>"""
    path.write_text(page, encoding="utf8")


def audit(source, source_bytes, codebook):
    entries, words = source["entries"], source["words"]
    if (len(entries), len(words)) != (3000, 91):
        raise ValueError("Expected the frozen 3,000-entry edition")
    verify_codebook(codebook, entries, words)
    cases = audit_cases(codebook, source, CASES, 5)
    check = audit_cases(codebook, source, CHECK_CASES, 2)
    signs = [{"index": row["index"], "glyph": row["character"], "codepoint": row["codepoint"],
              "meaning_zh": row["meaning_zh"], "bits": codebook.encode(row["character"]),
              "pinyin": spelling(row["index"])} for row in entries]
    covered = sum(row["covered"] for row in cases)
    check_covered = sum(row["covered"] for row in check)
    gap_counts = Counter(term for row in cases + check for term in row["missing"])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    mapping = {"bits_per_sign": WIDTH, "source_sha256": sha256(source_bytes).hexdigest(),
               "entries": signs, "words": [{"meaning_zh": row["meaning_zh"], "glyphs": row["spelling"],
                                           "bits": codebook.encode(row["spelling"])} for row in words]}
    table = OUTPUT / "binary-table.json"
    table.write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    write_table(OUTPUT / "index.html", dictionary_font(source).read_bytes(),
                signs, cases, check)
    example = next(row for row in cases if row["terms"] == ["幼猫", "猫窝", "内", "睡"])
    binary_file = OUTPUT / "kitten-asleep.bin"
    binary_file.write_bytes(codebook.pack(example["glyphs"]))
    binary_data = binary_file.read_bytes()
    assert codebook.unpack(binary_data) == example["glyphs"]
    report = {"version": source["version"], "date": date.today().isoformat(), "seed": None,
              "model": "manually authored Chinese scenarios, deterministic AWLP reference codec",
              "model_tokens": None, "audio_seconds": None,
              "command": "python -X utf8 experiments/cat_dictionary_binary.py audit",
              "environment": {"PYTHONPATH": "src;."}, "cases_sha256": sha256(CASES.read_bytes()).hexdigest(),
              "source_sha256": mapping["source_sha256"], "covered": covered, "cases": cases,
              "coverage": covered / len(cases), "gap_counts": dict(gap_counts),
              "check": {"source_sha256": sha256(CHECK_CASES.read_bytes()).hexdigest(),
                        "covered": check_covered, "coverage": check_covered / len(check), "cases": check},
              "binary_file_example": {"file": binary_file.name, "glyphs": example["glyphs"],
                                      "hex": binary_data.hex(), "bytes": len(binary_data)},
              "sign_round_trips": len(entries), "compound_round_trips": len(words),
              "reserved_codes": (1 << WIDTH) - len(entries), "binary_table_bytes": table.stat().st_size}
    evidence = ROOT / "experiments/results/cat-dictionary-logic-binary-dev113.json"
    evidence.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"{covered}/{len(cases)} scenarios, {check_covered}/{len(check)} additional scenarios; "
          f"{len(entries)} signs, {len(words)} compounds and binary file round trip")
    if covered < 40 or check_covered < 16:
        raise ValueError("Coverage below 80% on at least one set")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("audit", "encode", "decode", "pack", "unpack", "inspect"))
    parser.add_argument("value", nargs="?", help="cat glyphs, bits, or packed bytes in hex")
    parser.add_argument("--binary-file", type=Path, help="write raw bytes with pack; read them with unpack or inspect")
    args = parser.parse_args()
    if args.binary_file and args.operation not in ("pack", "unpack", "inspect"):
        parser.error("--binary-file requires pack, unpack or inspect")
    raw = SOURCE.read_bytes()
    source = json.loads(raw)
    codebook = Codebook(source["entries"])
    try:
        if args.operation == "audit" and args.value is None:
            audit(source, raw, codebook)
        elif args.operation == "encode" and args.value is not None:
            print(codebook.encode(args.value))
        elif args.operation == "decode" and args.value is not None:
            print(codebook.decode("".join(args.value.split())))
        elif args.operation == "pack" and args.value is not None:
            data = codebook.pack(args.value)
            if args.binary_file:
                args.binary_file.write_bytes(data)
            else:
                print(data.hex())
        elif args.operation == "unpack" and args.binary_file and args.value is None:
            print(codebook.unpack(args.binary_file.read_bytes()))
        elif args.operation == "unpack" and args.value is not None and not args.binary_file:
            print(codebook.unpack(bytes.fromhex(args.value)))
        elif args.operation == "inspect" and args.binary_file and args.value is None:
            glyphs = codebook.unpack(args.binary_file.read_bytes())
            lexicon = {row["character"]: row for row in source["entries"]}
            items = [{"glyph": glyph, "index": lexicon[glyph]["index"],
                      "meaning_zh": lexicon[glyph]["meaning_zh"]} for glyph in glyphs]
            print(json.dumps(items, ensure_ascii=False))
        else:
            parser.error("Use inspect with --binary-file, audit without a value, or supply a value to the codec")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
