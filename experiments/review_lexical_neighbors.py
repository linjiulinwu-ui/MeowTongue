"""Rank same-part lexical neighbors for editorial review without a model call."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.lexical_review_packets import neighbors, pack
from experiments.progressive_lexical_review import priority


def comparison_pairs(packet: dict, seen: set[tuple[str, str]] | None = None) -> list[dict]:
    records = []
    for item in packet["candidates"]:
        for index in item[-1]:
            ref = packet["references"][index]
            if item[0] == ref[0]:
                continue
            if seen is not None:
                pair = tuple(sorted((item[0], ref[0])))
                if pair in seen:
                    continue
                seen.add(pair)
            records.append({"candidate": item[:2], "reference": ref[:2],
                            "priority": round(priority(item, ref), 6)})
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets", type=Path)
    parser.add_argument("--packet-report", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    raw = args.packets.read_bytes()
    fingerprint = sha256(raw).hexdigest()
    if fingerprint != json.loads(args.packet_report.read_bytes())["packet_sha256"]:
        raise ValueError("review packet hash does not match the pinned source report")
    old, candidates = [], []
    for line in raw.splitlines():
        packet = json.loads(line)
        old.extend(comparison_pairs(packet))
        for row in packet["candidates"]:
            candidate = dict(zip(packet["candidate_columns"], row, strict=True))
            candidate["part"] = candidate["sense"][-1]
            candidates.append(candidate)
    within = comparison_pairs(pack(neighbors(candidates, candidates, 7)), set())

    def rank(item: dict) -> tuple[float, str, str]:
        return -item["priority"], item["candidate"][0], item["reference"][0]

    result = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local same-part lexical similarity retrieval", "model_tokens": None,
              "command": ["python", "experiments/review_lexical_neighbors.py", *sys.argv[1:]],
              "packet_sha256": fingerprint, "candidates": len(candidates), "comparisons_to_fixed": len(old),
              "comparisons_within_batch": len(within), "nearest_fixed": sorted(old, key=rank),
              "nearest_batch": sorted(within, key=rank)}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Ranked {len(old)} fixed and {len(within)} within-batch comparison pairs.")


if __name__ == "__main__":
    main()
