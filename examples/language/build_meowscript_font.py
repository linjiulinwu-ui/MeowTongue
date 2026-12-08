"""Build the bundled Meowscript font with fontTools; no fetched artwork is used."""

import argparse
from math import cos, hypot, radians, sin
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen

from awlp.cat_script import signs


class Ink:
    def __init__(self, pen: T2CharStringPen, x: float = 0, y: float = 0, scale: float = 1):
        self.pen, self.x, self.y, self.scale = pen, x, y, scale

    def patch(self, x: float, y: float, scale: float) -> "Ink":
        return Ink(self.pen, self.x + self.scale * x, self.y + self.scale * y, self.scale * scale)

    def polygon(self, *points: tuple[float, float]) -> None:
        # Keep overlapping stroke contours in the same direction for non-zero fill.
        area = sum(x1 * y2 - y1 * x2 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))
        if area < 0:
            points = points[::-1]
        units = [(round((self.x + x * self.scale) * 10), round((80 - self.y - y * self.scale) * 10))
                 for x, y in points]
        self.pen.moveTo(units[0])
        for point in units[1:]:
            self.pen.lineTo(point)
        self.pen.closePath()

    def dot(self, x: float, y: float, size: float = 4, height: float | None = None) -> None:
        high = size if height is None else height
        self.polygon(*[(x + cos(radians(t)) * size, y + sin(radians(t)) * high) for t in range(0, 360, 15)])

    def line(self, *points: tuple[float, float], width: float = 5) -> None:
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            length = hypot(x2 - x1, y2 - y1)
            if not length:
                continue
            x, y = (y1 - y2) * width / (2 * length), (x2 - x1) * width / (2 * length)
            self.polygon((x1 + x, y1 + y), (x2 + x, y2 + y), (x2 - x, y2 - y), (x1 - x, y1 - y))
        for x, y in points:
            self.dot(x, y, width / 2)

    def arc(self, x: float, y: float, rx: float, ry: float, start: int = 0, stop: int = 360,
            width: float = 5) -> None:
        step = max(6, (stop - start) // 16)
        angles = [*range(start, stop, step), stop]
        self.line(*[(x + rx * cos(radians(t)), y + ry * sin(radians(t))) for t in angles], width=width)


def cat(i: Ink) -> None:
    i.line((19, 48), (17, 21), (36, 33), (58, 33), (77, 21), (75, 49))
    i.arc(47, 51, 29, 20, 0, 180)
    i.dot(35, 49, 3)
    i.dot(59, 49, 3)
    i.polygon((43, 55), (51, 55), (47, 59))
    i.line((13, 54), (25, 56), width=3)
    i.line((69, 56), (81, 54), width=3)


def paw(i: Ink) -> None:
    i.dot(48, 58, 15, 12)
    for x, y in ((28, 46), (39, 33), (55, 33), (67, 46)):
        i.dot(x, y, 5, 6)


def open_witness(i: Ink) -> None:
    i.arc(47, 48, 28, 27, 28, 332, width=5)
    paw(i.patch(18, 15, .58))


def home(i: Ink) -> None:
    i.line((18, 45), (47, 23), (76, 45), (70, 45), (70, 69), (24, 69), (24, 45))
    i.arc(47, 64, 10, 10, 180, 360)


def fish(i: Ink) -> None:
    i.arc(42, 49, 21, 14)
    i.line((63, 49), (76, 37), (76, 61), (63, 49))
    i.dot(32, 47, 3)


def moon(i: Ink) -> None:
    i.arc(46, 48, 23, 23, 30, 285)
    i.arc(58, 39, 17, 17, 47, 219)
    i.line((69, 27), (69, 37), width=3)
    i.line((64, 32), (74, 32), width=3)


def bell(i: Ink) -> None:
    i.arc(47, 48, 16, 18, 180, 360)
    i.line((31, 48), (26, 61), (68, 61), (63, 48))
    i.dot(47, 67, 5, 4)
    i.dot(47, 27, 4)


def bowl(i: Ink) -> None:
    i.arc(47, 46, 25, 20, 0, 180)
    i.line((22, 46), (72, 46))


def drop(i: Ink) -> None:
    i.line((47, 24), (65, 48))
    i.line((29, 48), (47, 24))
    i.arc(47, 48, 18, 20, 0, 180)


def star(i: Ink) -> None:
    i.line((47, 23), (52, 42), (72, 47), (52, 53), (47, 71),
           (42, 53), (22, 47), (42, 42), (47, 23))


def loop(i: Ink) -> None:
    i.arc(41, 44, 17, 17)
    i.line((54, 57), (69, 71))


def eye(i: Ink) -> None:
    i.arc(47, 54, 27, 19, 200, 340)
    i.arc(47, 39, 27, 18, 20, 160)
    i.dot(47, 47, 7)


def heart(i: Ink) -> None:
    i.arc(36, 42, 11, 11, 170, 360)
    i.arc(58, 42, 11, 11, 180, 370)
    i.line((25, 43), (47, 68), (69, 43))


def sprout(i: Ink) -> None:
    i.line((47, 70), (47, 37), (35, 28))
    i.arc(34, 41, 14, 7, 35, 315)
    i.arc(59, 42, 14, 7, 220, 500)


def speech(i: Ink) -> None:
    i.arc(47, 46, 25, 17, 115, 420)
    i.line((59, 61), (34, 72), (36, 61))
    for x in (36, 47, 58):
        i.dot(x, 47, 2.5)


def book(i: Ink) -> None:
    i.line((47, 34), (22, 29), (22, 64), (47, 69), (72, 64), (72, 29), (47, 34), (47, 69))


def clock(i: Ink) -> None:
    i.arc(47, 47, 22, 22)
    i.line((47, 32), (47, 47), (58, 55))


def two(i: Ink) -> None:
    i.arc(35, 48, 13, 15)
    i.arc(59, 48, 13, 15)


def pin(i: Ink) -> None:
    i.arc(47, 39, 15, 15, 142, 398)
    i.line((35, 48), (47, 68), (59, 48))
    i.dot(47, 39, 4)


def ask(i: Ink) -> None:
    i.line((25, 54), (24, 28), (43, 36), (50, 51))
    i.arc(49, 49, 17, 13, 10, 166)
    i.line((58, 35), (70, 30), width=3)
    i.line((63, 42), (75, 42), width=3)


def check(i: Ink) -> None:
    i.line((28, 48), (42, 62), (67, 33), width=7)


def turned_tail(i: Ink) -> None:
    i.arc(40, 44, 15, 15, 15, 280, width=6)
    i.line((43, 29), (35, 47), (62, 64), width=6)
    i.dot(66, 42, 3.5)


def leap(i: Ink) -> None:
    i.arc(48, 54, 22, 18, 182, 346, width=5)
    i.line((63, 47), (74, 51), (75, 40), width=4)
    i.dot(25, 63, 5)
    i.dot(73, 63, 5)


def ends(i: Ink) -> None:
    i.arc(45, 52, 17, 15, -90, 160)
    i.arc(41, 56, 8, 7, 135, 355)
    i.dot(39, 26, 3.2)


def open_list(i: Ink) -> None:
    i.line((58, 70), (43, 58), (39, 41), (43, 24), (62, 37))
    i.line((46, 53), (59, 52), width=3)


def open_map(i: Ink) -> None:
    i.line((37, 58), (32, 31), (48, 38), (63, 27), (62, 55))
    i.line((37, 58), (50, 66), (62, 55))
    i.dot(43, 48, 3)
    i.dot(53, 46, 3)


def literal(i: Ink) -> None:
    i.line((33, 58), (54, 30), (63, 37), (43, 65), (31, 69), (33, 58), (43, 65))


def number(i: Ink) -> None:
    i.line((34, 29), (29, 65))
    i.line((53, 29), (48, 65))
    i.line((22, 41), (64, 41))
    i.line((19, 53), (61, 53))


def empty(i: Ink) -> None:
    i.arc(47, 47, 17, 17)
    i.line((35, 60), (59, 34), width=3)


def rain(i: Ink) -> None:
    i.arc(35, 43, 12, 10, 100, 295)
    i.arc(46, 36, 13, 10, 208, 360)
    i.arc(59, 43, 12, 10, 250, 449)
    for x in (35, 48, 61):
        i.line((x, 59), (x - 3, 66), width=4)


def sun(i: Ink) -> None:
    i.arc(47, 47, 13, 13)
    for angle in range(0, 360, 45):
        a = radians(angle)
        i.line((47 + 20 * cos(a), 47 + 20 * sin(a)), (47 + 26 * cos(a), 47 + 26 * sin(a)), width=4)


def gate(i: Ink) -> None:
    i.arc(47, 41, 17, 14, 180, 360)
    i.line((30, 41), (30, 69), (64, 69), (64, 41))
    i.dot(55, 55, 3)


def window(i: Ink) -> None:
    i.line((27, 28), (67, 28), (67, 68), (27, 68), (27, 28))
    i.line((47, 28), (47, 68), width=4)
    i.line((27, 48), (67, 48), width=4)


def yarn(i: Ink) -> None:
    i.arc(42, 46, 20, 19)
    i.line((26, 42), (44, 28), (57, 36), (28, 54), (39, 63), (60, 48))
    i.arc(76, 61, 14, 7, 0, 180)


def dots(i: Ink, code: int, y: float = 72) -> None:
    for bit in range(4):
        x = 32 + bit * 10
        if code & (1 << (3 - bit)):
            i.dot(x, y, 3.2)
        else:
            i.line((x - 1.5, y), (x + 1.5, y), width=2)


GROUPS = {"reference": pin, "composition": bowl, "space": home, "time": clock, "quantity": number,
          "state": bell, "event": star, "evidence": eye, "communication": speech, "plans": book,
          "access": gate, "trade": fish, "computing": loop, "environment": sprout, "social": heart}

MARKS = {"seal": cat, "map": open_map, "list": open_list, "end": ends, "literal": literal,
         "number": number, "null": empty, "yes": check, "no": turned_tail}

OBJECTS = {"猫": cat, "小猫": paw, "窝": home, "鱼": fish, "月亮": moon, "星星": star, "太阳": sun,
           "雨": rain, "水": drop, "碗": bowl, "窗": window, "门": gate, "铃铛": bell, "毛线球": yarn,
           "庭院": sprout, "风": speech, "雪": star, "回窝约定": home,
           "?猫": paw, "?处": pin, "猫们": cat, "我": heart, "你": eye}

WORDS = {"act": speech, "ask": ask, "assert": paw, "report": speech, "challenge": eye, "correct": literal,
         "clarify": loop, "define": book, "propose": sprout, "request": leap, "claim": speech,
         "goal": pin, "when": leap, "name": literal, "params": number, "body": book,
         "true": check, "false": turned_tail, "unknown": ask, "both": two, "and": two, "or": sprout,
         "not": turned_tail, "implies": leap, "iff": two, "forall": sun, "exists": star,
         "count.atleast": number, "count.atmost": number, "count.exactly": number,
         "eq": two, "lt": leap, "le": leap, "gt": leap, "ge": leap, "add": star, "sub": ends, "mul": turned_tail}

RELATION_ICONS = {"located": pin, "near": two, "wet": drop, "weather_at": rain, "observed": eye,
                  "asks_about": ask, "contains": bowl, "before": clock, "grows_in": sprout}


def sign_art(i: Ink, sign) -> None:
    if sign.kind == "mark":
        MARKS[sign.key](i)
    elif sign.kind == "digit":
        dots(i, int(sign.key, 16), 47)
        i.arc(47, 47, 27, 12)
    elif sign.kind == "number-mark":
        if sign.key == ".":
            i.dot(47, 53, 5)
        elif sign.key == "e":
            leap(i.patch(19, 17, .60))
            i.dot(65, 31, 3)
        else:
            i.line((36, 47), (58, 47))
            if sign.key == "+":
                i.line((47, 36), (47, 58))
    elif sign.kind == "relation":
        icon = RELATION_ICONS.get(sign.key, GROUPS[sign.group])
        if sign.key in RELATION_ICONS and icon != GROUPS[sign.group]:
            icon(i.patch(14, -2, .72))
            i.arc(72, 27, 6, 6, width=3)
        else:
            icon(i.patch(14, -3, .72))
        dots(i, sign.index)
    elif sign.key == "exists.open":
        open_witness(i)
    elif sign.key in OBJECTS:
        OBJECTS[sign.key](i.patch(8, -2, .83))
        if sign.key in ("?猫", "?处", "雪", "回窝约定", "猫们"):
            i.dot(47, 67, 3.5)
    else:
        WORDS.get(sign.key, book)(i.patch(14, -4, .72))
        # Two rows of marks keep the grammar signs distinct even with shared radicals.
        code = ord(sign.char) - 0xE100
        dots(i, code & 15, 66)
        for bit in range(3):
            if code >> (bit + 4) & 1:
                i.dot(37 + bit * 10, 75, 2.3)


def build(output: Path) -> None:
    chars = {ord(sign.char): f"uni{ord(sign.char):04X}" for sign in signs()}
    order = [".notdef", "space", *chars.values()]
    shapes = {name: T2CharStringPen(940 if name != "space" else 450, None).getCharString()
              for name in order[:2]}
    for sign in signs():
        pen = T2CharStringPen(940, None)
        sign_art(Ink(pen), sign)
        shapes[chars[ord(sign.char)]] = pen.getCharString()
    font = FontBuilder(1000, isTTF=False)
    font.font.recalcTimestamp = False
    font.setupHead(created=3_878_346_240, modified=3_878_346_240)
    font.setupGlyphOrder(order)
    font.setupCharacterMap({32: "space", **chars})
    font.setupCFF("AWLP-Meowscript", {"FullName": "AWLP Meowscript", "FamilyName": "AWLP Meowscript",
                                     "Weight": "Regular"}, shapes, {})
    font.setupHorizontalMetrics({name: (450 if name == "space" else 940, 0) for name in order})
    font.setupHorizontalHeader(ascent=830, descent=-170)
    font.setupNameTable({"familyName": "AWLP Meowscript", "styleName": "Regular",
                         "uniqueFontIdentifier": "AWLP Meowscript 1.1", "fullName": "AWLP Meowscript Regular",
                         "psName": "AWLP-Meowscript", "version": "Version 1.1"})
    font.setupOS2(sTypoAscender=830, sTypoDescender=-170, usWinAscent=830, usWinDescent=170)
    font.setupPost()
    font.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
