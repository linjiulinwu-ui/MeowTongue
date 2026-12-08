"""Use the new catalog names in real cat-call queries with independent evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script
from examples.language.open_witness_demo import invoke, recorded, save
from examples.language.qualified_exchange_demo import receive

CATALOGS = ROOT / "runs/language-dev79"
WORK = CATALOGS / "translated-exchange"
REPORT = ROOT / "experiments/results/translated-exchange-dev79.json"
NOUNS = ("公鸡", "海峡", "活字版框", "筏板基础")
ACTIONS = ("铆接", "加载入内存")


def query(item: tuple[int, str], catalogs: Path) -> dict:
    number, label = item
    work = WORK / label
    wav, glyphs = work / "question.wav", work / "question.meow"
    is_action = label in ACTIONS
    catalog = catalogs / ("cat-actions.json" if is_action else "cat-nouns.json")
    flags = ("--id", str(number), "--wav", str(wav), "--meow", str(glyphs))
    if is_action:
        packet = invoke("awlp.action_lexicon", "--catalog", str(catalog), "clause",
                        label, "收到记录的事件", "实施方", "--patient", "所指对象", *flags)
        _, happened, typed, actor, patient = packet["fields"]["value"]["ask"]
        worlds = {
            "matching": ([happened, typed, actor, patient], "true"),
            "another-patient": ([happened, typed, actor, ["patient_of", "另外的对象", patient[-1]]], "unknown"),
            "denied-actual-event": ([["not", happened], typed, actor, patient], "false"),
        }
    else:
        packet = invoke("awlp.noun_lexicon", "--catalog", str(catalog), "open-witness",
                        label, "检查区", "--relation", "contains", "--ask", *flags)
        _, var, guard, kind = packet["fields"]["value"]["ask"]
        held, typed = ([("现场对象" if arg == var else arg) for arg in atom] for atom in (guard, kind))
        worlds = {
            "matching": ([held, typed], "true"),
            "split-type-and-place": ([held, ["instance_of", "另一件物品", typed[-1]]], "unknown"),
            "explicit-other-type": ([held, ["not", typed]], "unknown"),
        }
    heard = recorded(wav)
    if heard["decoded"] != packet or cat_script.decode(glyphs.read_text(encoding="utf-8")) != packet:
        raise ValueError(f"{label}: writing or original-speed cat calls changed the question")
    results = {}
    for name, (literals, expected) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": literal} for i, literal in enumerate(literals)]
        reply = receive(wav, name, facts, expected, work=work)
        fields = reply["decoded"]["fields"]
        if fields["context"] != number or (expected == "true" and set(fields["value"]["support"]) != {x["id"] for x in facts}):
            raise ValueError(f"{label}: the receiver changed the message reference or support")
        results[name] = {"facts": facts, "expected": expected, "reply": reply}
    return {"label": label, "type": "action" if is_action else "noun", "question": heard, "trials": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-dir", type=Path, default=CATALOGS)
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    for label in NOUNS + ACTIONS:
        (WORK / label).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        exchanges = list(pool.map(lambda item: query(item, args.catalog_dir), enumerate(NOUNS + ACTIONS, 7951)))
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "model_tokens": None,
              "command": ["python", "examples/language/translated_exchange_demo.py", *sys.argv[1:]],
              "semantic_acts": {"questions": len(exchanges), "evidence_replies": sum(len(row["trials"]) for row in exchanges)},
              "exchanges": exchanges}
    save(REPORT, report)
    print(f"Recovered {len(exchanges)} translated names and {report['semantic_acts']['evidence_replies']} replies.")


if __name__ == "__main__":
    main()
