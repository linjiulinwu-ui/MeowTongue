"""Generate and audit append-only cat-language noun batches."""

import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import date
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, cat_voice, codec, logic, noun_lexicon as nouns, open_language, wordnet
from experiments.inventory_checkpoint import HELD_NOUN_SENSES, TRANSLATION_FIELDS, source_definition
from experiments.language_progress import (
    DICTIONARY_REFERENCE, audit_current, enrolled_actions, fixed_core_signs, generate_days, logic_progress, progress,
    validate_catalog_audit,
)

GATE_SIZE = DICTIONARY_REFERENCE // 10
SEED = None
REVIEW_SIZE = 24
SOURCE_LANGUAGE = nouns.CHINESE.language
BASE_INPUTS = ROOT / "runs/wordnet"
DEFAULT_DB = ROOT / "runs/open-codebook-dev46/audit/lexicon.sqlite"
DEFAULT_WORK = ROOT / "runs/language-dev113"
DEFAULT_REPORT = ROOT / "experiments/results/language-nouns-dev113.json"
PREVIOUS_REPORT = ROOT / "experiments/results/language-nouns-dev112.json"
PREVIOUS_ACTION_REPORT = ROOT / "experiments/results/language-progress-dev112.json"
PREVIOUS_CATALOGS = ROOT / "runs/language-dev112"
DEFAULT_GLOSS_REVISIONS = ROOT / "data/cat-noun-gloss-revisions-dev73.json"
DEFAULT_REVIEWS = [ROOT / "data" / f"cat-nouns-review-{batch}.tsv" for batch in
                   ("dev64", "dev65", "nature-dev68", "tools-dev68", "everyday-dev68",
                    "measures-dev69", "nature-dev69", "tools-dev69", "society-dev69",
                    "maths-dev70", "nature-dev70", "tools-dev70", "society-dev70",
                    "signals-dev71", "nature-dev71", "tools-dev71", "society-dev71",
                    "food-dev72", "nature-dev72", "tools-dev72", "society-dev72",
                    "nature-dev73", "tools-dev73", "society-dev73",
                    "nature-dev74", "tools-dev74", "society-dev74",
                    "nature-dev75", "tools-dev75", "society-dev75", "polysemy-dev75",
                    "nature-dev76", "tools-dev76", "polysemy-dev76", "nature-dev77", "tools-dev77",
                    "nature-dev78", "tools-dev78", "polysemy-dev78", "translated-nature-dev79",
                    "translated-tools-dev79", "mapped-nature-dev79", "mapped-tools-dev79",
                    "mapped-nature-dev80", "translated-nature-dev80", "mapped-tools-dev80",
                    "translated-tools-dev80", "mapped-society-dev80", "translated-society-dev80",
                    "mapped-nature-dev81", "translated-nature-dev81", "mapped-tools-dev81", "translated-tools-dev81",
                    "translated-concepts-dev81",
                    "mapped-nature-dev82", "translated-nature-dev82", "translated-tools-dev82",
                    "mapped-nature-dev83", "translated-nature-dev83", "mapped-tools-dev83", "translated-tools-dev83",
                    "mapped-nature-dev84", "translated-nature-dev84", "mapped-tools-dev84", "translated-tools-dev84",
                    "mapped-nature-dev85", "translated-nature-dev85", "mapped-tools-dev85", "translated-tools-dev85", "translated-editorial-dev88", "mapped-everyday-dev90", "mapped-everyday-dev92", "mapped-everyday-dev95", "mapped-everyday-dev97", "mapped-everyday-dev99", "mapped-everyday-dev101", "mapped-everyday-dev102", "mapped-carry-dev103", "mapped-scope-dev107", "translated-scope-dev107", "reviewed-nouns-dev108", "reviewed-nouns-dev109", "reviewed-nouns-dev110", "reviewed-nouns-dev111", "mapped-sample-dev112", "reviewed-nouns-dev113")]
