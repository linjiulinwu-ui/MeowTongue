"""Measure direct counting and the equivalent Boolean formula for declared finite sets."""
import argparse
from itertools import combinations
import json
from math import comb
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns

from awlp import codec
from awlp.logic import Language
from awlp.logic_exchange import ACTION
from awlp.meow_compact import RATE, SHORT, compact_pcm

REPEATS = 9


def measure(formula: list, knowledge: Language) -> dict:
    elapsed = []
    for _ in range(REPEATS):
        started = perf_counter_ns()
        evidence = knowledge.query(formula)
        elapsed.append(perf_counter_ns() - started)
    result = {"state": evidence["state"], "median_evaluation_ms": round(median(elapsed) / 1_000_000, 4)}
    request = dict(version=1, id=35, kind="request", fields={"action": ACTION, "value": {"ask": formula}})
    try:
        result["canonical_frame_bytes"] = len(codec.encode(request))
    except ValueError:
        result["canonical_frame_bytes"] = None
    else:
        size = sum(len(chunk) for chunk in compact_pcm(request, profile=SHORT))
        result["short_meow_seconds"] = round(size / (2 * RATE), 2)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for size in (4, 8, 12, 64):
        cutoff = size // 2
        members = list(range(size))
        atoms = [["ready", member] for member in members]
        facts = [{"id": str(idx), "literal": atom if idx < cutoff else ["not", atom]}
                 for idx, atom in enumerate(atoms)]
        knowledge = Language({"domains": {"items": members}, "predicates": {"ready": 1}, "facts": facts})
        direct = ["count.atleast", cutoff, {"?item": "items"}, ["ready", "?item"]]
        measured = {"members": size, "threshold": cutoff, "boolean_terms": comb(size, cutoff),
                    "count": measure(direct, knowledge)}
        if size <= 12:
            formula = ["or", *(["and", *group] for group in combinations(atoms, cutoff))]
            converted = measure(formula, knowledge)
            if converted["state"] != measured["count"]["state"]:
                raise ValueError("the count and the Boolean formula disagree")
            measured["boolean"] = converted
        rows.append(measured)
    report = {"environment": {"python": platform.python_version(), "os": platform.system()},
              "repeats": REPEATS, "rows": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
