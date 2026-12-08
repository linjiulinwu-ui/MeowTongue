"""Prepare small editorial packets from a local catalog and check known overlap examples."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from math import log, sqrt
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.admit_lexical_batch import columns, read_review
from experiments.inventory_checkpoint import _norm
from experiments.produce_cat_words import DEFAULT_DB

RESULTS = ROOT / "experiments/results"
STOP = {"a", "an", "and", "as", "by", "for", "from", "in", "is", "of", "on",
        "or", "that", "the", "to", "with", "used", "which"}
KNOWN_OVERLAPS = {
    "oewn-04154356-n": "oewn-02826892-n",
    "oewn-04167647-n": "oewn-02707504-n",
    "oewn-04312348-n": "oewn-02960135-n",
    "oewn-04551912-n": "oewn-02734905-n",
    "oewn-04602069-n": "oewn-03640621-n",
    "oewn-03890990-n": "oewn-04495786-n",
    "oewn-14903398-n": "oewn-03441459-n",
}


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def compact(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def terms(row: dict) -> set[str]:
    label = re.sub(r"\s+", "", _norm(row["label"]))
    surface = {"zh2:" + label[i:i+2] for i in range(len(label) - 1)}
    surface.update("zh1:" + char for char in label)
    words = set(re.findall(r"[a-z]{2,}", row["source_definition"].casefold())) - STOP
    return surface | {"en:" + word for word in words}


def neighbors(old: list[dict], candidates: list[dict], limit: int) -> list[dict]:
    postings = defaultdict(list)
    features = [terms(row) for row in old]
    for index, row_terms in enumerate(features):
        for key in row_terms:
            postings[key].append(index)
    weights = {term: (1.6 if term.startswith("zh2:") else 0.35 if term.startswith("zh1:") else 1.0)
               * (1 + log((len(old) + 1) / (len(hits) + 1))) for term, hits in postings.items()}
    lengths = [sqrt(sum(weights[term] ** 2 for term in sorted(row_terms))) for row_terms in features]
    packets = []
    for row in candidates:
        scores = Counter()
        for term in sorted(terms(row) & postings.keys()):
            for index in postings[term]:
                if row["part"] == old[index]["part"]:
                    scores[index] += weights[term] ** 2
        best = sorted(scores, key=lambda i: (-scores[i] / lengths[i], old[i]["sense"]))[:limit]
        packet = {label: row[label] for label in
                  ("sense", "label", "gloss", "source_definition", "parent_definition", "contrast", "roles")
                  if row.get(label)}
        packet["comparisons"] = [{key: old[i][key] for key in ("sense", "label", "gloss", "source_definition")}
                                 for i in best]
        packets.append(packet)
    return packets


def catalog(version: str) -> list[dict]:
    return [{**row, "part": kind} for kind, base in (("n", "language-nouns"), ("v", "language-progress"))
            for row in read(RESULTS / f"{base}-{version}.json")["reviewed_senses"]]


def source_rows(config: Path) -> tuple[str, list[dict]]:
    batch = read(config)
    raw = []
    for shard in batch["shards"].values():
        part = shard["kind"]
        rows, _ = read_review(config.parent / shard["file"], columns(part, shard["translated"]))
        raw.extend({**row, "part": part} for row in rows)
    return batch["baseline"], raw


def annotate(older: list[dict], proposed: list[dict]) -> None:
    with sqlite3.connect(DEFAULT_DB.resolve().as_uri() + "?mode=ro", uri=True) as index:
        definitions = dict(index.execute("select id, definition from concept"))
        parent = dict(index.execute("select child, min(parent) from parent where child != parent group by child"))
    for row in older + proposed:
        row["source_definition"] = definitions[row["sense"]]
    for row in proposed:
        row["parent_definition"] = row.get("source_parent_definition", definitions.get(parent.get(row["sense"]), ""))


def pack(rows: list[dict]) -> dict:
    fields = ["sense", "label", "gloss", "source_definition", "parent_definition", "contrast", "roles"]
    reference_fields = ["sense", "label", "gloss", "source_definition"]
    references = {}
    items = []
    for row in rows:
        indices = []
        for comparison in row["comparisons"]:
            entry = tuple(comparison[field] for field in reference_fields)
            indices.append(references.setdefault(entry, len(references)))
        items.append([*(row.get(field) for field in fields), indices])
    return {"candidate_columns": [*fields, "references"], "reference_columns": reference_fields,
            "references": list(references), "candidates": items}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, default=ROOT / "runs/language-dev84/batch.json")
    parser.add_argument("--neighbors", type=int, default=4)
    parser.add_argument("--packet-size", type=int, default=24)
    parser.add_argument("--tokenizer", type=Path, help="optional local tokenizer JSON for measuring both inputs")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.neighbors < 1 or args.packet_size < 1:
        parser.error("neighbors and packet size must be positive")
    baseline, proposed = source_rows(args.batch)
    old = catalog(baseline)
    annotate(old, proposed)
    # Supply all new candidates with their evidence. Keep the historical catalog local.
    packets = neighbors(old, proposed, args.neighbors)
    plain = [{key: value for key, value in row.items() if key != "comparisons"} for row in packets]
    full = compact({"new": plain, "older": [{key: row[key] for key in
                    ("sense", "label", "gloss", "source_definition")} for row in old]})
    grouped = [pack(packets[i:i + args.packet_size]) for i in range(0, len(packets), args.packet_size)]
    out = "".join(compact(group) + "\n" for group in grouped)
    cases = {}
    for row in packets:
        wanted = KNOWN_OVERLAPS.get(row["sense"])
        if wanted:
            seen = [other["sense"] for other in row["comparisons"]]
            cases[row["sense"]] = {"expected_overlap": wanted, "retrieved": seen,
                                  "rank": seen.index(wanted) + 1 if wanted in seen else None}
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None, "model": "local retrieval",
              "model_tokens": None, "command": ["python", "experiments/lexical_review_packets.py", *sys.argv[1:]],
              "batch": args.batch.as_posix(), "baseline_entries": len(old), "candidates": len(proposed),
              "comparison_limit": args.neighbors, "packets": len(grouped), "packet_size": args.packet_size,
              "full_context_utf8_bytes": len(full.encode()),
              "targeted_context_utf8_bytes": len(out.encode()), "packet_sha256": sha256(out.encode()).hexdigest(),
              "known_overlap_results": cases, "admitted_fixed_entries": 0}
    if args.tokenizer is not None:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        counts = [len(tokenizer.encode(value, add_special_tokens=False).ids) for value in (full, out)]
        report["proxy_tokenizer"] = {"name": args.tokenizer.name,
                                     "sha256": sha256(args.tokenizer.read_bytes()).hexdigest(),
                                     "full_context_tokens": counts[0], "targeted_context_tokens": counts[1]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(out.encode())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Prepared {len(packets)} candidates. Retrieved {sum(c['rank'] is not None for c in cases.values())} "
          f"of {len(cases)} checked overlaps. Input {report['targeted_context_utf8_bytes']:,} versus "
          f"{report['full_context_utf8_bytes']:,} UTF-8 bytes.")


if __name__ == "__main__":
    main()