LOOSE_NUMBER_PHRASE = re.compile(r"^[一二三四五六七八九十百千万零两半某几]")
REJECTED_PILOT = {"一伙": "词形表示一群人，候选义项则是劳动者阶层。",
                  "一刀": "多义量词，不能凭这一写法固定为一刀纸。",
                  "围巾": "候选义项指无袖罩衣。", "雨衣": "候选义项仅指特定面料及款式的雨衣。",
                  "布袋": "候选义项指裤子后袋。", "桌子": "与书桌撞义，前者通常指更广的家具类型。",
                  "衬衣": "和已入选的衬衫使用同一词义编号。", "堤坝": "和已入选的水坝使用同一词义编号。",
                  "厕所": "候选只指军事区域中的公共厕所。", "推车": "候选指高尔夫球场代步车。",
                  "苏打水": "候选指含阿司匹林的制酸泡腾片。", "纯银": "候选指允许铜成分的银合金。",
                  "教科书": "和已入选的课本使用同一词义编号。", "湿地": "和沼泽撞义，但湿地通常范围更广。"}
_SELECT = """
with monosemous as (
    select term, min(id) as sense from localized where language=?
    group by term having count(distinct id)=1
)
select m.term, c.id, (select min(p.parent) from parent p join concept t on t.id=p.parent
                     where p.child=c.id and p.parent<>c.id and t.pos='n' and trim(t.definition)<>'')
from monosemous m join concept c on c.id=m.sense
where c.pos='n' and trim(c.definition)<>''
order by length(m.term), m.term, c.id
"""


