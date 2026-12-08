"""Audit an actual event-order question over independent recorded-cat WAV exchanges."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import wave

from awlp import __version__, cat_voice, codec, time_language


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def frame_record(path: Path, packet: dict) -> dict:
    with wave.open(str(path), "rb") as wav:
        seconds = wav.getnframes() / wav.getframerate()
    return {"packet": packet, "wav_sha256": sha256(path.read_bytes()).hexdigest(),
            "canonical_packet_bytes": len(codec.encode(packet)), "original_speed_seconds": seconds,
            "semantic_acts": 1, "model_tokens": None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("runs/language-dev70/order"))
    parser.add_argument("--out", type=Path, default=Path("experiments/results/time-order-dev70.json"))
    args = parser.parse_args()
    earlier, later = "结账甲", "退款乙"
    instants = ["2026-12-03T08:00:00+08:00", "2026-12-03T00:00:00Z", "2026-12-03T00:05:00Z"]
    early, late = (time_language.instant(text) for text in instants[1:])
    end_early = ["ends_at", earlier, early]
    end_late = ["ends_at", earlier, late]
    start_late = ["starts_at", later, late]
    cases = {
        "ordered": ("true", [end_early, start_late]),
        "equal": ("false", [end_late, start_late]),
        "reversed": ("false", [end_late, ["starts_at", later, early]]),
        "schedule_only": ("unknown", [["scheduled_for", earlier, early], ["scheduled_for", later, late]]),
        "missing": ("unknown", [end_early]),
        "other_event": ("unknown", [end_early, ["starts_at", "退款丙", late]]),
        "conflicting": ("both", [end_early, start_late, end_late]),
    }
    time_file = args.work / "candidate-instants.json"
    body_file = args.work / "question.json"
    request = args.work / "question.wav"
    write_json(time_file, instants)
    time_command = [sys.executable, "-m", "awlp.time_order"]
    language_command = [sys.executable, "-m", "awlp.open_language"]
    subprocess.run([*time_command, "ask", earlier, later, "--out", str(body_file)], check=True, timeout=60)
    announced = subprocess.check_output([*language_command, "encode", str(body_file), str(request), "--id", "70"],
                                        encoding="utf-8", timeout=60)
    question = cat_voice.read(request)
    if json.loads(announced) != question:
        raise ValueError("event-order question changed over WAV")
    results = {}
    for case, (expected, observations) in cases.items():
        facts_file = args.work / f"{case}-observations.json"
        knowledge_file = args.work / f"{case}-knowledge.json"
        response = args.work / f"{case}-reply.wav"
        write_json(facts_file, {"facts": [{"id": f"obs:{i}", "literal": literal} for i, literal in enumerate(observations)]})
        subprocess.run([*time_command, "rules", earlier, later, "--times", str(time_file), "--knowledge", str(facts_file),
                        "--out", str(knowledge_file)], check=True, timeout=60)
        claimed = subprocess.check_output([*language_command, "receive", str(request), str(response),
                                          "--knowledge", str(knowledge_file)], encoding="utf-8", timeout=60)
        reply = cat_voice.read(response)
        if json.loads(claimed) != reply or reply["fields"]["value"]["state"] != expected:
            raise ValueError(f"{case}: wrong recorded response")
        results[case] = {"expected": expected, "receiver_knowledge": json.loads(knowledge_file.read_bytes()),
                         "response": frame_record(response, reply)}
    write_json(args.out, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                         "model": "local AWLP reference engine", "candidate_instants": instants,
                         "command": ["python", "examples/language/time_order_demo.py", *sys.argv[1:]],
                         "question": frame_record(request, question), "cases": results})
    print("Decoded states:", ", ".join(f"{label}={results[label]['expected']}" for label in results))


if __name__ == "__main__":
    main()
