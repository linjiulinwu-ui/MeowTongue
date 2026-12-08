"""Meowscript 1, a reversible pictographic script for AWLP's semantic values."""

import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
import re
from typing import Iterator

from . import cat_voice, codec, logic, speech
from .open_language import _relations
from .open_draft import _unique

SCRIPT = "awlp.meowscript/1"
MAX_GLYPHS = 65_536
_RELATION_ORDER = "222fabd2447c70ea373095c83503a3425fa78e9bd411386d2e3d5064a926be3e"
_LAYOUT = " \t\r\n"
_UNWRAP = str.maketrans("", "", _LAYOUT)


@dataclass(frozen=True)
class Sign:
    char: str
    kind: str
    key: str
    label: str
    group: str = ""
    roles: tuple[str, ...] = ()
    index: int = 0


# Base allocations are immutable. Grammar extensions use a separate range.
_MARKS = {
    "seal": "书写版本印", "map": "语句或字段起笔", "list": "词组起笔", "end": "收笔",
    "literal": "新名字或原文", "number": "数字起笔", "null": "空值", "yes": "布尔真", "no": "布尔假",
}
_WORDS = {
    "act": "话语用法", "ask": "询问", "assert": "陈述", "report": "转述", "challenge": "质疑",
    "correct": "修正", "clarify": "澄清", "define": "定义", "propose": "提议", "request": "请求",
    "claim": "所说命题", "source": "来源", "detail": "详情", "goal": "目标", "when": "如果",
    "bind": "取值范围", "with": "临时前提", "gloss": "词义说明", "name": "名字", "params": "形参",
    "body": "定义内容", "context": "接续哪句", "state": "状态", "value": "内容", "need": "待补证据",
    "support": "正证据", "refute": "反证据", "true": "有支持", "false": "有反驳", "unknown": "缺证据",
    "both": "证据冲突", "and": "并且", "or": "或者", "not": "否定", "implies": "如果那么", "iff": "当且仅当",
    "forall": "每一个", "exists": "至少一个", "count.atleast": "至少数目", "count.atmost": "至多数目",
    "count.exactly": "恰好数目", "eq": "等于", "lt": "小于", "le": "小于等于", "gt": "大于", "ge": "大于等于",
    "add": "加", "sub": "减", "mul": "乘", "猫": "猫", "小猫": "小猫", "窝": "窝", "鱼": "鱼", "月亮": "月亮",
    "星星": "星星", "太阳": "太阳", "雨": "雨", "风": "风", "雪": "雪", "水": "水", "碗": "碗",
    "庭院": "庭院", "窗": "窗", "门": "门", "铃铛": "铃铛", "毛线球": "毛线球", "回窝约定": "回窝约定",
    "?猫": "猫变量", "?处": "地点变量", "猫们": "猫集合", "我": "说话的我", "你": "听话的你",
}
GRAMMAR_EXTENSION = "grammar-extension"
_EXTENSION_WORDS = {logic.OPEN_EXISTS: "开放存在"}
_HEX = "0123456789abcdef"
_NUMERIC = "-+.e"


