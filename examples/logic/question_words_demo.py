"""Ask a bilingual where-question and compare independent acoustic replies."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp

from awlp import codec
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.meow_compact import COMPACT_PROFILES, _payload, read_compact, write_compact

from intent_demo import duration

HERE = Path(__file__).resolve().parent
WORDS = HERE / "everyday-lexicon.json"
ZH = "样品在哪里，并且那里没有关闭吗？"
EN = "Which place is the sample in, and that place is not closed?"


def run(folder: Path, carrier: str, compact_bindings: bool = False, compact_questions: bool = False) -> dict:
    profile = COMPACT_PROFILES[carrier]
    author = IntentLanguage.read(Lexicon.read(WORDS), HERE / "public-language.json")
    draft = author.propose(ZH)
    packet = author.packet(draft, 653)
    if codec.encode(author.packet(author.propose(EN), 653)) != codec.encode(packet):
        raise ValueError("the bilingual questions did not produce the same canonical message")

    sent = folder / "question.wav"
    write_compact(packet, sent, profile=profile, dense_logic=True, compact_questions=compact_questions)
    decoded = read_compact(sent, profile=profile)
    if codec.encode(decoded) != codec.encode(packet):
        raise ValueError("the sound changed the original question")
    question_comparison = {}
    if compact_questions:
        previous = folder / "question-baseline.wav"
        write_compact(packet, previous, profile=profile, dense_logic=True)
        if codec.encode(read_compact(previous, profile=profile)) != codec.encode(decoded):
            raise ValueError("the two question encodings did not recover the same frame")
        question_comparison["baseline_seconds"] = duration(previous)
        for prefix, packed in (("baseline", False), ("selected", True)):
            mode, body = _payload(packet, True, profile, False, False, dense_logic=True, compact_questions=packed)
            question_comparison[f"{prefix}_body"] = {"format": mode, "bytes": len(body)}

    replies = []
    for name, opened, closed in (("west", "lab", "east_lab"), ("east", "east_lab", "lab"),
                                 ("different-domain", "lab", "east_lab")):
        domains = author.domains
        if name == "different-domain":
            domains = {**domains, "places": [place for place in domains["places"] if place != closed]}
        facts = [
            ["located", "sample", opened], ["not", ["closed", opened]], ["closed", closed],
            ["located", "sample", "junction"], ["closed", "junction"], ["not", ["closed", "junction"]],
        ]
        knowledge = folder / f"{name}-knowledge.json"
        knowledge.write_text(json.dumps({"domains": domains, "facts": [
            {"id": f"f{index}", "literal": fact} for index, fact in enumerate(facts, 1)
        ]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        received = folder / f"{name}-answer.wav"
        command = [
            sys.executable, "-m", "awlp.meow", "reason", str(sent), str(received),
            "--carrier", carrier, "--lexicon", str(WORDS), "--knowledge", str(knowledge), "--dense-logic",
        ]
        if compact_bindings:
            command.append("--compact-bindings")
        subprocess.run(command, check=True)
        reply = read_compact(received, profile=profile)
        fields = reply["fields"]
        if fields["context"] != packet["id"]:
            raise ValueError("unmatched acoustic reply")
        if name == "different-domain":
            if reply["kind"] != "error" or fields.get("detail") != "domain-mismatch":
                raise ValueError("a receiver answered under the wrong domain")
            states = None
        else:
            if reply["kind"] != "ack" or fields.get("state") != "bindings":
                raise ValueError("the receiver did not return bindings")
            states = {row["bind"]["?q_place"]: row["state"] for row in fields["value"]["rows"]}
            if states != {opened: "true", closed: "false", "hub": "unknown", "junction": "both"}:
                raise ValueError("the acoustic answer disagrees with the receiver's evidence")
        observation = {"receiver": name, "states": states, "decoded_reply": reply,
                       "audio_seconds": duration(received)}
        if compact_bindings:
            baseline = folder / f"{name}-baseline.wav"
            write_compact(reply, baseline, profile=profile, dense_logic=True)
            if codec.encode(read_compact(baseline, profile=profile)) != codec.encode(reply):
                raise ValueError("baseline playback changed the receiver's answer")
            observation["baseline_audio_seconds"] = duration(baseline)
            for prefix, packed in (("baseline", False), ("selected", True)):
                mode, body = _payload(reply, True, profile, False, False, True, packed)
                observation[f"{prefix}_body"] = {"format": mode, "bytes": len(body)}
        replies.append(observation)
    return {"environment": {"python": platform.python_version(), "os": platform.system()},
            "carrier": carrier, "compact_bindings": compact_bindings, "compact_questions": compact_questions,
            "question_comparison": question_comparison, "phrasing": {"zh": ZH, "en": EN}, "reviewed": draft,
            "decoded_question": decoded, "request_seconds": duration(sent), "replies": replies}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="rhythmic-meow")
    parser.add_argument("--compact-bindings", action="store_true")
    parser.add_argument("--compact-questions", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="question-words-", dir=args.out)).resolve()
    report = folder / "decoded.json"
    result = run(folder, args.carrier, args.compact_bindings, args.compact_questions)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print(json.dumps({"report": str(report)}))


if __name__ == "__main__":
    main()
