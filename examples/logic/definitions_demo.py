"""Send one definition-bearing recording to independent local knowledge bases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.codec import encode
from awlp.meow_compact import RHYTHM, read_compact
from awlp.meow_scan import export_recording

from pcm_dialogue_demo import HERE, WORDS


CARRIER = "rhythmic-meow"
FORMULA = "可交接(lab)"


def seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as source:
        return source.getnframes() / source.getframerate()


def subtitles(path: Path) -> None:
    with path.with_suffix(".jsonl").open("w", encoding="utf-8") as output:
        export_recording(path, output, path.with_suffix(".srt"))


def run(folder: Path) -> dict:
    definitions = HERE / "definitions.json"
    question_wav = folder / "question.wav"
    command = [sys.executable, "-m", "awlp.meow"]
    subprocess.run([*command, "ask-logic", str(question_wav), FORMULA, "--definitions", str(definitions),
                    "--lexicon", str(WORDS), "--id", "6001", "--carrier", CARRIER, "--dense-logic"],
                   check=True, timeout=60)
    decoded = read_compact(question_wav, profile=RHYTHM)
    if decoded["fields"]["value"] != {"ask": ["可交接", "lab"],
                                        "define": json.loads(definitions.read_text(encoding="utf-8"))}:
        raise ValueError("the recorded question differs from its definitions")
    subtitles(question_wav)
    closed = ["closed", "lab"]
    opened = ["not", closed]

    def receiver(case: tuple[str, list]) -> dict:
        label, local = case
        knowledge = folder / f"{label}-knowledge.json"
        facts = [["authorized", "lab"], ["located", "sample", "lab"], *local]
        program = {"domains": {"items": ["sample"]},
                   "facts": [{"id": f"f{index}", "literal": item} for index, item in enumerate(facts, 1)]}
        knowledge.write_text(json.dumps(program, indent=2) + "\n", encoding="utf-8")
        reply_wav = folder / f"{label}-reply.wav"
        subprocess.run([*command, "reason", str(question_wav), str(reply_wav), "--knowledge", str(knowledge),
                        "--lexicon", str(WORDS), "--carrier", CARRIER, "--dense-logic"], check=True, timeout=60)
        reply = read_compact(reply_wav, profile=RHYTHM)
        fields = reply["fields"]
        if reply["kind"] != "ack" or fields.get("context") != decoded["id"] or fields.get("state") != label:
            raise ValueError(f"unexpected independently decoded reply for {label}")
        subtitles(reply_wav)
        return {"case": label, "knowledge": program, "reply": reply, "reply_seconds": seconds(reply_wav)}

    cases = [("true", [opened]), ("false", [closed]), ("both", [closed, opened]), ("unknown", [])]
    with ThreadPoolExecutor(max_workers=4) as workers:
        replies = list(workers.map(receiver, cases))
    return {"carrier": CARRIER, "question": decoded, "question_bytes": len(encode(decoded)),
            "question_seconds": seconds(question_wav), "independent_replies": replies}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="definitions-", dir=args.out)).resolve()
    path = folder / "decoded.json"
    path.write_text(json.dumps(run(folder), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(path)}))


if __name__ == "__main__":
    main()
