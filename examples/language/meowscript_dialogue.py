"""Exchange actual Meowscript lines between two cats, then draw the decoded conversation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import BinaryIO
import wave

from awlp import __version__, cat_script, cat_voice, chat_compact, codec, logic, open_language
from awlp.chat_definitions import CATALOG_FIELD, Definitions

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("栗栗", "团团")
MAX_WAV_BYTES = 64 * 1024 * 1024


def take_wav(source: BinaryIO) -> bytes:
    head = source.read(4)
    size = int.from_bytes(head, "big")
    if len(head) != 4 or not 0 < size <= MAX_WAV_BYTES:
        raise ValueError("invalid WAV transport record length")
    data = source.read(size)
    if len(data) != size:
        raise ValueError("truncated WAV transport record")
    return head + data


def opposite(form: list) -> list:
    return form[1] if form[0] == "not" else ["not", form]


class Cat:
    """Only the initial private record and decoded peer reports enter local evidence."""

    def __init__(self, card: dict, carrier: str | None = None, scratch: Path | None = None):
        self.private = card["fact"]
        self.facts = [{"id": "private", "literal": self.private}]
        self.catalog = Definitions()
        self.words = chat_compact.Vocabulary()
        self.received: list[str] = []
        self.carrier = carrier
        self.scratch = scratch
        self.turn = 0

    def knowledge(self, form: list) -> dict:
        return logic.Language({"facts": self.facts}, lexicon=open_language.lexicon()).query(
            form, definitions=self.catalog.required({"ask": form}) or None,
        )

    def packet(self, act: dict) -> codec.Message:
        packet = open_language.packet(act, 2 * self.turn, context=2 * (self.turn - 1),
                                      shared_definitions=self.catalog.required(act))
        if self.carrier is not None and self.catalog.fingerprint is not None:
            packet["fields"][CATALOG_FIELD] = self.catalog.fingerprint
        return packet

    def send(self, act: dict) -> None:
        self.turn += 1
        text = cat_script.encode(act)
        packet = self.packet(cat_script.decode(text))
        if self.carrier is None:
            wire = text.encode("utf-8") + b"\n"
        else:
            path = self.scratch / "sent.wav"
            cat_voice.compile_score(self.words.pack(packet), carrier=self.carrier).write(path)
            wav = path.read_bytes()
            wire = len(wav).to_bytes(4, "big") + wav
        sys.stdout.buffer.write(wire)
        sys.stdout.buffer.flush()
        self.words.confirm(act)

    def receive(self, kind: str) -> dict:
        self.turn += 1
        packet = None
        if self.carrier is None:
            wire = sys.stdin.buffer.readline(3 * cat_script.MAX_GLYPHS + 1)
            if not wire.endswith(b"\n"):
                raise ValueError("missing Meowscript turn")
            text = wire.removesuffix(b"\n").decode("utf-8")
        else:
            path = self.scratch / "received.wav"
            path.write_bytes(take_wav(sys.stdin.buffer)[4:])
            packed = cat_voice.read(path, carrier=self.carrier)
            packet = self.words.expand(packed, catalog_id=self.catalog.fingerprint)
            text = cat_script.encode(cat_voice.act(packet))
        act = cat_script.decode(text)
        if not isinstance(act, dict) or act.get("act") != kind:
            raise ValueError(f"expected a {kind} act")
        expected = self.packet(act)
        if packet is not None and codec.encode(packet) != codec.encode(expected):
            raise ValueError("audio act has a different packet envelope")
        self.received.append(text)
        self.words.confirm(act)
        return act

    def adopt_report(self, reported: dict, for_fact: list) -> None:
        claim = reported["claim"]
        if reported["source"] != "我" or claim not in (for_fact, opposite(for_fact)):
            raise ValueError("received report does not answer the outstanding evidence question")
        self.facts.append({"id": "peer-report", "literal": claim})

    def initiate(self, definition: dict) -> None:
        proposal = {"act": "define", "define": [definition]}
        self.send(proposal)
        self.catalog.confirm(proposal)
        question = self.receive("ask")["ask"]
        state = self.knowledge(question)["state"]
        if question not in definition["body"][1:] or state not in {"true", "false"}:
            raise ValueError("the requested clue cannot be answered from my private observation")
        self.send({"act": "report", "source": "我", "claim": question if state == "true" else opposite(question)})
        missing, = [clause for clause in definition["body"][1:] if self.knowledge(clause)["state"] == "unknown"]
        self.adopt_report(self.receive("report"), missing)
        target = [definition["name"]]
        self.send({"act": "ask", "ask": target})
        verdict = self.receive("assert")["claim"]
        result = self.knowledge(target)["state"]
        if result not in {"true", "false"} or verdict != (target if result == "true" else opposite(target)):
            raise ValueError("conclusion differs from my evidence")
        go_home = ["located", "小猫", "窝"]
        self.send({"act": "propose", "goal": go_home if result == "true" else opposite(go_home)})

    def answer(self) -> None:
        proposal = self.receive("define")
        self.catalog.confirm(proposal)
        definition, = proposal["define"]
        clauses = definition["body"][1:]
        needed, = [clause for clause in clauses if self.knowledge(clause)["state"] == "unknown"]
        self.send({"act": "ask", "ask": needed})
        self.adopt_report(self.receive("report"), needed)
        # Only offer the private record pertinent to the received definition.
        if self.private not in [option for clause in clauses for option in (clause, opposite(clause))]:
            raise ValueError("my private observation does not address the term")
        self.send({"act": "report", "source": "我", "claim": self.private})
        target = self.receive("ask")["ask"]
        result = self.knowledge(target)["state"]
        if target != [definition["name"]] or result not in {"true", "false"}:
            raise ValueError("cannot settle this term")
        self.send({"act": "assert", "claim": target if result == "true" else opposite(target)})
        self.receive("propose")


def _worker(carrier: str | None = None, scratch: Path | None = None) -> None:
    # The coordinator gives each process exactly one private observation. All subsequent lines are glyphs.
    card = json.loads(sys.stdin.buffer.readline())
    cat = Cat(card, carrier, scratch)
    if "definition" in card:
        cat.initiate(card["definition"])
    else:
        cat.answer()
    receipt = {"received": cat.received, "local_evidence": cat.facts,
               "catalog": cat.catalog.snapshot(), "proof": cat.knowledge([cat.catalog.entries[0]["name"]])}
    sys.stdout.buffer.write(json.dumps(receipt, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


def _claim(form: list) -> str:
    op, *args = form
    if op == "and":
        return "，而且".join(map(_claim, args))
    if op == "not":
        return f"{args[0][1]}是干的" if args[0][0] == "wet" else f"不满足「{args[0][0]}」的条件"
    if op == "wet":
        return f"{args[0]}是湿的"
    if op == "located":
        return f"{args[0]}在{'窗边' if args[1] == '窗' else args[1] + '里'}"
    if not args:
        return f"满足「{op}」的条件"
    raise ValueError(f"no Chinese gloss for {op}")


def chinese(act: dict) -> str:
    """Gloss the decoded act and its actual arguments, independent of turn number."""
    kind = act["act"]
    if kind == "define":
        word, = act["define"]
        return f"我们把「{_claim(word['body'])}」叫作「{word['name']}」。"
    if kind == "ask":
        return _claim(act["ask"]) + "吗？"
    if kind == "report":
        return f"{act['source']}确认，{_claim(act['claim'])}。"
    if kind == "assert":
        return _claim(act["claim"]) + "。"
    if kind == "propose":
        goal = act["goal"]
        if goal[0] == "not":
            _, who, place = goal[1]
            return f"那就先别让{who}去{place}里。"
        _, who, place = goal
        return f"那就请{who}去{place}里吧。"
    raise ValueError(f"no Chinese gloss for {kind}")


def _measure_audio(path: Path, wav_bytes: bytes, carrier: str, words: chat_compact.Vocabulary,
                   terms: Definitions) -> tuple[str, dict]:
    path.write_bytes(wav_bytes)
    packed = cat_voice.read(path, carrier=carrier)
    packet = words.expand(packed, catalog_id=terms.fingerprint)
    score = cat_voice.compile_score(packed, carrier=carrier)
    plain = {**packet, "fields": {key: value for key, value in packet["fields"].items() if key != CATALOG_FIELD}}
    basic = cat_voice.compile_score(plain, carrier=carrier, basic=True)
    baseline_path = path.with_name(path.stem + "-baseline.wav")
    basic.write(baseline_path)
    if codec.encode(cat_voice.read(baseline_path, carrier=carrier)) != codec.encode(plain):
        raise ValueError("baseline sound did not recover the same uncompressed act")
    with wave.open(str(path), "rb") as wav:
        samples = wav.getnframes()
    with wave.open(str(baseline_path), "rb") as wav:
        basic_samples = wav.getnframes()
    if samples != sum(call.slot_samples for call in score.calls()):
        raise ValueError("captured WAV does not match the compiled score duration")
    stats = {"samples": samples, "seconds": samples / cat_voice.RATE, "calls": len(score.symbols),
             "canonical_packet_bytes": len(codec.encode(plain)), "wav_sha256": sha256(wav_bytes).hexdigest(),
             "basic_calls": len(basic.symbols), "basic_seconds": basic_samples / cat_voice.RATE,
             "basic_file": baseline_path.name, "basic_wav_sha256": sha256(baseline_path.read_bytes()).hexdigest()}
    act = cat_voice.act(packet)
    words.confirm(act)
    terms.confirm(act)
    return cat_script.encode(act), stats


def exchange(*, wet: bool, carrier: str | None = None, audio_dir: Path | None = None) -> dict:
    moon, damp = ["located", "月亮", "窗"], ["wet", "窝"]
    cards = ({"fact": moon, "definition": {"name": "月窝", "params": [], "body": ["and", moon, opposite(damp)]}},
             {"fact": damp if wet else opposite(damp)})
    command = [sys.executable, str(Path(__file__).resolve()), "--worker"]
    cmds = [command, command]
    if carrier is not None:
        scratch = [audio_dir / "left", audio_dir / "right"]
        for folder in scratch:
            folder.mkdir(parents=True, exist_ok=True)
        cmds = [[*command, carrier, str(folder)] for folder in scratch]
    rows = []
    vocabulary, definitions = chat_compact.Vocabulary(), Definitions()
    with subprocess.Popen(cmds[0], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(cmds[1], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b, \
            ThreadPoolExecutor(max_workers=1) as reads:
        peers = (a, b)
        try:
            for peer, card in zip(peers, cards, strict=True):
                peer.stdin.write(json.dumps(card, ensure_ascii=False).encode("utf-8") + b"\n")
                peer.stdin.flush()
            for index in range(7):
                sender, receiver = index % 2, (index + 1) % 2
                source = peers[sender].stdout
                extra = {}
                if carrier is None:
                    wire = reads.submit(source.readline).result(timeout=20)
                    if not wire.endswith(b"\n"):
                        raise ValueError(f"{NAMES[sender]} did not send a complete turn")
                    text = wire.removesuffix(b"\n").decode("utf-8")
                else:
                    wire = reads.submit(take_wav, source).result(timeout=45)
                    path = audio_dir / f"turn-{index + 1}.wav"
                    text, stats = _measure_audio(path, wire[4:], carrier, vocabulary, definitions)
                    extra = {"audio": {"file": path.name, **stats}}
                act = cat_script.decode(text)
                peers[receiver].stdin.write(wire)
                peers[receiver].stdin.flush()
                rows.append({"speaker": NAMES[sender], "turn": index + 1, "meowscript": text,
                             "decoded": act, "chinese": chinese(act), **extra})
            receipts = [json.loads(reads.submit(p.stdout.readline).result(timeout=20)) for p in peers]
            if any(p.wait(timeout=10) for p in peers):
                raise ValueError("a cat did not finish the conversation")
        finally:
            for peer in peers:
                if peer.poll() is None:
                    peer.kill()
    for index, receipt in enumerate(receipts):
        if receipt["received"] != [row["meowscript"] for row in rows[1 - index::2]]:
            raise ValueError("cat's decoded input does not match the relayed glyphs")
        expected = [{"id": "private", "literal": cards[index]["fact"]},
                    {"id": "peer-report", "literal": cards[1 - index]["fact"]}]
        if receipt["local_evidence"] != expected:
            raise ValueError("the endpoint evidence does not match its card and the peer's decoded report")
    return {"cards": dict(zip(NAMES, cards, strict=True)), "turns": rows,
            "endpoint_receipts": dict(zip(NAMES, receipts, strict=True))}


def draw(transcript: dict, output: Path, cjk: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    from render_meowscript import FONT, INK, MUTED

    font = {n: ImageFont.truetype(cjk, n) for n in (24, 26, 32, 36, 90)}
    glyph = ImageFont.truetype(FONT, 48)
    avatar = ImageFont.truetype(FONT, 81)
    sheet = Image.new("RGB", (1440, 2135), "#F7EFE1")
    ink = ImageDraw.Draw(sheet)

    def label(x: int, y: int, text: str, size: int, color: str = INK) -> None:
        ink.text((x, y), text, font=font[size], fill=color, anchor="lt")

    label(85, 58, "AWLP  /  MEOWSCRIPT 1", 26, "#8A4E60")
    label(76, 112, "今晚有个「月窝」", 90)
    label(84, 238, "两只猫各知道一件事，七句话拼出一个答案。", 32, MUTED)
    ink.ellipse((1180, 67, 1354, 241), fill="#E9DDF0")
    ink.text((1195, 58), cat_script.encode("月亮")[1], font=ImageFont.truetype(FONT, 144), fill="#71548A")

    # Every shown sign comes from the relayed glyph strings. Wrap only between complete glyphs.
    colors = ("#9A4963", "#386C6A")
    palettes = ("#FFFBF4", "#EFF6F0")
    y = 320
    for row in transcript["turns"]:
        side = NAMES.index(row["speaker"])
        base = 85 if side == 0 else 149
        inscription = row["meowscript"]
        chunks = [inscription[i:i + 24] for i in range(0, len(inscription), 24)]
        height = 142 + len(chunks) * 44
        ink.rounded_rectangle((base, y, base + 1204, y + height), 27, fill=palettes[side], outline="#E6D8C9", width=2)
        ink.text((base + 18, y - 3), cat_script.encode("猫" if side == 0 else "小猫")[1], font=avatar, fill=colors[side])
        label(base + 84, y + 26, row["speaker"], 26, colors[side])
        for level, line in enumerate(chunks):
            ink.text((base + 32, y + 65 + level * 44), line, font=glyph, fill=INK, anchor="lt")
        label(base + 34, y + height - 63, row["chinese"], 32)
        y += height + 16
    label(86, y + 8, "字形和中文字幕逐句取自实际接收解码。", 24, MUTED)
    sheet.crop((0, 0, 1440, y + 68)).save(output, optimize=True)


def main() -> None:
    if sys.argv[1:] == ["--worker"]:
        _worker()
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        _worker(sys.argv[2], Path(sys.argv[3]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--cjk-font", type=Path)
    parser.add_argument("--voice", choices=cat_voice.COMPACT_PROFILES, help="carry turns as recorded cat WAVs")
    args = parser.parse_args()
    version = __version__.rsplit(".", 1)[-1]
    label = f"meowscript-{'spoken-' if args.voice else ''}dialogue-{version}"
    args.work = args.work or ROOT / "runs" / label
    args.out = args.out or ROOT / "experiments" / "results" / (label + ".json")
    main_case = exchange(wet=False, carrier=args.voice, audio_dir=args.work / "main")
    control = exchange(wet=True, carrier=args.voice, audio_dir=args.work / "counterfactual")
    if (main_case["endpoint_receipts"]["团团"]["proof"]["state"],
            control["endpoint_receipts"]["团团"]["proof"]["state"]) != ("true", "false"):
        raise ValueError("changing the private clue did not change the verified verdict")
    record = {"version": __version__, "script": cat_script.SCRIPT, "date": date.today().isoformat(), "seed": None,
              "model": "deterministic local dialogue and logic policies in separate processes",
              "command": ["python", "examples/language/meowscript_dialogue.py", *sys.argv[1:]],
              "transport": "WAV bytes with existing compact conversation frames; baseline uses standalone frames" if args.voice else
              "UTF-8 Meowscript lines only after private cards were loaded", "carrier": args.voice,
              "conversation": main_case, "counterfactual": control}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(codec.canonical(record), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.work / "conversation.meow").write_text(
        "\n".join(row["meowscript"] for row in main_case["turns"]) + "\n", encoding="utf-8",
    )
    if args.cjk_font:
        draw(main_case, args.work / "月窝.png", args.cjk_font)
    for row in main_case["turns"]:
        print(f"{row['speaker']}  {row['chinese']}")


if __name__ == "__main__":
    main()
