"""Ask independent listeners a bilingual count question over AWLP audio."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.meow_compact import COMPACT_PROFILES, read_compact, write_compact

ROOT = Path(__file__).resolve().parent
LEXICON = ROOT / "counting-lexicon.json"
ZH = "至少两间房安静且空闲吗？"
EN = "At least two rooms are quiet and free?"


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return round(wav.getnframes() / wav.getframerate(), 2)


def run(folder: Path, carrier: str) -> dict:
    profile = COMPACT_PROFILES[carrier]
    public = IntentLanguage.read(Lexicon.read(LEXICON), ROOT / "counting-vocabulary.json")
    draft = public.propose(ZH)
    packet = public.packet(draft, 701)
    if packet != public.packet(public.propose(EN), 701):
        raise ValueError("Chinese and English drafts did not produce the same request")
    sent = folder / "question.wav"
    write_compact(packet, sent, profile=profile)
    if read_compact(sent, profile=profile) != packet:
        raise ValueError("WAV did not preserve the count query")
    source = json.loads((ROOT / "counting-cases.json").read_text(encoding="utf-8"))
    command = [sys.executable, "-m", "awlp.meow", "reason", str(sent)]
    cases = []
    for case in source["cases"]:
        name = case["name"]
        knowledge = folder / f"{name}-facts.json"
        facts = {"domains": public.domains, "facts": [*source["common_facts"], *case["facts"]]}
        knowledge.write_text(json.dumps(facts, indent=2), encoding="utf-8")
        reply_path = folder / f"{name}.wav"
        subprocess.run([*command, str(reply_path), "--knowledge", str(knowledge), "--lexicon", str(LEXICON),
                        "--carrier", carrier], check=True)
        reply = read_compact(reply_path, profile=profile)
        if (reply["kind"] != "ack" or reply["fields"]["context"] != packet["id"]
                or reply["fields"]["state"] != case["expected"]):
            raise ValueError(f"wrong decoded evidence for {name}")
        cases.append({"name": name, "reply": reply, "audio_seconds": duration(reply_path)})
    return {"environment": {"python": platform.python_version(), "os": platform.system()}, "carrier": carrier,
            "phrasing": {"zh": ZH, "en": EN}, "draft": draft["draft"], "request": packet,
            "request_seconds": duration(sent), "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="counting-", dir=args.out)).resolve()
    result = run(folder, args.carrier)
    report = folder / "decoded.json"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(report), "states": [case["reply"]["fields"]["state"] for case in result["cases"]]}))


if __name__ == "__main__":
    main()
