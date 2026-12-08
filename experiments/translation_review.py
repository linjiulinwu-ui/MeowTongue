"""Pack a pinned translation queue and turn reviewed replies into AWLP admission inputs."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"
sys.path.insert(0, str(ROOT))

from awlp import __version__
from awlp.action_lexicon import Action
from awlp.noun_lexicon import Noun
from awlp.wordnet import WordNet
from experiments.admit_lexical_batch import columns
from experiments.inventory_checkpoint import _norm, source_definition
from experiments.lexical_review_packets import compact
from experiments.produce_cat_words import DEFAULT_DB, fixed_names


FIELDS = {"id", "pos", "lemma", "definition", "parent_id", "parent_definition", "example_parent_label"}
SENSE = re.compile(r"oewn-[0-9]+-([nv])\Z")
PLAN_FORMAT = "awlp-translation-review/1"


def checksum(data: bytes) -> str:
    return sha256(data).hexdigest()


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def write(path: Path, body: bytes) -> None:
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            stream.write(body)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def save(path: Path, value: object) -> None:
    write(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def load_source(path: Path) -> tuple[bytes, list[dict]]:
    raw = path.read_bytes()
    rows = json.loads(raw) if raw.lstrip().startswith(b"[") else [json.loads(line) for line in raw.splitlines() if line.strip()]
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or row.keys() != FIELDS:
            raise ValueError("source rows must have the pinned translation-queue fields")
        match = SENSE.fullmatch(row["id"]) if isinstance(row["id"], str) else None
        if not match or match[1] != row["pos"] or row["id"] in seen:
            raise ValueError("invalid or duplicate source sense ID")
        if (any(not isinstance(row[k], str) or not row[k].strip() for k in ("lemma", "definition"))
                or any(row[k] is not None and not isinstance(row[k], str) for k in FIELDS - {"id", "pos", "lemma", "definition"})):
            raise ValueError(f"invalid source evidence for {row['id']}")
        seen.add(row["id"])
    return raw, rows


def baseline(tag: str) -> tuple[set[str], set[str], dict[str, str]]:
    if not re.fullmatch(r"dev[0-9]+", tag):
        raise ValueError("baseline must be a devNN vocabulary snapshot")
    blocked, labels, pins = set(), {_norm(label) for label in fixed_names()}, {}
    for family in ("nouns", "progress"):
        path = RESULTS / f"language-{family}-{tag}.json"
        raw = path.read_bytes()
        pins[path.name] = checksum(raw)
        for row in json.loads(raw)["reviewed_senses"]:
            blocked.add(row["sense"])
            labels.add(_norm(row["label"]))
    for path in sorted(RESULTS.glob("lexicon-admission-dev*.json")):
        if int(path.stem.rsplit("dev", 1)[1]) > int(tag[3:]):
            continue
        raw = path.read_bytes()
        pins[path.name] = checksum(raw)
        report = json.loads(raw)
        for row in report.get("rejected", []):
            blocked.add(row["row"]["sense"])
            labels.add(_norm(row["row"]["label"]))
        labels.update(_norm(label) for label in report.get("editorial_decisions", {}).get("held", {}))
    return blocked, labels, pins


def render(source: list[dict], offsets: list[int]) -> tuple[dict, str]:
    rows = [source[i] for i in offsets]
    kind = rows[0]["pos"]
    if any(row["pos"] != kind for row in rows):
        raise ValueError("review packets must use one part of speech")
    parents = {}
    body = {"p": [], "r": []}
    for row in rows:
        parent = (row["parent_id"], row["parent_definition"], row["example_parent_label"])
        slot = parents.setdefault(parent, len(parents))
        body["r"].append([row["lemma"], row["definition"], slot])
    body["p"] = [[definition, label] for _, definition, label in parents]
    payload = compact(body)
    ids = [row["id"] for row in rows]
    parent_ids = [ident for ident, _, _ in parents]
    packet_id = checksum(compact([kind, ids, parent_ids, body]).encode())[:16]
    header = instructions(kind, packet_id, "p=[parent definition,Chinese hint]. r=[lemma,definition,p index].")
    entry = {"id": packet_id, "pos": kind, "offsets": offsets, "sense_ids": ids, "parent_ids": parent_ids}
    return entry, header + payload + "\n"


def instructions(kind: str, packet: str, layout: str) -> str:
    fields = "row,label,gloss,contrast" + (",roles" if kind == "v" else "")
    roles = " Roles: agent or agent,patient." if kind == "v" else ""
    return (f"{kind} {packet}. {layout} Zero-based rows. Use source sense, 2–6 Chinese characters for label, "
            "distinct Chinese gloss and contrast. "
            f"Return JSON with packet='{packet}', approve as [{fields}] rows, hold as [row,reason] rows. "
            f"Omit undecided.{roles}\n")


def restore(entry: dict, prompt: str) -> list[dict]:
    body = json.loads(prompt.split("\n", 1)[1])
    parents = [(ident, *data) for ident, data in zip(entry["parent_ids"], body["p"], strict=True)]
    rows = []
    for ident, (lemma, definition, slot) in zip(entry["sense_ids"], body["r"], strict=True):
        if type(slot) is not int or not 0 <= slot < len(parents):
            raise ValueError("invalid parent reference")
        parent, meaning, hint = parents[slot]
        rows.append({"id": ident, "pos": entry["pos"], "lemma": lemma, "definition": definition,
                     "parent_id": parent, "parent_definition": meaning, "example_parent_label": hint})
    return rows


def pack(source: list[dict], offsets: list[int], size: int, measure: Callable[[str], int] | None = None,
         budget: int | None = None) -> list[tuple[dict, str]]:
    groups = defaultdict(dict)
    for i in offsets:
        row = source[i]
        key = (row["parent_id"], row["parent_definition"], row["example_parent_label"])
        groups[row["pos"]].setdefault(key, []).append(i)
    output = []
    for buckets in groups.values():
        ordered = [index for bucket in buckets.values() for index in bucket]
        while ordered:
            count = min(size, len(ordered))
            entry, prompt = render(source, ordered[:count])
            if budget is not None and measure(prompt) > budget:
                lower, upper = 1, count - 1
                if measure(render(source, ordered[:1])[1]) > budget:
                    raise ValueError(f"input budget is smaller than one source row: {source[ordered[0]]['id']}")
                while lower < upper:
                    mid = (lower + upper + 1) // 2
                    if measure(render(source, ordered[:mid])[1]) <= budget:
                        lower = mid
                    else:
                        upper = mid - 1
                count = lower
                entry, prompt = render(source, ordered[:count])
            output.append((entry, prompt))
            ordered = ordered[count:]
    return output


def staged_holds(paths: list[Path], source_hash: str, source_ids: set[str], baseline_tag: str) -> set[str]:
    held = set()
    for path in paths:
        record = json.loads(path.read_bytes())
        version = re.fullmatch(r"\d+\.\d+\.\d+\.dev(\d+)", record.get("version", ""))
        if (record.get("source_sha256") != source_hash or version is None
                or int(version[1]) > int(baseline_tag[3:])):
            raise ValueError(f"{path}: staged holds use another source or a later baseline")
        holds = set(record["held"]) | set(record["input_conflicts"])
        if not holds <= source_ids:
            raise ValueError(f"{path}: a staged hold is outside the pinned source")
        held.update(holds)
    return held


def prepare(args: argparse.Namespace) -> None:
    raw, source = load_source(args.source)
    inputs = {path.resolve() for path in (args.source, *args.resume_plan, *args.resume_response, *args.resume_stage)}
    outputs = {path.resolve() for path in (args.out / "requests.jsonl", args.out / "plan.json", args.report)}
    if inputs & outputs or len(outputs) != 3 or args.start > len(source):
        raise ValueError("use distinct input and output paths and a start within the source queue")
    blocked, labels, pins = baseline(args.baseline)
    source_hash = checksum(raw)
    archived_holds = staged_holds(args.resume_stage, source_hash, {row["id"] for row in source}, args.baseline)
    blocked.update(archived_holds)
    reviewed = set()
    if args.resume_plan:
        manifest = load_plans(args.resume_plan, args.baseline, source_hash, pins)
        approved, held = assemble(source, manifest, [row for path in args.resume_response for row in lines(path)], labels)
        reviewed = set(held) | {row["sense"] for group in approved.values() for row in group}
    eligible = [i for i in range(args.start, len(source)) if source[i]["id"] not in blocked]
    offsets = [i for i in eligible if source[i]["id"] not in reviewed]
    skipped = len(eligible) - len(offsets)
    if args.limit is not None:
        offsets = offsets[:args.limit]
    measure = None
    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        tokenizer.no_truncation()
        tokenizer.no_padding()

        def measure(prompt: str) -> int:
            return len(tokenizer.encode(prompt, add_special_tokens=False).ids)

    elif args.tiktoken_encoding:
        import tiktoken

        encoding = tiktoken.get_encoding(args.tiktoken_encoding)

        def measure(prompt: str) -> int:
            return len(encoding.encode_ordinary(prompt))

    packets = pack(source, offsets, args.packet_size, measure, args.max_input_tokens)
    if len({entry["id"] for entry, _ in packets}) != len(packets):
        raise ValueError("packet identifier collision")
    variants = {name: defaultdict(int, requests=0, utf8_bytes=0)
                for name in ("source_json", "compact_inline_parents", "shared_parents")}
    public = []
    manifest = []
    for entry, prompt in packets:
        originals = [source[i] for i in entry["offsets"]]
        if restore(entry, prompt) != originals:
            raise ValueError("source evidence changed across packet projection")
        json_header = instructions(entry["pos"], entry["id"], "Each row is a source object with its parent evidence.")
        inline_header = instructions(entry["pos"], entry["id"],
                                    "Rows: [lemma,definition,parent definition,Chinese parent hint].")
        representations = {
            "source_json": json_header + compact(originals) + "\n",
            "compact_inline_parents": inline_header + compact([[row[k] for k in
                ("lemma", "definition", "parent_definition", "example_parent_label")] for row in originals]) + "\n",
            "shared_parents": prompt,
        }
        for name, text in representations.items():
            counts = variants[name]
            counts["requests"] += 1
            counts["utf8_bytes"] += len(text.encode())
            if measure:
                amount = measure(text)
                counts["input_tokens"] += amount
                counts["largest_request_tokens"] = max(counts["largest_request_tokens"], amount)
        manifest.append({**entry, "prompt_sha256": checksum(prompt.encode())})
        public.append({"packet": entry["id"], "prompt": prompt})
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out / "requests.jsonl", "".join(compact(row) + "\n" for row in public).encode())
    save(args.out / "plan.json", {"format": PLAN_FORMAT, "source_sha256": source_hash, "baseline": args.baseline,
                                  "baseline_sha256": pins, "source": args.source.as_posix(), "packets": manifest})
    record = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "deterministic translation-review preparation", "model_tokens": None,
              "command": ["python", "experiments/translation_review.py", *sys.argv[1:]], "source_sha256": source_hash,
              "not_queued_from_baseline_or_holds": len(source) - args.start - len(eligible),
              "staged_holds": len(archived_holds),
              "not_queued_from_previous_replies": skipped, "queued": len(offsets),
              "review_limit_per_packet": args.packet_size, "proxy_input_token_cap": args.max_input_tokens,
              "admitted_fixed_entries": 0, "evidence_round_trip_equal": True, "variants": variants}
    if args.tokenizer:
        record["proxy_tokenizer"] = {"name": args.tokenizer.name, "sha256": checksum(args.tokenizer.read_bytes())}
    elif args.tiktoken_encoding:
        record["proxy_tokenizer"] = {"name": encoding.name, "library": "tiktoken", "version": tiktoken.__version__}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    save(args.report, record)
    print(f"Prepared {len(offsets):,} candidates in {len(packets)} review requests.")


def reviewed_row(item: dict, fields: list[str]) -> dict:
    label, gloss, contrast, *roles = [value.strip() for value in fields]
    if _norm(gloss) == _norm(contrast):
        raise ValueError(f"missing distinction: {label}")
    if item["pos"] == "n":
        Noun(label, item["id"], item["parent_id"])
    else:
        if roles[0] not in ("agent", "agent,patient"):
            raise ValueError(f"invalid action role: {label}")
        Action(label, item["id"], roles[0] == "agent,patient")
    row = {"label": label, "sense": item["id"], "gloss": gloss,
           "source_lemma": item["lemma"], "source_definition": item["definition"],
           "source_parent": item["parent_id"] or "", "source_parent_definition": item["parent_definition"] or "",
           "contrast": contrast}
    if roles:
        row["roles"] = roles[0]
    return row


def assemble(source: list[dict], manifest: list[dict], responses: list[dict], labels: set[str], *,
             normalize: Callable[[str], str] = _norm, check: Callable[[dict, str], None] | None = None,
             conflicts: dict | None = None) -> tuple[dict, dict]:
    packets = {}
    for entry in manifest:
        if not isinstance(entry, dict) or not isinstance(offsets := entry.get("offsets"), list):
            raise ValueError("invalid review plan packet")
        if (not offsets or any(type(i) is not int or not 0 <= i < len(source) for i in offsets)
                or len(set(offsets)) != len(offsets)):
            raise ValueError("repeated or invalid packet rows in review plan")
        expected, prompt = render(source, offsets)
        if (entry != {**expected, "prompt_sha256": checksum(prompt.encode())}
                or packets.get(expected["id"], entry) != entry):
            raise ValueError("review plan does not match the pinned source")
        packets[entry["id"]] = entry
    approved, held, answered = {"n": [], "v": []}, {}, set()
    used = {normalize(label) for label in labels}
    for response in responses:
        if (not isinstance(response, dict) or "packet" not in response
                or any(key not in {"packet", "approve", "hold"} for key in response)):
            raise ValueError("invalid review response")
        key = response["packet"]
        if not isinstance(key, str) or key not in packets:
            raise ValueError("unknown response packet")
        packet = packets[key]
        kind = packet["pos"]
        for status in ("approve", "hold"):
            decisions = response.get(status, [])
            if not isinstance(decisions, list):
                raise ValueError(f"expected a list of {status} rows")
            for decision in decisions:
                size = 2 if status == "hold" else 5 if kind == "v" else 4
                if not isinstance(decision, list) or len(decision) != size:
                    raise ValueError(f"invalid {status} row in {key}")
                local, *fields = decision
                if (type(local) is not int or not 0 <= local < len(packet["offsets"])
                        or any(not isinstance(value, str) or not value.strip() or any(c in value for c in "\r\n\t") for value in fields)):
                    raise ValueError(f"unknown or malformed row in {key}")
                index = packet["offsets"][local]
                if index in answered:
                    raise ValueError(f"source row was reviewed twice: {source[index]['id']}")
                answered.add(index)
                item = source[index]
                if status == "hold":
                    held[item["id"]] = fields[0].strip()
                    continue
                try:
                    row = reviewed_row(item, fields)
                    spelling = normalize(row["label"])
                    if spelling in used:
                        raise ValueError(f"duplicate label or previously held spelling: {row['label']}")
                    if check:
                        check(row, kind)
                except ValueError as error:
                    if conflicts is None:
                        raise ValueError(f"{key}/{local}: {error}") from error
                    conflicts[item["id"]] = {"label": fields[0].strip(), "reason": str(error)}
                    continue
                approved[kind].append(row)
                used.add(spelling)
    return approved, held


def load_plans(paths: list[Path], tag: str, source_sha256: str, pins: dict) -> list[dict]:
    manifest = []
    for path in paths:
        plan = json.loads(path.read_bytes())
        if (plan.get("format") != PLAN_FORMAT or plan["source_sha256"] != source_sha256 or plan["baseline"] != tag
                or plan["baseline_sha256"] != pins):
            raise ValueError("source or baseline has changed; prepare a fresh review plan")
        manifest.extend(plan["packets"])
    return manifest


def stage(args: argparse.Namespace) -> None:
    inputs = {path.resolve() for path in (args.source, *args.plan, *args.responses)}
    if any((args.out / name).resolve() in inputs for name in ("batch.json", "review-summary.json")):
        raise ValueError("stage outputs may not overwrite a review input")
    raw, source = load_source(args.source)
    tag = json.loads(args.plan[0].read_bytes())["baseline"]
    blocked, labels, pins = baseline(tag)
    manifest = load_plans(args.plan, tag, checksum(raw), pins)
    responses = [row for path in args.responses for row in lines(path)]
    conflicts = {}
    if args.hold_conflicts:
        from opencc import OpenCC

        converter = OpenCC("t2s")
        with closing(WordNet(DEFAULT_DB)) as index:
            def check(row: dict, kind: str) -> None:
                if row["sense"] in blocked:
                    raise ValueError("already fixed or previously held source sense")
                source_definition(row, kind, index)

            approved, held = assemble(source, manifest, responses, labels, check=check, conflicts=conflicts,
                                      normalize=lambda label: _norm(converter.convert(label)))
    else:
        approved, held = assemble(source, manifest, responses, labels)
    if any(row["sense"] in blocked for rows in approved.values() for row in rows):
        raise ValueError("a response tries to approve a baseline or previously held sense")
    if not any(approved.values()):
        raise ValueError("no rows approved; no admission input produced")
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {"version": __version__.rsplit(".", 1)[-1], "baseline": tag, "hold": {}, "shards": {}}
    for kind, shard in (("n", "reviewed-nouns"), ("v", "reviewed-actions")):
        if not approved[kind]:
            continue
        stream = StringIO(newline="")
        writer = csv.DictWriter(stream, columns(kind, True), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(approved[kind])
        data = stream.getvalue().encode()
        path = args.out / f"{shard}-{checksum(data)[:16]}.tsv"
        if path.resolve() in inputs:
            raise ValueError("stage output may not overwrite a review input")
        write(path, data)
        manifest["shards"][shard] = {"kind": kind, "translated": True, "file": path.name}
    save(args.out / "review-summary.json", {"version": __version__, "date": date.today().isoformat(), "seed": None,
        "model": "local validation of supplied editorial replies", "model_tokens": None,
        "command": ["python", "experiments/translation_review.py", *sys.argv[1:]], "source_sha256": checksum(raw),
        "plan_sha256": {path.as_posix(): checksum(path.read_bytes()) for path in args.plan},
        "response_sha256": {path.as_posix(): checksum(path.read_bytes()) for path in args.responses},
        "staged": {kind: len(rows) for kind, rows in approved.items()}, "held": held, "input_conflicts": conflicts,
        "admitted_fixed_entries": 0})
    save(args.out / "batch.json", manifest)
    print(f"Staged {sum(map(len, approved.values())):,} reviewed rows. Admission remains a separate command.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("prepare")
    make.add_argument("source", type=Path)
    make.add_argument("--baseline", required=True)
    make.add_argument("--out", type=Path, required=True)
    make.add_argument("--report", type=Path, required=True)
    make.add_argument("--start", type=int, default=0)
    make.add_argument("--limit", type=int)
    make.add_argument("--packet-size", type=int, default=32)
    tokenizer_options = make.add_mutually_exclusive_group()
    tokenizer_options.add_argument("--tokenizer", type=Path)
    tokenizer_options.add_argument("--tiktoken-encoding", help="optional tiktoken encoding for input estimates")
    make.add_argument("--max-input-tokens", type=int)
    make.add_argument("--resume-plan", action="append", type=Path, default=[])
    make.add_argument("--resume-response", action="append", type=Path, default=[])
    make.add_argument("--resume-stage", action="append", type=Path, default=[],
                      help="reuse holds and conflicts from a staged report for this source after updating the baseline")
    build = commands.add_parser("stage")
    build.add_argument("source", type=Path)
    build.add_argument("--plan", type=Path, action="append", required=True)
    build.add_argument("--responses", type=Path, action="append", required=True)
    build.add_argument("--out", type=Path, required=True)
    build.add_argument("--hold-conflicts", action="store_true", help="keep other rows when source or simplified spellings conflict")
    args = parser.parse_args()
    if args.command == "prepare":
        if (args.start < 0 or args.packet_size < 1 or (args.limit is not None and args.limit < 1)
                or (args.max_input_tokens is not None
                    and (args.max_input_tokens < 1 or not (args.tokenizer or args.tiktoken_encoding)))):
            parser.error("use nonnegative start, positive sizes, and a tokenizer for token limits")
        if bool(args.resume_plan) != bool(args.resume_response):
            parser.error("resume requires at least one plan and one response file")
        prepare(args)
    else:
        stage(args)


if __name__ == "__main__":
    main()
