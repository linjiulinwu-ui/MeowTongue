"""Check reviewed catalog shards against a frozen inventory, then append up to its next checkpoint."""

import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from awlp.action_lexicon import Action
from awlp.noun_lexicon import Noun
from awlp.wordnet import WordNet
from experiments.inventory_checkpoint import TRANSLATION_FIELDS, _norm, review_inventory, source_definition
from experiments.language_progress import DICTIONARY_REFERENCE, fixed_core_signs, generate_days
from experiments.produce_cat_words import DEFAULT_DB, SOURCE_LANGUAGE, fixed_names

RESULTS = ROOT / "experiments/results"
EXPRESSION = re.compile(r"[a-z]+(?:-[a-z]+)*")


def columns(kind: str, translated: bool) -> list[str]:
    return ["label", "sense", *(["roles"] if kind == "v" else []), "gloss",
            *(TRANSLATION_FIELDS if translated else [])]


def read_review(path: Path, expected_columns: list[str]) -> tuple[list[dict], str]:
    data = path.read_bytes()
    reader = csv.DictReader(StringIO(data.decode("utf-8-sig"), newline=""), delimiter="\t")
    rows = list(reader)
    header = reader.fieldnames or []
    if (len(header) != len(expected_columns) or set(header) != set(expected_columns)
            or any(None in row or any(value is None for value in row.values()) for row in rows)):
        raise ValueError(f"incorrect review format: {path}")
    return rows, sha256(data).hexdigest()


def identify(row: dict, kind: str, index: WordNet, reserved_nouns: set[str]) -> str:
    if not row["gloss"].strip():
        raise ValueError("missing reviewed meaning")
    definition = source_definition(row, kind, index)
    sense = row["sense"]
    if kind == "n":
        parent = next((key for key in index.direct_parents(sense) if key.endswith("-n")), None)
        Noun(row["label"], sense, parent)
        if sense in reserved_nouns:
            raise ValueError("the source sense is reserved by the existing core vocabulary")
        if row.get("source_parent", parent) != parent or index.evidence(("oewn_kind_of", parent, sense)) is not None:
            raise ValueError("the recorded parent differs from the catalog parent or forms a cycle")
    elif row["roles"] in {"agent", "agent,patient"}:
        Action(row["label"], sense, row["roles"] == "agent,patient")
    else:
        raise ValueError("unrecognized action roles")
    return definition


def row_keys(row: dict, kind: str, definition: str) -> tuple:
    return _norm(row["label"]), row["sense"], _norm(row["gloss"]), (kind, _norm(definition))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="the batch manifest and paths to its reviewed input tables")
    parser.add_argument("--accept", action="store_true", help="save the checked tables to the formal catalog")
    args = parser.parse_args()
    manifest = json.loads(args.config.read_bytes())
    release = __version__.rsplit(".", 1)[-1]
    prior = manifest["baseline"]
    if manifest["version"] != release or not re.fullmatch(r"dev[0-9]+", prior):
        raise ValueError("invalid batch version or baseline")
    directory = args.config.resolve().parent
    groups = manifest["shards"]
    if any(not EXPRESSION.fullmatch(name) or cfg["kind"] not in {"n", "v"} or type(cfg["translated"]) is not bool
           for name, cfg in groups.items()):
        raise ValueError("invalid reviewed-shard name or format in manifest")
    source = {name: read_review(directory / cfg["file"], columns(cfg["kind"], cfg["translated"]))
              for name, cfg in groups.items()}
    old = {kind: json.loads((RESULTS / f"{prefix}-{prior}.json").read_bytes())["reviewed_senses"]
           for kind, prefix in (("n", "language-nouns"), ("v", "language-progress"))}
    starting = json.loads((RESULTS / f"language-summary-{prior}.json").read_bytes())["volume"]["numerator"]
    core = fixed_core_signs() + [row["key"] for row in generate_days()]
    if starting != len(core) + sum(len(rows) for rows in old.values()):
        raise ValueError("the prior summary does not match its catalog rows")
    quantum = DICTIONARY_REFERENCE // 10
    limit = min(DICTIONARY_REFERENCE, (starting // quantum + 1) * quantum)
    used = ({_norm(label): {"label": label, "sense": "core"} for label in core}, {}, {}, {})
    reasons = ("canonical spelling", "source sense", "editorial meaning", "source definition")
    manual = manifest.get("hold", {})
    seen_holds = set()
    eligible, rejected = [], []
    with closing(WordNet(DEFAULT_DB)) as index:
        for kind, rows in old.items():
            for row in rows:
                for key, mapping in zip(row_keys(row, kind, source_definition(row, kind, index)), used, strict=True):
                    mapping[key] = row
        reserved = {sense["id"] for label in fixed_names() for sense in index.lookup(label, language=SOURCE_LANGUAGE)}
        for name in groups:
            kind = groups[name]["kind"]
            for row in source[name][0]:
                record = {"shard": name, "kind": kind, "row": row}
                if row["sense"] in manual:
                    seen_holds.add(row["sense"])
                    rejected.append({**record, "reason": manual[row["sense"]]})
                    continue
                try:
                    definition = identify(row, kind, index, reserved)
                except ValueError as exc:
                    rejected.append({**record, "reason": str(exc)})
                    continue
                checks = list(zip(row_keys(row, kind, definition), used, reasons, strict=True))
                duplicate = next(((mapping[key], reason) for key, mapping, reason in checks if key in mapping), None)
                if duplicate:
                    prior_row, reason = duplicate
                    rejected.append({**record, "reason": f"repeats {reason}",
                                     "earlier": {key: prior_row[key] for key in ("label", "sense")}})
                    continue
                for key, mapping, _ in checks:
                    mapping[key] = row
                eligible.append(record)
        if seen_holds != manual.keys():
            raise ValueError("an editorial hold is missing in the reviewed input tables")
        selected = eligible[:limit - starting]
        accepted = {kind: old[kind] + [item["row"] for item in selected if item["kind"] == kind] for kind in old}
        audit = review_inventory(core, accepted["n"], accepted["v"], index)
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None, "model": "pinned reference index",
              "command": ["python", "experiments/admit_lexical_batch.py", *sys.argv[1:]], "previous": starting,
              "next_gate": limit, "entry_count": audit["entry_count"], "checks": audit["deduplication"],
              "counts_by_shard": dict(Counter(item["shard"] for item in selected)),
              "source_sha256": {name: digest for name, (_, digest) in source.items()},
              "selected": selected, "rejected": rejected, "deferred_at_boundary": eligible[len(selected):]}
    if args.accept:
        for name, cfg in groups.items():
            kind = cfg["kind"]
            family = "nouns" if kind == "n" else "actions"
            path = ROOT / "data" / f"cat-{family}-review-{name}-{release}.tsv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, columns(kind, cfg["translated"]), delimiter="\t", lineterminator="\n")
                writer.writeheader()
                writer.writerows(item["row"] for item in selected if item["shard"] == name)
    out = RESULTS / f"lexicon-admission-{release}.json" if args.accept else directory / "admission-preview.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(selected)} entries selected, {len(rejected)} held, {audit['entry_count']} total.")


if __name__ == "__main__":
    main()