def _plain(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _replace(path: Path, payload: bytes) -> None:
    draft = path.with_suffix(path.suffix + ".tmp")
    draft.write_bytes(payload)
    draft.replace(path)


def notices(folder: Path, archives: Path) -> dict:
    """Copy pinned source license and citation files into the generated local catalog folder."""
    english = archives / "english-wordnet-2025.xml.gz"
    chinese = archives / f"{nouns.CHINESE.package}-{nouns.SOURCE['chinese_release']}.tar.xz"
    if (_sha(english), _sha(chinese)) != (wordnet.SOURCE_SHA256, nouns.CHINESE.sha256):
        raise ValueError("source archives do not match the declared WordNet releases")
    materials = {}
    with tarfile.open(chinese, "r:xz") as package:
        for member in package.getmembers():
            name = Path(member.name).name
            if member.isfile() and name.lower() in {"license", "citation.bib", "readme.md", "citation.cff"}:
                if member.size > 64_000 or name in materials:
                    raise ValueError("unexpected repeated or oversized Chinese WordNet notice")
                with package.extractfile(member) as raw:
                    materials[name] = raw.read()
    if not any(name.lower() == "license" for name in materials):
        raise ValueError("Chinese WordNet source notice missing")
    for name, contents in materials.items():
        _replace(folder / ("COW-" + name), contents)
    note = {
        "source_archives": {english.name: wordnet.SOURCE_SHA256, chinese.name: nouns.CHINESE.sha256},
        "Chinese Open Wordnet": {"creators": ["Francis Bond", "Shan Wang"], "version": "OMW 2.0",
                                "source": nouns.CHINESE.url, "notices": ["COW-" + name for name in sorted(materials)]},
        "Open English WordNet": {"creators": ["Princeton WordNet", "Open English WordNet Team"], "edition": "2025",
                                 "source": wordnet.SOURCE_URL,
                                 "license": "https://github.com/globalwordnet/english-wordnet/blob/main/LICENSE.md"},
        "changes": "AWLP filters normalized Chinese noun labels, deduplicates synonym sets, and records one direct parent.",
    }
    _replace(folder / "SOURCE-NOTICES.json", _plain(note))
    return note


def fixed_names() -> set[str]:
    labels = {name for sign in cat_script.signs() if sign.kind in {"word", "relation"} for name in (sign.label, sign.key)}
    labels.update(row["key"] for row in generate_days())
    return labels


def reviewed(paths: list[Path], dictionary_path: Path, dictionary: wordnet.WordNet) -> tuple[nouns.Nouns, list[dict]]:
    """Fix only individually assessed spellings, meanings and sense IDs."""
    used = fixed_names()
    reserved = {item["id"] for label in used for item in dictionary.lookup(label, language=SOURCE_LANGUAGE)}
    plain_fields = ["label", "sense", "gloss"]
    qualified_fields = [*plain_fields, "source_label", "source_alternatives", "contrast"]
    translated_fields = [*plain_fields, *TRANSLATION_FIELDS]
    rows = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as source:
            reader = csv.DictReader(source, delimiter="\t")
            if reader.fieldnames not in (plain_fields, qualified_fields, translated_fields):
                raise ValueError("review requires label, sense and gloss, with optional qualification or translation columns")
            for row in reader:
                if reader.fieldnames == qualified_fields:
                    try:
                        row["source_alternatives"] = json.loads(row["source_alternatives"])
                    except (TypeError, ValueError) as exc:
                        raise ValueError("qualified review requires a JSON list of pinned alternatives") from exc
                rows.append(row)
    if not rows:
        raise ValueError("no individually reviewed noun candidates")
    selected = []
    with closing(sqlite3.connect(dictionary_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for row in rows:
            label, sense, gloss = (row[key] for key in ("label", "sense", "gloss"))
            if (None in row or not isinstance(gloss, str) or not gloss.strip() or label in used
                    or sense in reserved or label in REJECTED_PILOT):
                raise ValueError(f"conflicting or unreviewed noun {label!r}")
            source_definition(row, "n", dictionary)
            parent = db.execute("select min(p.parent) from parent p join concept c on c.id=p.parent "
                                "where p.child=? and p.parent<>? and c.pos='n' and trim(c.definition)<>''",
                                (sense, sense)).fetchone()[0]
            if "source_parent" in row and row["source_parent"] != parent:
                raise ValueError(f"{label}: reviewed parent differs from the catalog's direct noun category")
            noun = nouns.Noun(label, sense, parent)
            if dictionary.evidence(("oewn_kind_of", noun.parent, noun.sense)) is not None:
                raise ValueError(f"{label}: taxonomic cycle makes this noun unsafe to count")
            selected.append(noun)
            used.add(label)
            reserved.add(sense)
    return nouns.Nouns(selected), rows


def collect(path: Path, dictionary: wordnet.WordNet, limit: int, accepted: nouns.Nouns) -> tuple[nouns.Nouns, dict]:
    labels = fixed_names() | {entry.label for entry in accepted.entries}
    reserved = {item["id"] for label in labels for item in dictionary.lookup(label, language=SOURCE_LANGUAGE)}
    reserved.update(entry.sense for entry in accepted.entries)
    reserved.update(HELD_NOUN_SENSES)
    selected, seen_senses, tally = [], set(reserved), Counter()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for term, sense, parent in db.execute(_SELECT, (SOURCE_LANGUAGE,)):
            if len(selected) == limit:
                break
            tally["seen"] += 1
            if term in labels or sense in seen_senses:
                tally["duplicate_or_preexisting"] += 1
                continue
            if LOOSE_NUMBER_PHRASE.match(term) or term in REJECTED_PILOT:
                tally["screened_weak_labels"] += 1
                continue
            try:
                item = nouns.Noun(term, sense, parent)
            except ValueError:
                tally["outside_scope"] += 1
                continue
            if dictionary.evidence(("oewn_kind_of", item.parent, item.sense)) is not None:
                tally["cyclic"] += 1
                continue
            selected.append(item)
            seen_senses.add(sense)
    if len(selected) != limit:
        raise ValueError(f"only {len(selected)} candidates passed the generation rules")
    return nouns.Nouns(selected), dict(tally)


def _answer(message: dict, program: logic.Language) -> dict:
    result = open_language.answer(message, program)
    if result["kind"] != "ack":
        raise ValueError("noun question rejected by the normal receiver")
    return result["fields"]["value"]


def audit(catalog: nouns.Nouns, reviews: list[dict], dictionary: wordnet.WordNet, folder: Path) -> dict:
    formulas = []
    program = logic.Language({}, lexicon=open_language.lexicon(), evidence=dictionary.evidence)
    no_index = logic.Language({}, lexicon=open_language.lexicon())
    sample_indices = {i * (len(catalog.entries) - 1) // (REVIEW_SIZE - 1) for i in range(REVIEW_SIZE)}
    samples = []
    for index, (noun, review) in enumerate(zip(catalog.entries, reviews, strict=True)):
        if (noun.label, noun.sense) != (review["label"], review["sense"]):
            raise ValueError(f"{noun.label}: the review does not identify this catalog entry")
        definition = source_definition(review, "n", dictionary)
        message = catalog.question(noun.label, ident=index + 1)
        expected = codec.encode(message)
        decoded = cat_script.decode(cat_script.encode(codec.decode(expected)))
        if codec.encode(decoded) != expected:
            raise ValueError(f"{noun.label}: glyph/codec round trip changed the noun question")
        atom = ["oewn_kind_of", noun.sense, noun.parent]
        if decoded["fields"]["value"] != {"act": "ask", "ask": atom}:
            raise ValueError(f"{noun.label}: question does not use exactly the recorded sense and parent")
        direct = _answer(decoded, program)
        reverse = _answer(open_language.packet({"act": "ask", "ask": [atom[0], noun.parent, noun.sense]}, 0), program)
        absent = _answer(message, no_index)
        negative = {"facts": [{"id": "explicit-rebuttal", "literal": ["not", atom]}]}
        disputed = _answer(message, logic.Language(negative, lexicon=open_language.lexicon(), evidence=dictionary.evidence))
        refuted = _answer(message, logic.Language(negative, lexicon=open_language.lexicon()))
        states = [item["state"] for item in (direct, reverse, absent, disputed, refuted)]
        witnesses = sorted(f"oewn{wordnet.EDITION}:{sense}" for sense in (noun.sense, noun.parent))
        if states != ["true", "unknown", "unknown", "both", "false"] or direct["support"] != witnesses:
            raise ValueError(f"{noun.label}: invalid or unsupported logic result {states}")
        formulas.append({"label": noun.label, "sense": noun.sense, "parent": noun.parent, "states": states,
                         "positive_proof": witnesses, "packet_sha256": sha256(expected).hexdigest()})
        if index in sample_indices:
            wav = folder / f"noun-{index + 1:04}.wav"
            score = cat_voice.compile_score(message)
            score.write(wav)
            restored = cat_voice.read(wav)
            if codec.encode(restored) != expected or _answer(restored, program) != direct:
                raise ValueError(f"{noun.label}: raw WAV failed the sound gate")
            samples.append({"label": noun.label, "source_definition": definition,
                            "source_id": noun.sense, "parent_id": noun.parent,
                            "canonical_packet_bytes": len(expected), "semantic_acts": 1, "model_tokens": None,
                            "seconds": sum(c.slot_samples for c in score.calls()) / cat_voice.RATE,
                            "file": wav.name, "sha256": _sha(wav)})
    return {"terms": formulas, "distinct_keys": len(catalog.entries), "random_seed": SEED, "pcm_sample": samples,
            "state_order": ["supported", "reversed_unknown", "no_index_unknown", "conflict", "explicit_refutation"]}


def revise_glosses(reviews: list[dict], revisions: list[dict] | tuple = (), *, require_all: bool = False) -> list[dict]:
    """Apply documented wording corrections without changing spelling, sense or order."""
    by_key = {(row["label"], row["sense"]): row["gloss"] for row in reviews}
    expected_fields = {"label", "sense", "before", "after", "reason"}
    for entry in revisions:
        if (not isinstance(entry, dict) or entry.keys() != expected_fields
                or any(not isinstance(value, str) or not value.strip() for value in entry.values())
                or entry["before"] == entry["after"]):
            raise ValueError("gloss revisions require a sense, label, distinct wording and reason")
        key = (entry["label"], entry["sense"])
        if by_key.get(key) == entry["before"]:
            by_key[key] = entry["after"]
        elif require_all:
            raise ValueError(f"gloss revision does not match the reviewed text for {entry['label']}")
    return [{**row, "gloss": by_key[row["label"], row["sense"]]} for row in reviews]


def gate_plan(previous: dict, base_count: int, catalog: nouns.Nouns, reviews: list[dict],
              revisions: list[dict] | tuple = (), *, previous_inventory: tuple[int, set[int]] | None = None) -> dict:
    """Preserve accepted words and require a dedicated run at every next ten-point boundary."""
    rows = previous["noun_audit"]["terms"]
    reconstructed = nouns.Nouns([nouns.Noun(row["label"], row["sense"], row["parent"]) for row in rows])
    fixed, passed = validate_catalog_audit(previous, _plain(reconstructed.to_json()), base_count)
    length = len(fixed.entries)
    if catalog.entries[:length] != fixed.entries or reviews[:length] != revise_glosses(previous["reviewed_senses"], revisions):
        raise ValueError("the batch would rewrite a previously admitted spelling, sense, parent or gloss")
    last_count, count = base_count + length, base_count + len(catalog.entries)
    if previous_inventory is not None:
        aggregate, completed = previous_inventory
        expected = progress(aggregate, DICTIONARY_REFERENCE, completed)
        if aggregate < last_count or not passed <= completed or set(expected["reached_gates"]) != completed:
            raise ValueError("the prior combined count lacks a consistent checkpoint")
        count += aggregate - last_count
        last_count, passed = aggregate, completed
    next_boundary = min(DICTIONARY_REFERENCE, (last_count // GATE_SIZE + 1) * GATE_SIZE)
    if count > next_boundary:
        raise ValueError(f"split the batch at exactly {next_boundary:,} and audit before accepting the next group")
    return {"previous_count": last_count, "next_boundary": next_boundary, "carry_gates": sorted(passed),
            "new_gate": count * 100 // DICTIONARY_REFERENCE if count == next_boundary and count > last_count else None}


def witness_demo(catalog: nouns.Nouns, folder: Path) -> dict:
    """Recover a typed possession question from sound and retest the old scope error."""
    packet, domains = catalog.witness("自行车", "小周", ["玩具甲", "脚踏车乙"], ident=8191)
    # A known owner link to an object does not establish its class.
    bike = catalog.lookup("自行车").sense
    thing = ["owns", "小周", "玩具甲"]
    toy = ["not", ["instance_of", "玩具甲", bike]]
    possession = ["owns", "小周", "脚踏车乙"]
    typed = ["instance_of", "脚踏车乙", bike]
    worlds = {"unknown": [thing], "true": [thing, toy, possession, typed],
              "false": [thing, toy, ["not", possession], typed],
              "both": [thing, toy, possession, ["not", possession], typed]}
    wav = folder / "typed-witness.wav"
    score = cat_voice.compile_score(packet)
    score.write(wav)
    restored = cat_voice.read(wav)
    if codec.encode(restored) != codec.encode(packet):
        raise ValueError("typed witness changed across the WAV round trip")
    traces = {}
    for expected, atoms in worlds.items():
        facts = [{"id": f"fact{index}", "literal": atom} for index, atom in enumerate(atoms)]
        knowledge = logic.Language({"facts": facts, "domains": domains}, lexicon=open_language.lexicon())
        received = _answer(restored, knowledge)
        if received["state"] != expected:
            raise ValueError(f"typed witness returned {received['state']} for {expected}")
        traces[expected] = {"input": facts, "received": received}
    return {"source_case": "12-17", "scope": "within the declared finite entity inventory", "packet": packet,
            "domains": domains, "worlds": traces, "semantic_acts": 1, "model_tokens": None,
            "bytes": len(codec.encode(packet)), "seconds": sum(call.slot_samples for call in score.calls()) / cat_voice.RATE,
            "wav_sha256": _sha(wav)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wordnet", type=Path, default=DEFAULT_DB)
    parser.add_argument("--sources", type=Path, default=BASE_INPUTS)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--review", type=Path, action="append", help="repeat for ordered, individually reviewed TSV shards")
    parser.add_argument("--gloss-revisions", type=Path, help="reviewed wording corrections to apply to the supplied shards")
    parser.add_argument("--previous-report", type=Path, default=PREVIOUS_REPORT, help="audit from the last admitted batch")
    parser.add_argument("--previous-noun-catalog", type=Path, help="noun catalog bound to the previous combined inventory")
    parser.add_argument("--previous-action-catalog", type=Path, help="action catalog bound to the previous combined inventory")
    parser.add_argument("--previous-action-report", type=Path, help="audit of the last combined inventory")
    parser.add_argument("--screen", type=int, help="generate this many candidates for review without adding to progress")
    args = parser.parse_args(argv)
    base_count = len(fixed_core_signs()) + len(generate_days())
    if args.screen is not None and not 0 < args.screen <= GATE_SIZE:
        parser.error(f"screen 1–{GATE_SIZE} candidates")
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    source_notices = notices(args.work, args.sources)
    existing_audit = audit_current()
    review_paths = args.review or DEFAULT_REVIEWS
    revision_path = args.gloss_revisions or (DEFAULT_GLOSS_REVISIONS if args.review is None else None)
    revisions = json.loads(revision_path.read_bytes()) if revision_path else []
    if not isinstance(revisions, list):
        raise ValueError("gloss revisions must be an ordered list")
    prior = json.loads(args.previous_report.read_bytes())
    prior_paths = (args.previous_action_report, args.previous_action_catalog, args.previous_noun_catalog)
    if not any(prior_paths) and args.review is None and args.previous_report == PREVIOUS_REPORT:
        prior_paths = (PREVIOUS_ACTION_REPORT, PREVIOUS_CATALOGS / "cat-actions.json", PREVIOUS_CATALOGS / "cat-nouns.json")
    previous_inventory = None
    if any(prior_paths) and args.screen is None:
        if not all(prior_paths):
            parser.error("resuming the combined inventory requires both previous catalogs and the previous action report")
        action_report, action_catalog, noun_catalog = prior_paths
        prior_base = base_count + len(prior["reviewed_senses"])
        action_keys, gates, _ = enrolled_actions(action_report, action_catalog, args.previous_report, noun_catalog,
                                                 prior_base, set(prior["volume"]["audited_gates"]))
        previous_inventory = (prior_base + len(action_keys), gates)
    with closing(wordnet.WordNet(args.wordnet)) as dictionary:
        catalog, glosses = reviewed(review_paths, args.wordnet, dictionary)
        glosses = revise_glosses(glosses, revisions, require_all=True)
        if args.screen is not None:
            proposals, filtered = collect(args.wordnet, dictionary, args.screen, catalog)
            rows = []
            with closing(sqlite3.connect(args.wordnet.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                for entry in proposals.entries:
                    definition, parent_definition = db.execute(
                        "select child.definition, parent.definition from concept child cross join concept parent "
                        "where child.id=? and parent.id=?", (entry.sense, entry.parent)
                    ).fetchone()
                    rows.append({"label": entry.label, "sense": entry.sense, "parent": entry.parent,
                                 "source_definition": definition, "parent_definition": parent_definition})
            _replace(args.work / "noun-candidates.json", _plain({"candidates": rows, "selection": filtered}))
            print(f"{len(rows)} candidates queued for sense review")
            return
        logic_bar = logic_progress(existing_audit)
        if logic_bar["pending_gates"]:
            raise ValueError("a logical audit gate must be closed before admitting nouns")
        gate = gate_plan(prior, base_count, catalog, glosses, revisions, previous_inventory=previous_inventory)
        data = _plain(catalog.to_json())
        fixed = args.work / "cat-nouns.json"
        if fixed.exists():
            previous = nouns.Nouns.from_json(json.loads(fixed.read_bytes())).entries
            if catalog.entries[:len(previous)] != previous:
                raise ValueError("the new batch would replace a previously fixed noun")
        new_audit = audit(catalog, glosses, dictionary, args.work)
    total = base_count + new_audit["distinct_keys"]
    passed = set(gate["carry_gates"])
    if gate["new_gate"] is not None:
        passed.add(gate["new_gate"])
    passed = {gate for gate in passed if total * 100 >= DICTIONARY_REFERENCE * gate}
    bar = progress(total, DICTIONARY_REFERENCE, passed)
    if bar["pending_gates"]:
        raise ValueError("an inventory checkpoint remains unaudited")
    record = {"version": __version__, "date": date.today().isoformat(), "model": "local AWLP reference engine",
              "seed": SEED, "command": ["python", "experiments/produce_cat_words.py", *(sys.argv[1:] if argv is None else argv)],
              "volume": bar, "base_count": base_count, "catalog_file": fixed.name,
              "catalog_sha256": sha256(data).hexdigest(), "source_notices": source_notices,
              "wordnet_index_sha256": _sha(args.wordnet), "review_sha256": [_sha(path) for path in review_paths],
              "reviewed_senses": glosses, "gate_plan": gate, "previous_report_sha256": _sha(args.previous_report),
              "excluded_examples": REJECTED_PILOT,
              "logic_quality_gate": logic_bar,
              "noun_audit": new_audit}
    if any(entry.label == "自行车" for entry in catalog.entries):
        record["typed_witness"] = witness_demo(catalog, args.work)
    if revision_path:
        record["gloss_revisions"] = revisions
        record["gloss_revisions_sha256"] = _sha(revision_path)
    _replace(fixed, data)
    _replace(args.out, _plain(record))
    print(f"Staged {len(catalog.entries)} verified noun senses")


if __name__ == "__main__":
    main()
