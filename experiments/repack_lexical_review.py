"""Pack lexical review evidence once per request and keep long IDs on disk."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.lexical_review_packets import compact, pack
from experiments.progressive_lexical_review import serialize


Packet = dict[str, Any]
SCHEMA = ("Rows are numbered from 0 within this request. Report candidate row numbers. "
          "Reference rows: label, gloss, source definition. Candidate rows: label, gloss, "
          "source definition, parent definition, contrast, roles, reference row numbers.\n")


def evidence(packets: list[Packet]) -> dict[str, Packet]:
    """Resolve packet-local pointers and retain the reference order for each candidate."""
    fresh = {}
    for packet in packets:
        references = [dict(zip(packet["reference_columns"], row, strict=True))
                      for row in packet["references"]]
        for row in packet["candidates"]:
            candidate = dict(zip(packet["candidate_columns"], row, strict=True))
            sense = candidate["sense"]
            if sense in fresh:
                raise ValueError(f"duplicate candidate ID: {sense}")
            indices = candidate.pop("references")
            if any(type(index) is not int or not 0 <= index < len(references) for index in indices):
                raise ValueError(f"invalid reference for {sense}")
            fresh[sense] = {**candidate, "comparisons": [references[index] for index in indices]}
    return fresh


def regroup(candidates: dict[str, Packet], size: int) -> list[Packet]:
    """Group candidates that cite the same references, using source order for ties."""
    rows = list(candidates.values())
    citations = [{row["sense"] for row in candidate["comparisons"]} for candidate in rows]
    postings = defaultdict(list)
    for index, ids in enumerate(citations):
        for sense in ids:
            postings[sense].append(index)

    remaining = dict.fromkeys(range(len(rows)))
    packets = []
    while remaining:
        group = []
        shared: Counter[int] = Counter()
        seen: set[str] = set()
        for _ in range(min(size, len(remaining))):
            index = min(shared, key=lambda id_: (-shared[id_], id_)) if shared else next(iter(remaining))
            del remaining[index]
            shared.pop(index, None)
            group.append(rows[index])
            for sense in citations[index] - seen:
                shared.update(other for other in postings[sense] if other in remaining)
            seen.update(citations[index])
        packets.append(pack(group))
    return packets


def render(packet: Packet) -> tuple[str, Packet]:
    """Create the model input and a local sidecar for resolving its row numbers."""
    body = {key: [row[1:] for row in packet[key]] for key in ("references", "candidates")}
    prompt = SCHEMA + compact(body) + "\n"
    index = {key: [row[0] for row in packet[key]] for key in body}
    return prompt, {**index, "sha256": sha256(prompt.encode()).hexdigest()}


def restore(prompt: str, index: Packet, columns: Packet) -> Packet:
    if sha256(prompt.encode()).hexdigest() != index["sha256"]:
        raise ValueError("prompt and row index do not match")
    body = json.loads(prompt.removeprefix(SCHEMA))
    return {**columns, **{key: [[sense, *row] for sense, row in zip(index[key], body[key], strict=True)]
                         for key in ("references", "candidates")}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets", type=Path, help="review packet JSONL, with any number of references")
    parser.add_argument("--out", type=Path, required=True, help="JSONL with one prompt string per request")
    parser.add_argument("--index", type=Path, required=True, help="local row-to-ID map in prompt order")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--packet-size", type=int, default=24)
    parser.add_argument("--tokenizer", type=Path, help="optional local tokenizer JSON")
    args = parser.parse_args()
    if args.packet_size < 1 or len({p.resolve() for p in (args.packets, args.out, args.index, args.report)}) != 4:
        parser.error("use a positive packet size and distinct input and output paths")

    raw = args.packets.read_bytes()
    original = [json.loads(line) for line in raw.splitlines() if line.strip()]
    baseline = evidence(original)
    grouped = regroup(baseline, args.packet_size)
    pairs = [render(packet) for packet in grouped]
    columns = {key: grouped[0][key] for key in ("candidate_columns", "reference_columns")} if grouped else {}
    result = evidence([restore(prompt, index, columns) for prompt, index in pairs])
    if result != baseline:
        raise ValueError("candidate or reference evidence changed")

    variants = {
        "existing": serialize(original).splitlines(keepends=True),
        "shared_references": serialize(grouped).splitlines(keepends=True),
        "shared_references_and_local_ids": [prompt for prompt, _ in pairs],
    }
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "deterministic local packing", "model_tokens": None, "admitted_fixed_entries": 0,
              "command": ["python", "experiments/repack_lexical_review.py", *sys.argv[1:]],
              "source_sha256": sha256(raw).hexdigest(), "candidates": len(result),
              "candidate_reference_links": sum(len(row["comparisons"]) for row in result.values()),
              "reference_rows_before": sum(len(packet["references"]) for packet in original),
              "reference_rows_after": sum(len(packet["references"]) for packet in grouped),
              "evidence_round_trip_equal": True,
              "variants": {name: {"requests": len(prompts), "utf8_bytes": sum(len(p.encode()) for p in prompts)}
                           for name, prompts in variants.items()}}
    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        report["proxy_tokenizer"] = {"name": args.tokenizer.name, "sha256": sha256(args.tokenizer.read_bytes()).hexdigest()}
        for name, prompts in variants.items():
            lengths = [len(tokenizer.encode(prompt, add_special_tokens=False).ids) for prompt in prompts]
            report["variants"][name].update(input_tokens=sum(lengths), largest_request_tokens=max(lengths, default=0))

    for path, body in ((args.out, "".join(compact(prompt) + "\n" for prompt, _ in pairs)),
                       (args.index, compact({"columns": columns, "requests": [index for _, index in pairs]}) + "\n"),
                       (args.report, json.dumps(report, ensure_ascii=False, indent=2) + "\n")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode())
    print(json.dumps(report["variants"], ensure_ascii=False))


if __name__ == "__main__":
    main()
