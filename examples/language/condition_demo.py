"""Audit a conditional with independent recorded-cat send and receive processes."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import wave

from awlp import __version__, cat_voice, codec


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def frame_record(path: Path, packet: dict) -> dict:
    with wave.open(str(path), "rb") as wav:
        duration = wav.getnframes() / wav.getframerate()
    return {"packet": packet, "wav_sha256": sha256(path.read_bytes()).hexdigest(),
            "canonical_packet_bytes": len(codec.encode(packet)), "original_speed_seconds": duration,
            "semantic_acts": 1, "model_tokens": None}


def checked_frame(module: str, arguments: list[str], audio: Path) -> dict:
    stdout = subprocess.check_output([sys.executable, "-m", module, *arguments], encoding="utf-8", timeout=60)
    received = cat_voice.read(audio)
    if json.loads(stdout) != received:
        raise ValueError("the recorded frame differs from the announced packet")
    return received


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("runs/language-dev71/conditions"))
    parser.add_argument("--out", type=Path, default=Path("experiments/results/conditions-dev71.json"))
    args = parser.parse_args()
    rule = {"if": ["available", "?item"], "then": ["ready", "?item", "出库"], "bind": {"?item": "items"}}
    rule_file = args.work / "rule.json"
    write_json(rule_file, rule)
    binding_scope = {"items": ["甲", "乙", "丙", "丁", "戊", "己"]}
    cases = {
        "diagnostic_rows": ("rows", binding_scope,
                            [["available", "甲"], ["not", ["ready", "甲", "出库"]],
                             ["available", "乙"], ["ready", "乙", "出库"], ["not", ["ready", "乙", "出库"]],
                             ["available", "丙"], ["not", ["ready", "丁", "出库"]],
                             ["not", ["available", "戊"]], ["ready", "己", "出库"]],
                            {"甲": "true", "乙": "both", "丙": "unknown", "丁": "unknown", "戊": "false", "己": "false"}),
    }
    scope = {"items": ["甲"]}
    base, outcome = ["available", "甲"], ["ready", "甲", "出库"]
    cases.update({
        "unresolved": ("any", scope, [base], "unknown"),
        "clear": ("any", scope, [base, outcome], "false"),
        "violation": ("any", scope, [base, ["not", outcome]], "true"),
        "contested": ("any", scope, [base, outcome, ["not", outcome]], "both"),
    })
    results = {}
    for case_id, (key, domains, observations, expected) in cases.items():
        work = args.work / case_id
        schema, body, knowledge = work / "domains.json", work / "question.json", work / "knowledge.json"
        query, reply = work / "question.wav", work / "reply.wav"
        write_json(schema, domains)
        local = {"domains": domains, "facts": [{"id": f"obs:{i}", "literal": literal}
                                                for i, literal in enumerate(observations)]}
        write_json(knowledge, local)
        subprocess.run([sys.executable, "-m", "awlp.condition_language", str(rule_file), "--domains", str(schema),
                        "--mode", key, "--out", str(body)], check=True, timeout=60)
        asked = checked_frame("awlp.open_language", ["encode", str(body), str(query), "--id", "71",
                                                   "--domains", str(schema)], query)
        answered = checked_frame("awlp.open_language", ["receive", str(query), str(reply), "--knowledge", str(knowledge)], reply)
        value = answered["fields"]["value"]
        actual = {row["bind"]["?item"]: row["state"] for row in value["rows"]} if key == "rows" else value["state"]
        if actual != expected:
            raise ValueError(f"{case_id}: unexpected recorded outcome: {actual}")
        results[case_id] = {"mode": key, "expected": expected, "receiver_knowledge": local,
                            "question": frame_record(query, asked), "reply": frame_record(reply, answered)}
    write_json(args.out, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                         "model": "local AWLP reference engine", "policy": rule,
                         "command": ["python", "examples/language/condition_demo.py", *sys.argv[1:]], "cases": results})
    print("Decoded", len(results), "conditions with independent receiver evidence")


if __name__ == "__main__":
    main()
