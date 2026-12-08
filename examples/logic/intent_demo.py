"""Clarify a natural question and exchange the reviewed meaning over WAV."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

HERE = Path(__file__).resolve().parent
LEXICON = HERE / "everyday-lexicon.json"
VOCABULARY = HERE / "public-language.json"


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return round(wav.getnframes() / wav.getframerate(), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="intent-", dir=args.out)).resolve()
    command = [sys.executable, "-m", "awlp.meow"]
    public = ["--lexicon", str(LEXICON), "--language", str(VOCABULARY)]
    unresolved = "能从调度中心到实验室吗？"
    clarified = "能从调度中心到西实验室，并且西实验室没有关闭吗？"
    ambiguity = json.loads(subprocess.check_output([*command, "propose", unresolved, *public]))
    expected = ["and", ["reachable", "hub", "lab"], ["not", ["closed", "lab"]]]
    if ambiguity["status"] != "clarify" or {item["id"] for item in ambiguity["options"]} != {"lab", "east_lab"}:
        raise ValueError("the ambiguous place was not clarified")
    previous, blocked = folder / "clarification.json", folder / "ambiguous.wav"
    previous.write_text(json.dumps(ambiguity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rejection = subprocess.run([*command, "send-intent", str(previous), str(blocked), *public],
                               capture_output=True, check=False)
    if rejection.returncode == 0 or blocked.exists():
        raise ValueError("a clarification was allowed to produce an audio message")
    draft = folder / "reviewed.json"
    draft.write_bytes(subprocess.check_output([*command, "propose", clarified, *public]))
    request, reply = folder / "question.wav", folder / "answer.wav"
    subprocess.run([*command, "send-intent", str(draft), str(request), "--id", "41", *public], check=True)
    received = json.loads(subprocess.check_output([*command, "decode", str(request), "--carrier", "short-meow"]))
    if received["fields"]["value"]["ask"] != expected:
        raise ValueError("the reviewed intent and the acoustic message disagree")
    subprocess.run([*command, "reason", str(request), str(reply), "--carrier", "short-meow",
                    "--lexicon", str(LEXICON), "--knowledge", str(HERE / "knowledge.json")], check=True)
    result = json.loads(subprocess.check_output([*command, "decode", str(reply), "--carrier", "short-meow"]))
    if result["fields"]["state"] != "true" or result["fields"]["context"] != 41:
        raise ValueError("the receiving agent did not independently verify the question")
    report = {
        "backend": "offline", "clarification": ambiguity, "clarification_emitted_audio": blocked.exists(),
        "reviewed": json.loads(draft.read_bytes()),
        "received": received, "answer": result, "seconds": {"question": duration(request), "answer": duration(reply)},
    }
    path = folder / "decoded.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(path)}))


if __name__ == "__main__":
    main()
