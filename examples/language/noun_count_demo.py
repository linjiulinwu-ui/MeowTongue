"""Audit an entity count through independent processes using recorded-cat WAV."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import wave

from awlp import __version__, cat_voice, codec, noun_lexicon


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def frame_record(wav: Path, packet: dict) -> dict:
    with wave.open(str(wav), "rb") as audio:
        seconds = audio.getnframes() / audio.getframerate()
    return {"packet": packet, "wav_sha256": sha256(wav.read_bytes()).hexdigest(),
            "original_speed_seconds": seconds, "canonical_packet_bytes": len(codec.encode(packet)),
            "semantic_acts": 1, "model_tokens": None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=Path("runs/language-dev69/cat-nouns.json"))
    parser.add_argument("--wordnet", type=Path, default=Path("runs/open-codebook-dev46/audit/lexicon.sqlite"))
    parser.add_argument("--mode", choices=("at-least", "at-most", "exactly"), default="at-least")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    work = args.work or Path("runs/language-dev69") / f"count-{args.mode}"
    out = args.out or Path("experiments/results") / f"noun-count-{args.mode}-dev69.json"
    catalog_bytes = args.catalog.read_bytes()
    catalog = noun_lexicon.Nouns.from_json(json.loads(catalog_bytes))
    whale, blue = (catalog.lookup(label).sense for label in ("鲸鱼", "蓝鲸"))
    container, first, second = "水族馆", "鲸甲", "鲸乙"
    observation = ["contains", container, second]
    facts = [["contains", container, first], ["instance_of", first, blue], ["instance_of", first, whale],
             ["instance_of", second, blue]]
    present, absent = [observation], [["not", observation]]
    if args.mode == "at-least":
        bound, positive, negative = "2", present, absent
    else:
        bound, positive, negative = "1", absent, present
    quantities = {"unknown": [], "true": positive, "false": negative, "both": present + absent}
    entities, categories = work / "entities.json", work / "categories.json"
    domains_path, question = work / "domains.json", work / "question.wav"
    write_json(entities, [first, first, second])
    write_json(categories, ["鲸鱼", "蓝鲸"])
    sender = [sys.executable, "-m", "awlp.noun_lexicon", "--catalog", str(args.catalog), "count", "鲸鱼", container,
              f"--{args.mode}", bound, "--relation", "contains", "--entities", str(entities), "--categories", str(categories),
              "--domains-out", str(domains_path), "--wav", str(question)]
    sent = json.loads(subprocess.check_output(sender, encoding="utf-8", timeout=60))
    if sent != cat_voice.read(question):
        raise ValueError("the question changed in the recorded carrier")
    domains = json.loads(domains_path.read_bytes())
    cases = {}
    for expected, extra in quantities.items():
        knowledge_path, reply = work / f"{expected}.json", work / f"{expected}.wav"
        knowledge = {"domains": domains, "facts": [{"id": f"f{i}", "literal": atom}
                                                  for i, atom in enumerate([*facts, *extra])]}
        write_json(knowledge_path, knowledge)
        receiver = [sys.executable, "-m", "awlp.open_language", "receive", str(question), str(reply),
                    "--knowledge", str(knowledge_path), "--wordnet", str(args.wordnet)]
        announced = json.loads(subprocess.check_output(receiver, encoding="utf-8", timeout=60))
        heard = cat_voice.read(reply)
        if announced != heard or heard["fields"]["state"] != expected:
            raise ValueError(f"the received audio did not recover the expected {expected} result")
        cases[expected] = {"receiver_knowledge": knowledge, "answer": frame_record(reply, heard)}
    write_json(out, {
        "version": __version__, "date": date.today().isoformat(), "seed": None,
        "model": "local AWLP reference engine", "command": ["python", "examples/language/noun_count_demo.py", *sys.argv[1:]],
        "catalog_sha256": sha256(catalog_bytes).hexdigest(), "mode": args.mode, "bound": int(bound),
        "question": frame_record(question, sent), "candidate_domains": domains, "cases": cases,
    })
    print("Decoded states:", ", ".join(cases))


if __name__ == "__main__":
    main()
