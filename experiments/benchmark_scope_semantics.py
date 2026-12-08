"""Exhaust all four-valued evidence tables for two distinct quantifier orders."""

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import platform
from time import perf_counter

from awlp import __version__, codec
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_exchange import answer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/logic"
EVIDENCE = ((False, False), (True, False), (False, True), (True, True))
STATES = dict(zip(EVIDENCE, ("unknown", "true", "false", "both"), strict=True))
PAIR = (
    ("对每个人(@人)：存在物品(@物)：@人拥有@物吗？",
     "For every person (@owner): there exists item (@thing): does @owner own @thing?"),
    ("存在物品(@物)：对每个人(@人)：@人拥有@物吗？",
     "There exists item (@thing): for every person (@owner): does @owner own @thing?"),
)


def _oracle(table: list[list[tuple[bool, bool]]]) -> tuple[str, str]:
    """Use positive and negative evidence directly, independent of the logic evaluator."""
    per_person_yes = all(any(positive for positive, _ in row) for row in table)
    per_person_no = any(all(negative for _, negative in row) for row in table)
    by_item = list(zip(*table, strict=True))
    common_item_yes = any(all(positive for positive, _ in column) for column in by_item)
    common_item_no = all(any(negative for _, negative in column) for column in by_item)
    return STATES[per_person_yes, per_person_no], STATES[common_item_yes, common_item_no]


def run() -> dict:
    words = Lexicon.read(EXAMPLE / "everyday-lexicon.json")
    public = IntentLanguage.read(words, EXAMPLE / "public-language.json")
    packets = []
    for ident, (zh, en) in enumerate(PAIR, 3901):
        lhs, rhs = (public.packet(public.propose(text), ident) for text in (zh, en))
        if codec.encode(lhs) != codec.encode(rhs):
            raise ValueError("Chinese and English queries diverged")
        packets.append(lhs)
    domains = {name: public.domains[name] for name in ("actors", "items")}
    atoms = list(product(domains["actors"], domains["items"]))
    width = len(domains["items"])
    distributions: tuple[Counter, Counter] = Counter(), Counter()
    outcome_pairs: Counter = Counter()

    start = perf_counter()
    worlds = 0
    for evidence in product(EVIDENCE, repeat=len(atoms)):
        facts = []
        for index, ((actor, item), (positive, negative)) in enumerate(zip(atoms, evidence, strict=True)):
            literal = ["owns", actor, item]
            if positive:
                facts.append({"id": f"yes{index}", "literal": literal})
            if negative:
                facts.append({"id": f"no{index}", "literal": ["not", literal]})
        peer = Language({"domains": domains, "facts": facts}, lexicon=words)
        actual = tuple(answer(packet, peer)["fields"]["state"] for packet in packets)
        table = [list(evidence[index:index + width]) for index in range(0, len(atoms), width)]
        expected = _oracle(table)
        if actual != expected:
            raise ValueError(f"scope mismatch for evidence {table}: {actual} != {expected}")
        worlds += 1
        for distribution, state in zip(distributions, actual, strict=True):
            distribution[state] += 1
        outcome_pairs[actual] += 1
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "domains": domains, "evidence_assignments": worlds, "outcome_checks": worlds * len(packets),
            "wall_seconds": perf_counter() - start, "queries": [packet["fields"]["value"]["ask"] for packet in packets],
            "each_has_an_item": dict(sorted(distributions[0].items())),
            "one_item_for_everyone": dict(sorted(distributions[1].items())),
            "outcome_pairs": [{"each": first, "common": second, "assignments": count}
                              for (first, second), count in sorted(outcome_pairs.items())]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
