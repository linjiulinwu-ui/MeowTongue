"""Render a read-along Meowscript primer from the real font and encoded sentences."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from awlp.cat_script import encode, signs

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "src/awlp/assets/AWLP-Meowscript.otf"
SAMPLE = Path(__file__).with_name("meowscript-demo.json")

PAPER, INK, MUTED, LINE = "#FBF5E9", "#33273E", "#695D71", "#EFDFCE"
COLORS = ("#A24463", "#68518A", "#367273", "#795139", "#8B5F24", "#A24463")

FAMILIES = {"reference": "指代", "composition": "组成", "space": "空间", "time": "时间",
            "quantity": "量值", "state": "状态", "event": "事件", "evidence": "证据",
            "communication": "沟通", "plans": "计划", "access": "权限", "trade": "交易",
            "computing": "计算", "environment": "环境", "social": "社会活动"}


def preview(output: Path, cjk: Path) -> None:
    image = Image.new("RGB", (1440, 1360), PAPER)
    draw = ImageDraw.Draw(image)

    def text(x: int, y: int, content: str, size: int, color: str = INK, anchor: str = "lt") -> None:
        draw.text((x, y), content, fill=color, font=ImageFont.truetype(cjk, size), anchor=anchor)

    def glyph(x: float, y: int, char: str, size: int, color: str = INK) -> None:
        draw.text((x, y), char, font=ImageFont.truetype(FONT, size), fill=color, anchor="mt")

    index = {row.char: row for row in signs()}
    words = dict((row.key, row.char) for row in signs() if row.kind in ("word", "relation"))
    text(87, 62, "AWLP   /   MEOWSCRIPT 1", 27, "#8A425F")
    text(78, 119, "猫猫象形文字", 112)
    text(87, 265, "从一枚小爪印，到一句完整的话。", 37, MUTED)

    draw.ellipse((1090, 56, 1334, 300), fill="#F0DBEB")
    glyph(1212, 100, encode("猫")[1], 185, "#8A425F")
    draw.ellipse((1092, 68, 1107, 83), fill="#DB9B79")
    draw.ellipse((1334, 236, 1347, 249), fill="#D6B067")

    for col, (name, short) in enumerate((
        ("小猫", "小猫"), ("窝", "窝"), ("鱼", "鱼"), ("月亮", "月亮"), ("雨", "雨"), ("铃铛", "铃铛"),
    )):
        x = 82 + col * 216
        draw.rounded_rectangle((x, 357, x + 194, 541), 26, fill="#FFFBF5", outline=LINE, width=2)
        glyph(x + 97, 391, words[name], 112, COLORS[col])
        text(x + 97, 493, short, 29, MUTED, "mt")

    text(88, 603, "三句猫猫话", 47)
    text(1350, 622, "按从左到右的顺序读", 27, MUTED, "rt")
    acts = json.loads(SAMPLE.read_text(encoding="utf-8"))
    captions = ("小猫在窝里。", "窝没有湿，对吗？", "要是庭院下雨，就请小猫到窝里去。")
    for row, (caption, act) in enumerate(zip(captions, acts[:3], strict=True)):
        y = 684 + row * 184
        draw.rounded_rectangle((82, y, 1358, y + 160), 28, fill="#FFFBF5", outline=LINE, width=2)
        text(114, y + 113, caption, 32, INK)
        for offset, char in enumerate(encode(act)):
            sign = index[char]
            color = "#A1838C" if sign.kind == "mark" else COLORS[0 if sign.kind == "relation" else 1]
            glyph(117 + offset * 64, y + 27, char, 56, color)

    draw.line((84, 1276, 1355, 1276), fill=LINE, width=2)
    text(86, 1303, "左边小猫印标记书写版本。词形下的小点帮助区分同族字。", 26, MUTED)
    image.save(output, optimize=True)


def atlas(output: Path, cjk: Path) -> None:
    """Show every assigned code point in the actual font, with its reading label."""
    entries = signs()
    sections = (("起笔、收笔和数字", [s for s in entries if s.kind in {"mark", "digit", "number-mark"}]),
                ("语法与常用词", [s for s in entries if s.kind == "word"]),
                *((label, [s for s in entries if s.group == group]) for group, label in FAMILIES.items()))
    columns, cell_w, cell_h = 10, 139, 109
    height = 294 + sum(49 + ((len(rows) + columns - 1) // columns) * cell_h + 18 for _, rows in sections)
    image = Image.new("RGB", (1510, height), PAPER)
    draw = ImageDraw.Draw(image)
    fonts = {size: ImageFont.truetype(cjk, size) for size in (14, 17, 21, 25, 30, 69)}
    script = ImageFont.truetype(FONT, 65)
    draw.text((60, 48), "AWLP   /   MEOWSCRIPT 1", font=fonts[25], fill=COLORS[0])
    draw.text((54, 92), "猫猫象形文字 · 全字表", font=fonts[69], fill=INK)
    draw.text((59, 193), "字形下方是中文读法和字符码位。关系字按词义分族。", font=fonts[25], fill=MUTED)
    top = 260
    for index, (title, rows) in enumerate(sections):
        color = COLORS[index % len(COLORS)]
        draw.text((59, top), title, font=fonts[30], fill=color)
        top += 49
        for offset, sign in enumerate(rows):
            col, row = offset % columns, offset // columns
            x, y = 59 + col * cell_w, top + row * cell_h
            draw.rounded_rectangle((x, y, x + cell_w - 8, y + cell_h - 7), 13, fill="#FFFBF5", outline=LINE)
            draw.text((x + 66, y + 10), sign.char, font=script, fill=color, anchor="mt")
            label_font = fonts[21 if fonts[21].getlength(sign.label) <= cell_w - 17 else 17]
            draw.text((x + 66, y + 56), sign.label, font=label_font, fill=INK, anchor="mt")
            draw.text((x + 66, y + 81), f"U+{ord(sign.char):04X}", font=fonts[14], fill=MUTED, anchor="mt")
        top += ((len(rows) + columns - 1) // columns) * cell_h + 18
    image.save(output, optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cjk-font", type=Path, required=True, help="installed Chinese caption font")
    parser.add_argument("--atlas", action="store_true", help="render all assigned signs")
    args = parser.parse_args()
    (atlas if args.atlas else preview)(args.output, args.cjk_font)