@lru_cache(maxsize=1)
def signs() -> tuple[Sign, ...]:
    marks = [Sign(chr(0xE000 + i), "mark", name, label) for i, (name, label) in enumerate(_MARKS.items())]
    digits = [Sign(chr(0xE020 + i), "digit", ch, ch) for i, ch in enumerate(_HEX)]
    number_marks = [Sign(chr(0xE030 + i), "number-mark", ch, ch) for i, ch in enumerate(_NUMERIC)]
    words = [Sign(chr(0xE100 + i), "word", name, label) for i, (name, label) in enumerate(_WORDS.items())]
    manifest, groups = _relations()
    entries = manifest["words"]
    if sha256("\n".join(entries).encode()).hexdigest() != _RELATION_ORDER:
        raise ValueError("Meowscript 1 requires the frozen order of the v1 public relations")
    # Group positions are one-based in the printed pictograms and handbook.
    positions = {name: (group, index) for group, names in groups.items() for index, name in enumerate(names, 1)}
    relations = [Sign(chr(0xE200 + i), "relation", name, entry["aliases"][0], positions[name][0],
                      tuple(entry["roles"]), positions[name][1]) for i, (name, entry) in enumerate(entries.items())]
    extensions = [Sign(chr(0xE180 + i), "word", name, label, GRAMMAR_EXTENSION)
                  for i, (name, label) in enumerate(_EXTENSION_WORDS.items())]
    return tuple(marks + digits + number_marks + words + relations + extensions)


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str], dict[str, Sign]]:
    entries = signs()
    words = {s.key: s.char for s in entries if s.kind in ("word", "relation")}
    if len(words) != sum(s.kind in ("word", "relation") for s in entries):
        raise ValueError("overlapping Meowscript spellings")
    marks = {s.key: s.char for s in entries if s.kind == "mark"}
    hexadecimal = {s.key: s.char for s in entries if s.kind == "digit"}
    numbers = {ch: hexadecimal[ch] for ch in "0123456789"}
    numbers.update({s.key: s.char for s in entries if s.kind == "number-mark"})
    return words, marks, numbers, hexadecimal, {s.char: s for s in entries}


def _draw(value: object, words: dict, marks: dict, digits: dict, hex_digits: dict) -> Iterator[str]:
    if isinstance(value, dict):
        yield marks["map"]
        for key, item in value.items():
            yield from _draw(key, words, marks, digits, hex_digits)
            yield from _draw(item, words, marks, digits, hex_digits)
    elif isinstance(value, list):
        yield marks["list"]
        for item in value:
            yield from _draw(item, words, marks, digits, hex_digits)
    elif isinstance(value, str):
        if value in words:
            yield words[value]
            return
        yield marks["literal"]
        try:
            yield from (hex_digits[ch] for ch in value.encode("utf-8").hex())
        except UnicodeEncodeError as exc:
            raise ValueError("literal names must be valid Unicode") from exc
    elif type(value) in (int, float):
        yield marks["number"]
        yield from (digits[ch] for ch in repr(value))
    else:
        yield marks["null" if value is None else "yes" if value else "no"]
        return
    yield marks["end"]


def encode(value: object) -> str:
    """Write an AWLP semantic value as versioned, copyable cat glyphs."""
    words, marks, digits, hex_digits, _ = _tables()
    glyphs = [marks["seal"]]
    for char in _draw(codec.canonical(value), words, marks, digits, hex_digits):
        if len(glyphs) >= MAX_GLYPHS:
            raise ValueError("Meowscript exceeds the glyph budget")
        glyphs.append(char)
    return "".join(glyphs)


_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:e[+-][0-9]+)?\Z", re.ASCII)


class _Reader:
    def __init__(self, text: str):
        _, self.marks, numbers, hexadecimal, self.rows = _tables()
        self.number_digits = {char: digit for digit, char in numbers.items()}
        self.hex_digits = {char: digit for digit, char in hexadecimal.items()}
        self.text = text
        self.pos = 1

    def current(self) -> str:
        if self.pos >= len(self.text):
            raise ValueError("incomplete Meowscript value")
        return self.text[self.pos]

    def value(self, depth: int = 0) -> object:
        if depth > 24:
            raise ValueError("Meowscript nesting exceeds the limit")
        char = self.current()
        self.pos += 1
        sign = self.rows.get(char)
        if sign is None:
            raise ValueError(f"unknown glyph U+{ord(char):04X}")
        if sign.kind in ("word", "relation"):
            return sign.key
        key = sign.key
        if sign.kind != "mark":
            raise ValueError("digit or number sign outside a literal")
        if key in ("null", "yes", "no"):
            return {"null": None, "yes": True, "no": False}[key]
        if key in ("map", "list"):
            return self.collection(key, depth)
        if key in ("literal", "number"):
            return self.scalar(key)
        raise ValueError("unexpected seal or closing sign")

    def collection(self, key: str, depth: int) -> dict | list:
        items, pairs = [], {}
        while self.current() != self.marks["end"]:
            item = self.value(depth + 1)
            if key == "list":
                items.append(item)
                continue
            if not isinstance(item, str) or item in pairs:
                raise ValueError("Meowscript field names must be unique strings")
            pairs[item] = self.value(depth + 1)
        self.pos += 1
        return pairs if key == "map" else items

    def scalar(self, key: str) -> str | int | float:
        allowed = self.hex_digits if key == "literal" else self.number_digits
        start = self.pos
        stop = self.text.find(self.marks["end"], start)
        if stop < 0:
            raise ValueError("unclosed Meowscript literal")
        self.pos = stop + 1
        try:
            raw = "".join(allowed[char] for char in self.text[start:stop])
            if key == "literal":
                return bytes.fromhex(raw).decode("utf-8")
            if len(raw) <= 32 and _NUMBER.fullmatch(raw):
                return float(raw) if "." in raw or "e" in raw else int(raw)
        except (KeyError, ValueError) as exc:
            raise ValueError("invalid literal glyphs or UTF-8") from exc
        raise ValueError("invalid Meowscript number")


