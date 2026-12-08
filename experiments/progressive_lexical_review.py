"""Stage editorial context locally and retrieve full evidence on demand."""

import argparse
from datetime import date
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.lexical_review_packets import compact


def similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, left.casefold(), right.casefold(), autojunk=False).ratio()


def priority(candidate: list, reference: list) -> float:
    label_match = similarity(candidate[1], reference[1])
    definition_match = similarity(candidate[3], reference[3])
    return max(definition_match, 0.8 * label_match + 0.2 * definition_match)


def select_references(packet: dict, minimum: int, threshold: float) -> dict:
    """Keep candidate evidence, the first references and any high-scoring extras."""
    slots: dict[int, int] = {}
    candidates = []
    references = packet["references"]
    for candidate in packet["candidates"]:
        selected = [index for rank, index in enumerate(candidate[-1])
                    if rank < minimum or priority(candidate, references[index]) >= threshold]
        candidates.append([*candidate[:-1], [slots.setdefault(index, len(slots)) for index in selected]])
    return {**packet, "references": [references[index] for index in slots], "candidates": candidates}


def expand(packets: list[dict], senses: list[str]) -> list[dict]:
    pending = set(senses)
    output = []
    for packet in packets:
        rows = [row for row in packet["candidates"] if row[0] in pending]
        if rows:
            output.append(select_references({**packet, "candidates": rows}, sys.maxsize, 1.0))
            pending.difference_update(row[0] for row in rows)
    if pending:
        raise ValueError("unrecognized candidate IDs: " + ", ".join(sorted(pending)))
    return output


def visible_references(packets: list[dict]) -> dict[str, list[str]]:
    return {candidate[0]: [packet["references"][index][0] for index in candidate[-1]]
            for packet in packets for candidate in packet["candidates"]}


def serialize(packets: list[dict]) -> str:
    return "".join(compact(packet) + "\n" for packet in packets)


def save_report(args: argparse.Namespace, raw: bytes, packets: list[dict], first: list[dict]) -> dict:
    full = visible_references(packets)
    shown = visible_references(first)
    expandable = [sense for sense, ids in full.items() if shown[sense] != ids]
    held = set()
    if args.admission:
        results = json.loads(args.admission.read_bytes())
        held = {item["row"]["sense"] for item in results["rejected"]}
        if not held <= full.keys():
            raise ValueError("admission report contains candidates missing from the packets")
    known = {}
    if args.known_pairs:
        known = json.loads(args.known_pairs.read_bytes())["expected_old_comparisons"]
        if not all(neighbor in full.get(sense, []) for sense, neighbor in known.items()):
            raise ValueError("known pair absent from the full packets")
    body = serialize(first)
    report = {
        "version": __version__,
        "date": date.today().isoformat(),
        "seed": None,
        "model": "deterministic local reference selection",
        "model_tokens": None,
        "admitted_fixed_entries": 0,
        "command": ["python", "experiments/progressive_lexical_review.py", *sys.argv[1:]],
        "source_packet_sha256": sha256(raw).hexdigest(),
        "first_pass_sha256": sha256(body.encode()).hexdigest(),
        "minimum_references": args.minimum,
        "priority_threshold": args.threshold,
        "candidates": len(full),
        "full_references": sum(map(len, full.values())),
        "first_pass_references": sum(map(len, shown.values())),
        "expandable_candidates": len(expandable),
        "full_context_utf8_bytes": len(raw),
        "first_pass_utf8_bytes": len(body.encode()),
        "known_pairs": {sense: {"reference": neighbor, "present_in_first_pass": neighbor in shown[sense]}
                        for sense, neighbor in known.items()},
        "historical_holds": len(held) if args.admission else None,
        "historical_holds_with_omitted_references": sorted(held.intersection(expandable)),
    }
    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        tokenizer.no_truncation()
        tokenizer.no_padding()

        def count(data: str) -> int:
            return sum(len(tokenizer.encode(line, add_special_tokens=False).ids) for line in data.splitlines(keepends=True))

        omitted_known = [sense for sense, neighbor in known.items() if neighbor not in shown[sense]]
        extra = serialize(expand(packets, omitted_known))
        report["proxy_tokenizer"] = {
            "name": args.tokenizer.name,
            "sha256": sha256(args.tokenizer.read_bytes()).hexdigest(),
            "full_context_tokens": count(raw.decode()),
            "first_pass_tokens": count(body),
            "replay_tokens_to_expand_missing_known_pairs": count(extra),
        }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets", type=Path, help="full JSONL from lexical_review_packets.py")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--minimum", type=int, default=1)
    parser.add_argument("--threshold", type=float, default=0.72)
    parser.add_argument("--expand", nargs="+", metavar="SENSE", help="request all original references for these candidates")
    parser.add_argument("--tokenizer", type=Path, help="optional local tokenizer.json for input measurement")
    parser.add_argument("--admission", type=Path, help="historical decisions used only to evaluate the result")
    parser.add_argument("--known-pairs", type=Path, help="known comparison pairs used only to evaluate the result")
    args = parser.parse_args()
    if args.minimum < 1 or not 0.0 <= args.threshold <= 1.0:
        parser.error("minimum must be positive and threshold must be in [0, 1]")
    if not args.report and not args.expand:
        parser.error("first-pass mode requires --report")
    if args.expand and any((args.report, args.tokenizer, args.admission, args.known_pairs)):
        parser.error("expansion takes candidate IDs and an output path without replay options")
    raw = args.packets.read_bytes()
    packets = [json.loads(line) for line in raw.splitlines() if line.strip()]
    try:
        if args.expand:
            output = expand(packets, args.expand)
        else:
            output = [select_references(packet, args.minimum, args.threshold) for packet in packets]
            report = save_report(args, raw, packets, output)
            print(f"{report['candidates']} candidates, {report['first_pass_references']} of "
                  f"{report['full_references']} references in first pass")
    except ValueError as error:
        parser.error(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(serialize(output).encode())


if __name__ == "__main__":
    main()
