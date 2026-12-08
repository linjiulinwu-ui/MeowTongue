"""Send two senses of cat as meows and let a separate agent verify the taxonomy."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.lexicon import Lexicon
from awlp.logic_syntax import question
from awlp.meow_compact import SHORT, STANDARD, read_compact, write_compact
from awlp.wordnet import WordNet

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "everyday-lexicon.json"
SENSES = (
    ("domestic-cat", "oewn-02124272-n", "true"),
    ("tracked-vehicle", "oewn-02986962-n", "unknown"),
)
MAMMAL = "oewn-01864419-n"


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as source:
        return round(source.getnframes() / source.getframerate(), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--carrier", choices=("meow", "short-meow"), default="meow")
    args = parser.parse_args()
    lexicon = Lexicon.read(MANIFEST)
    with closing(WordNet(args.database)) as wordnet:
        senses = wordnet.lookup("cat")
    if not {sense for _, sense, _ in SENSES} <= {entry["id"] for entry in senses}:
        raise ValueError("the intended senses are missing")
    args.out.mkdir(parents=True, exist_ok=True)
    profile = SHORT if args.carrier == "short-meow" else STANDARD
    folder = Path(mkdtemp(prefix="wordnet-", dir=args.out)).resolve()
    results = []
    for ident, (label, sense, expected) in enumerate(SENSES, 23):
        transmit, receive = folder / f"{label}-question.wav", folder / f"{label}-answer.wav"
        sentence = f"属于类别(category={MAMMAL!r}, term={sense!r})"
        packet = question(sentence, ident, lexicon=lexicon)
        write_compact(packet, transmit, profile=profile)
        subprocess.run([sys.executable, "-m", "awlp.meow", "reason", str(transmit), str(receive),
                        "--knowledge", str(HERE / "empty-knowledge.json"), "--lexicon", str(MANIFEST),
                        "--wordnet", str(args.database), "--carrier", args.carrier], check=True)
        decoded = read_compact(receive, profile=profile)
        fields = decoded["fields"]
        if decoded["kind"] != "ack" or fields["context"] != ident or fields["state"] != expected:
            raise ValueError("independent responder returned an unexpected result")
        results.append({"example": label, "question": read_compact(transmit, profile=profile), "reply": decoded,
                        "question_seconds": duration(transmit), "reply_seconds": duration(receive)})
    report = {"cat_senses_found": len(senses), "lexicon": lexicon.fingerprint,
              "carrier": args.carrier, "exchanges": results}
    transcript = folder / "decoded.json"
    transcript.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(transcript)}))


if __name__ == "__main__":
    main()