def decode(inscription: str) -> object:
    """Read canonical glyphs. ASCII spaces and line breaks are purely typographic."""
    if len(inscription) > 2 * MAX_GLYPHS:
        raise ValueError("Meowscript input exceeds the size limit")
    text = inscription.translate(_UNWRAP)
    _, marks, _, _, _ = _tables()
    if len(text) > MAX_GLYPHS or not text.startswith(marks["seal"]):
        raise ValueError("invalid Meowscript 1 seal or length")
    reader = _Reader(text)
    value = reader.value()
    if reader.pos != len(text) or encode(value) != text:
        raise ValueError("trailing glyphs or noncanonical Meowscript spelling")
    return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="verb", required=True)
    for name in ("encode", "decode", "speak", "listen", "score", "play-score"):
        command = commands.add_parser(name)
        command.add_argument("input", type=Path)
        command.add_argument("output", type=Path)
        if name in ("speak", "listen", "score"):
            command.add_argument("--carrier", choices=cat_voice.COMPACT_PROFILES, default=cat_voice.DEFAULT_CARRIER)
        if name in ("speak", "score"):
            command.add_argument("--id", type=int)
            command.add_argument("--context", type=int)
            command.add_argument("--domains", type=Path)
            command.add_argument("--basic", action="store_true", help="compare without symbolic encodings")
        if name == "listen":
            form = command.add_mutually_exclusive_group()
            form.add_argument("--act", action="store_true", help="write the open-codebook act without its envelope")
            form.add_argument("--text", action="store_true", help="write the original plain text string")
    commands.add_parser("codebook").add_argument("output", type=Path)
    commands.add_parser("font").add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.verb == "font":
            args.output.write_bytes(files("awlp").joinpath("assets/AWLP-Meowscript.otf").read_bytes())
            return
        if args.verb == "play-score":
            data = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=_unique)
            cat_voice.Score.from_json(data).write(args.output)
            return
        if args.verb in ("score", "speak"):
            value = decode(args.input.read_text(encoding="utf-8"))
            domains = None if args.domains is None else json.loads(args.domains.read_text(encoding="utf-8"),
                                                                  object_pairs_hook=_unique)
            message = cat_voice.frame(value, ident=args.id, context=args.context, domains=domains)
            score = cat_voice.compile_score(message, carrier=args.carrier, basic=args.basic)
            if args.verb == "speak":
                score.write(args.output)
                return
            output = json.dumps(score.to_json(), indent=2)
        elif args.verb == "listen":
            message = cat_voice.read(args.input, carrier=args.carrier)
            value = cat_voice.act(message) if args.act else speech.content(message) if args.text else message
            output = encode(value)
        elif args.verb == "encode":
            value = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=_unique)
            output = encode(value)
        elif args.verb == "decode":
            output = json.dumps(decode(args.input.read_text(encoding="utf-8")), ensure_ascii=False, indent=2)
        else:
            output = json.dumps({"script": SCRIPT, "signs": [asdict(sign) for sign in signs()]},
                                ensure_ascii=False, indent=2)
        args.output.write_text(output + "\n", encoding="utf-8")
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
