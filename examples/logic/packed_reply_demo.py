"""Measure two encodings of the exact reply produced by an independent reasoner."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import wave
import zlib

from awlp import codec, logic_packed_reply
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.meow_compact import BINDINGS_RAW, BINDINGS_ZLIB, RHYTHM, _payload, compact_pcm, read_compact
from awlp.meow_scan import export_recording

from intent_demo import LEXICON, VOCABULARY, duration
from scoped_intent_demo import COMMAND, CARRIER, KNOWLEDGE, Case, exchange, run


def measure(path: Path, message: codec.Message, *, packed: bool) -> dict:
    options = {"dense_logic": True, "packed_replies": packed, "compact_bindings": not packed}
    control, payload = _payload(message, True, RHYTHM, False, False, **options)
    body = zlib.decompress(payload) if control == BINDINGS_ZLIB else payload
    selected = bool(control in (BINDINGS_RAW, BINDINGS_ZLIB) and body[0] == logic_packed_reply.MARKER)
    with wave.open(str(path), "rb") as wav:
        if wav.readframes(wav.getnframes()) != b"".join(compact_pcm(message, profile=RHYTHM, **options)):
            raise ValueError("recorded reply differs from its encoding")
    return {"packed_selected": selected, "body_bytes": len(payload), "calls": 5 + 4 * ((len(payload) + 2) // 3),
            "seconds": duration(path)}


def compare(case: dict, root: Path) -> dict:
    packet = case["reply"]
    folder = root / case["case"]
    candidate, baseline = folder / "answer.wav", folder / "answer-legacy.wav"
    path = folder / "reply.json"
    path.write_text(json.dumps(packet, ensure_ascii=False) + "\n", encoding="utf-8")
    subprocess.run([*COMMAND, "encode", str(path), str(baseline), "--carrier", CARRIER,
                    "--dense-logic", "--compact-bindings"], check=True)
    if codec.encode(read_compact(baseline, profile=RHYTHM)) != codec.encode(packet):
        raise ValueError("legacy reply no longer matches the independent receiver packet")
    with baseline.with_suffix(".jsonl").open("w", encoding="utf-8") as output:
        export_recording(baseline, output, baseline.with_suffix(".srt"))
    a, b = measure(baseline, packet, packed=False), measure(candidate, packet, packed=True)
    if not b["packed_selected"] or b["calls"] >= a["calls"]:
        raise ValueError(f"the selected reply format did not shorten {case['case']}")
    return {**case, "legacy_reply": a, "packed_reply": b}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = run(args.out, packed=True, packed_replies=True)

    # This receiver has independent positive and negative facts about the same location.
    evidence = json.loads(KNOWLEDGE.read_text(encoding="utf-8"))
    evidence["facts"].append({"id": "独立记录/解除关闭", "literal": ["not", ["closed", "lab"]]})
    alternate = args.out / "conflicting-knowledge.json"
    alternate.write_text(json.dumps(evidence, ensure_ascii=False) + "\n", encoding="utf-8")
    words = IntentLanguage.read(Lexicon.read(LEXICON), VOCABULARY)
    conflict = Case("conflicting-closure", "西实验室关闭了吗？", "Is the west lab closed?",
                    "closed(lab)", "both")
    result["cases"].append(exchange(conflict, 3910, args.out, words, True, packed_replies=True, knowledge=alternate))

    with ThreadPoolExecutor(max_workers=3) as workers:
        jobs = [workers.submit(compare, case, args.out) for case in result["cases"]]
        result["cases"] = [job.result() for job in jobs]
    report = args.out / "decoded.json"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
