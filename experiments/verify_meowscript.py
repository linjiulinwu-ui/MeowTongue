"""Verify the written sample against canonical AWLP packets, plus a real WAV exchange."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
import wave

from awlp import __version__, cat_script, codec, logic, open_language
from awlp.chat_definitions import Definitions
from awlp.meow_compact import COMPACT_PROFILES, read_compact, write_compact

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/language/meowscript-demo.json"


def verify(folder: Path) -> dict:
    acts = json.loads(SAMPLE.read_text(encoding="utf-8"))
    claim = ["located", "小猫", "窝"]
    acts.extend(({"act": "report", "claim": claim, "source": "铃铛日志"},
                 {"act": "challenge", "claim": claim}, {"act": "correct", "claim": claim},
                 {"act": "clarify", "detail": "你指的是哪一只小猫？"},
                 {"act": "propose", "goal": claim, "when": ["wet", "庭院"]}))
    domains = {"猫们": ["小猫"]}
    knowledge = logic.Language({"domains": domains, "facts": [
        {"id": "observed_home", "literal": claim},
        {"id": "observed_dry", "literal": ["not", ["wet", "窝"]]},
        {"id": "observed_rain", "literal": ["weather_at", "雨", "庭院"]},
    ]}, lexicon=open_language.lexicon())
    catalog = Definitions()
    rows = []
    for ident, act in enumerate(acts, 1):
        text = cat_script.encode(act)
        restored = cat_script.decode(text)
        dependencies = catalog.required(act)
        original = open_language.packet(act, ident, domains=domains, context=ident - 1,
                                        shared_definitions=dependencies)
        packet = open_language.packet(restored, ident, domains=domains, context=ident - 1,
                                      shared_definitions=dependencies)
        binary = codec.encode(packet)
        if codec.encode(original) != binary:
            raise RuntimeError("the restored act changed its AWLP frame")
        reply = open_language.answer(packet, knowledge, shared_definitions=dependencies)
        if reply["kind"] != "ack":
            raise RuntimeError("the receiver rejected the restored act")
        if act["act"] == "define":
            catalog.confirm(restored)
        rows.append({"original": act, "written": text, "restored": restored, "frame_sha256": sha256(binary).hexdigest(),
                     "glyph_count": len(text), "reply_state": reply["fields"]["state"]})

    question = cat_script.decode(rows[1]["written"])
    packet = open_language.packet(question, 20, domains=domains)
    question_path, answer_path = folder / "question.wav", folder / "answer.wav"
    profile = COMPACT_PROFILES["brief-meow"]
    write_compact(packet, question_path, profile=profile, dense_logic=True, packed_replies=True)
    received = read_compact(question_path, profile=profile)
    if codec.encode(received) != codec.encode(packet):
        raise RuntimeError("decoded question packet differed from the written input")
    answer = open_language.answer(received, knowledge)
    answer["id"] = 21  # Stable fixture identifier so the saved WAV is exactly reproducible.
    write_compact(answer, answer_path, profile=profile, dense_logic=True, packed_replies=True)
    echo = read_compact(answer_path, profile=profile)
    result_text = cat_script.encode(echo)
    if codec.encode(cat_script.decode(result_text)) != codec.encode(answer) or echo["fields"]["state"] != "true":
        raise RuntimeError("the written answer differed from the verified WAV reply")
    (folder / "answer.meow").write_text(result_text + "\n", encoding="utf-8")
    audio = {}
    for path in (question_path, answer_path):
        with wave.open(str(path), "rb") as sound:
            audio[path.name] = {"samples": sound.getnframes(), "rate_hz": sound.getframerate(),
                                "seconds": sound.getnframes() / sound.getframerate(),
                                "sha256": sha256(path.read_bytes()).hexdigest()}
    return {"version": __version__, "script": cat_script.SCRIPT, "date": date.today().isoformat(),
            "command": ["python", "experiments/verify_meowscript.py", *sys.argv[1:]],
            "python": platform.python_version(), "seed": None, "model": "deterministic local rule engine",
            "wire_format": "existing AWLP frame", "lexicon_fingerprint": open_language.lexicon().fingerprint,
            "signs": len(cat_script.signs()), "relations": len(open_language.lexicon().entries), "round_trips": rows,
            "wav_exchange": {"carrier": "brief-meow", "audio": audio, "decoded_question": received,
                             "decoded_answer": echo, "written_answer": result_text}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("runs/meowscript-dev61"))
    parser.add_argument("--out", type=Path, default=Path("experiments/results/meowscript-dev61.json"))
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = verify(args.work)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{result['signs']} signs, {len(result['round_trips'])} exact packet round trips, verified two WAVs")
