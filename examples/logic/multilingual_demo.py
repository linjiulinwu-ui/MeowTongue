"""Choose multilingual word senses and let an English-only endpoint answer their cat calls."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.meow_compact import COMPACT_PROFILES, read_compact
from awlp.wordnet import WordNet

ROOT = Path(__file__).resolve().parent
CAT = "oewn-02124272-n"
MAMMAL = "oewn-01864419-n"
BANK = "oewn-08437235-n"
BENCH = "oewn-02832068-n"
FINANCIAL_INSTITUTION = "oewn-08071473-n"
LEXICON = ROOT / "everyday-lexicon.json"


def emit(database: Path, output: Path, term: tuple[str, str, str | None],
         category: tuple[str, str, str | None], ident: int, carrier: str) -> dict:
    args = [sys.executable, "-m", "awlp.wordnet", "ask", str(database), str(output), term[0], category[0],
            "--term-language", term[1], "--category-language", category[1], "--id", str(ident),
            "--lexicon", str(LEXICON), "--carrier", carrier]
    if term[2] is not None:
        args.extend(("--term-sense", term[2]))
    if category[2] is not None:
        args.extend(("--category-sense", category[2]))
    return json.loads(subprocess.check_output(args, encoding="utf-8"))


def exchange(sent: Path, reply: Path, database: Path, carrier: str, expected: str) -> dict:
    command = [sys.executable, "-m", "awlp.meow", "reason", str(sent), str(reply),
               "--wordnet", str(database), "--knowledge", str(ROOT / "empty-knowledge.json"),
               "--lexicon", str(LEXICON), "--carrier", carrier]
    subprocess.run(command, check=True)
    profile = COMPACT_PROFILES[carrier]
    outgoing, incoming = (read_compact(path, profile=profile) for path in (sent, reply))
    if incoming["fields"].get("state") != expected or incoming["fields"].get("context") != outgoing["id"]:
        raise ValueError("receiver did not answer the transmitted concept IDs as expected")
    with wave.open(str(sent), "rb") as wav:
        seconds = round(wav.getnframes() / wav.getframerate(), 2)
    return {"request": outgoing, "reply": incoming, "request_audio_seconds": seconds}


def run(folder: Path, author: Path, receiver: Path, carrier: str) -> dict:
    with closing(WordNet(author)) as source, closing(WordNet(receiver)) as target:
        if target.languages != ("en",):
            raise ValueError("the demonstration requires an English-only receiver index")
        labels = {language: source.labels(CAT, language=language) for language in source.languages}
    ambiguous = folder / "unresolved.wav"
    category = ("financial institution", "en", None)
    unresolved = emit(author, ambiguous, ("banco", "es", None), category, 715, carrier)
    if unresolved["status"] != "clarify" or ambiguous.exists():
        raise ValueError("an ambiguous source word unexpectedly produced a WAV")
    choices = unresolved["unresolved"][0]["options"]
    equivalent = (
        (("猫", "cmn-Hans", CAT), ("mammal", "en", MAMMAL)),
        (("cat", "en", CAT), ("哺乳動物", "ja", MAMMAL)),
        (("ネコ", "ja", CAT), ("mamífero", "es", MAMMAL)),
        (("gato", "es", CAT), ("mammal", "en", MAMMAL)),
    )
    phrasings = []
    for term, kind in equivalent:
        path = folder / f"cat-{term[1]}.wav"
        draft = emit(author, path, term, kind, 712, carrier)
        if draft.get("formula") != ["oewn_kind_of", CAT, MAMMAL]:
            raise ValueError("word sense did not resolve to the shared IDs")
        phrasings.append({"term": term[:2], "category": kind[:2], "wav_sha256": sha256(path.read_bytes()).hexdigest()})
    if len({item["wav_sha256"] for item in phrasings}) != 1:
        raise ValueError("equivalent multilingual requests did not emit the same waveform")
    same = exchange(folder / "cat-cmn-Hans.wav", folder / "cat-reply.wav", receiver, carrier, "true")
    contrast = []
    for ident, label, sense, verdict in ((716, "bank", BANK, "true"), (717, "bench", BENCH, "unknown")):
        sent = folder / f"{label}.wav"
        draft = emit(author, sent, ("banco", "es", sense), category, ident, carrier)
        if draft.get("formula") != ["oewn_kind_of", sense, FINANCIAL_INSTITUTION]:
            raise ValueError("confirmation did not preserve the chosen sense")
        result = exchange(sent, folder / f"{label}-reply.wav", receiver, carrier, verdict)
        contrast.append({"selection": label, "sense": sense, **result})
    return {"environment": {"python": platform.python_version(), "os": platform.system()}, "carrier": carrier,
            "labels_by_language": labels, "receiver_languages": ["en"],
            "equivalent": {"phrasings": phrasings, **same},
            "ambiguous": {"word": "banco", "candidate_ids": [item["id"] for item in choices],
                          "wav_created": ambiguous.exists(), "confirmed": contrast}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("author", type=Path)
    parser.add_argument("receiver", type=Path)
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    parser.add_argument("--out", type=Path, default=Path("runs"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="multilingual-", dir=args.out)).resolve()
    report = run(folder, args.author, args.receiver, args.carrier)
    destination = folder / "decoded.json"
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"file": str(destination), "identical_waveforms": 4,
                      "banco_candidates": len(report["ambiguous"]["candidate_ids"])}))


if __name__ == "__main__":
    main()
