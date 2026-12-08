"""Audit the complete lexical inventory at each exact volume threshold."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, cat_voice, codec, condition_language, logic, open_language
from awlp.wordnet import WordNet


HELD_NOUN_SENSES = {
    "oewn-02851761-n": "the source classifies a blade as the entire rotating mechanism",
    "oewn-03022366-n": "the source parent requires a transparent cover and the current fixed lantern reading is narrower",
    "oewn-03260025-n": "the source classifies a food lift as a lift for carrying people",
    "oewn-03313242-n": "the reviewed sewing-needle name constrains a generic small hole or loop",
    "oewn-03594700-n": "the source parent requires driven or generating electrical equipment for a passive connector",
    "oewn-03621196-n": "the fixed Chinese parent denotes a liquid bucket and cannot justify the ore-hoisting meaning",
    "oewn-03706974-n": "the source classifies a collection of machines as an individual machine",
    "oewn-06627082-n": "the source classifies a continuous screen sequence as a single photograph",
}

TRANSLATION_FIELDS = ["source_lemma", "source_definition", "source_parent", "source_parent_definition", "contrast"]


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _duplicates(values: list[str]) -> list[str]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def source_definition(row: dict, kind: str, dictionary: WordNet) -> str:
    """Recover the pinned meaning and check a reviewed distinction when supplied."""
    label, sense = row["label"], row["sense"]
    if kind == "n" and sense in HELD_NOUN_SENSES:
        raise ValueError(f"{label}: source sense held because {HELD_NOUN_SENSES[sense]}")
    if "source_lemma" in row:
        return _translated_definition(row, kind, dictionary)
    source = row.get("source_label", label)
    if not isinstance(source, str) or not _norm(source):
        raise ValueError(f"{label}: expected a source spelling")
    candidates = dictionary.lookup(source, language="cmn-Hans")
    if "source_label" in row:
        alternatives = row.get("source_alternatives")
        contrast = row.get("contrast")
        # A one-character headword needs a longer catalog label even with a single source sense.
        short_headword = len(_norm(source)) == 1
        if ((not short_headword and (kind != "n" or len(candidates) < 2))
                or _norm(source) == _norm(label)
                or alternatives != [item["id"] for item in candidates]
                or not isinstance(contrast, str) or not contrast.strip()):
            raise ValueError(f"{label}: qualification needs a distinct name, pinned alternatives and a reviewed contrast")
        aliases = dictionary.lookup(label, language="cmn-Hans")
        if aliases and [item["id"] for item in aliases] != [sense]:
            raise ValueError(f"{label}: qualified name already has a different or ambiguous source meaning")
    elif kind == "n" and [item["id"] for item in candidates] != [sense]:
        raise ValueError(f"{label}: reviewed sense mapping changed")
    matching = [entry for entry in candidates if entry["id"] == sense and entry["part_of_speech"] == kind]
    if len(matching) != 1 or not _norm(matching[0]["definition"]):
        raise ValueError(f"checkpoint source definition missing for {label}")
    return matching[0]["definition"]


def _translated_definition(row: dict, kind: str, dictionary: WordNet) -> str:
    label, sense = row["label"], row["sense"]
    if (set(TRANSLATION_FIELDS) - row.keys() or "source_label" in row
            or any(not isinstance(row[key], str) for key in TRANSLATION_FIELDS)
            or any(not row[key].strip() for key in ("source_lemma", "source_definition", "contrast"))
            or _norm(row["contrast"]) == _norm(row["gloss"])):
        raise ValueError(f"{label}: translation requires a pinned source, reviewed Chinese meaning and a contrast")
    lemma, definition, parent, parent_definition = (row[key] for key in TRANSLATION_FIELDS[:-1])
    wanted = {"id": sense, "part_of_speech": kind, "definition": definition}
    if wanted not in dictionary.lookup(lemma) or lemma not in dictionary.labels(sense):
        raise ValueError(f"{label}: translation lemma or definition differs from its pinned source sense")
    if dictionary.labels(sense, language="cmn-Hans") or dictionary.lookup(label, language="cmn-Hans"):
        raise ValueError(f"{label}: the translated entry already has an existing Chinese mapping or label")
    parents = dictionary.direct_parents(sense)
    if (parent and parents.get(parent) != parent_definition) or (not parent and (parents or parent_definition or kind == "n")):
        raise ValueError(f"{label}: translation parent does not match a direct pinned parent")
    return definition


def _logic_cases() -> list[dict]:
    scope = {"items": ["甲", "乙"]}
    checked = ["available", "甲"]
    ready = ["ready", "甲", "出库"]
    negative = ["not", ready]
    condition = condition_language.counterexample_question(
        {"if": ["available", "?item"], "then": ["ready", "?item", "出库"], "bind": {"?item": "items"}},
        scope, mode="any"
    )
    exact = {"act": "ask", "ask": ["count.exactly", 1, {"?item": "items"}, ["available", "?item"]]}
    other_unavailable = ["not", ["available", "乙"]]
    fixtures = (
        ("same-item required", condition, [checked, ["not", ["ready", "乙", "出库"]]], "unknown"),
        ("missing outcome", condition, [checked], "unknown"),
        ("explicit counterexample", condition, [checked, negative], "true"),
        ("conflicting outcome", condition, [checked, ready, negative, other_unavailable], "both"),
        ("complete negative check", condition, [checked, ready, other_unavailable], "false"),
        ("missing count member", exact, [checked], "unknown"),
        ("explicit nonmember", exact, [checked, other_unavailable], "true"),
    )
    cases = []
    for ident, (name, body, literals, expected) in enumerate(fixtures, 72):
        packet = open_language.packet(body, ident, domains=scope)
        frame = codec.encode(packet)
        restored = cat_script.decode(cat_script.encode(codec.decode(frame)))
        if codec.encode(restored) != frame:
            raise ValueError(f"checkpoint writing changed the {name} question")
        facts = [{"id": f"fact:{index}", "literal": literal} for index, literal in enumerate(literals)]
        knowledge = {"domains": scope, "facts": facts}
        received = open_language.answer(restored, logic.Language(knowledge, lexicon=open_language.lexicon()))
        if received["kind"] != "ack" or received["fields"]["state"] != expected:
            raise ValueError(f"checkpoint logic failed: {name}")
        cases.append({"name": name, "expected": expected, "received": received["fields"]["value"],
                      "input": knowledge, "query": restored, "canonical_packet_bytes": len(frame),
                      "semantic_acts": 1, "model_tokens": None})
    return cases


def review_inventory(core: list[str], noun_reviews: list[dict], action_reviews: list[dict], dictionary: WordNet) -> dict:
    """Check normalized entries, source senses, and executable logic cases."""
    groups = [("n", noun_reviews), ("v", action_reviews)]
    reviews = noun_reviews + action_reviews
    counts = {"core": len(core), "nouns": len(noun_reviews), "actions": len(action_reviews)}
    checks = [
        ("canonical labels", [_norm(label) for label in core] + [_norm(row["label"]) for row in reviews]),
        ("source sense IDs", [row["sense"] for row in reviews]),
        ("reviewed definitions", [_norm(row["gloss"]) for row in reviews]),
    ]
    for kind, items in groups:
        definitions = [_norm(source_definition(row, kind, dictionary)) for row in items]
        checks.append((f"source definitions ({kind})", definitions))
    for name, values in checks:
        duplicates = _duplicates(values)
        if duplicates:
            raise ValueError(f"inventory checkpoint has duplicate {name}: {duplicates[:8]}")
    return {"entry_count": sum(counts.values()), "scope_counts": counts,
            "deduplication": {name: len(values) for name, values in checks}, "logic_cases": _logic_cases()}


def replay_voice(cases: list[dict], wav: Path) -> dict:
    """Re-evaluate one conflicting-evidence question recovered from recorded calls."""
    case = next(item for item in cases if item["name"] == "conflicting outcome")
    packet = case["query"]
    score = cat_voice.compile_score(packet)
    score.write(wav)
    heard = cat_voice.read(wav)
    if heard != packet:
        raise ValueError("checkpoint WAV changed the conflict query")
    world = logic.Language(case["input"], lexicon=open_language.lexicon())
    reply = open_language.answer(heard, world)
    if reply["kind"] != "ack" or reply["fields"]["value"] != case["received"]:
        raise ValueError("checkpoint WAV changed the conflict evidence")
    return {"file": wav.name, "wav_sha256": sha256(wav.read_bytes()).hexdigest(),
            "case": case["name"], "received": reply["fields"]["value"],
            "canonical_packet_bytes": len(codec.encode(packet)), "semantic_acts": 1, "model_tokens": None,
            "original_speed_seconds": sum(call.slot_samples for call in score.calls()) / cat_voice.RATE}


def audit_boundary(gate: int, denominator: int, core: list[str], noun_reviews: list[dict],
                   action_reviews: list[dict], dictionary: WordNet, catalog_hashes: dict, wav: Path) -> dict:
    """Record a successful inventory review at an exact volume threshold."""
    if (len(core) + len(noun_reviews) + len(action_reviews)) * 100 != gate * denominator:
        raise ValueError("inventory checkpoint must audit the exact threshold")
    result = review_inventory(core, noun_reviews, action_reviews, dictionary)
    return {"format": "awlp.volume-checkpoint/1", "percent": gate, "catalog_hashes": catalog_hashes,
            **result, "voice": replay_voice(result["logic_cases"], wav)}


def validate_history(source: dict, denominator: int) -> dict[str, dict]:
    """Verify all carried checkpoints and the catalog binding at an exact threshold."""
    volume = source["volume"]
    gates = volume["audited_gates"]
    audits = source.get("checkpoint_audits", {})
    if not isinstance(audits, dict) or set(audits) != {str(gate) for gate in gates}:
        raise ValueError("completed volume checkpoints require matching audit records")
    logic_cases = _logic_cases() if audits else []
    for gate in gates:
        record = audits[str(gate)]
        if not isinstance(record, dict):
            raise ValueError(f"invalid volume checkpoint record for {gate}%")
        counts = record.get("scope_counts")
        hashes = record.get("catalog_hashes")
        expected_count = denominator * gate // 100
        if (record.get("format") != "awlp.volume-checkpoint/1" or record.get("percent") != gate
                or record.get("entry_count") != expected_count or not isinstance(counts, dict)
                or counts.keys() != {"core", "nouns", "actions"}
                or any(type(n) is not int or n < 0 for n in counts.values()) or sum(counts.values()) != expected_count
                or not isinstance(hashes, dict) or hashes.keys() != {"nouns", "actions"}
                or any(not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes.values())
                or record.get("logic_cases") != logic_cases):
            raise ValueError(f"invalid volume checkpoint record for {gate}%")
        if record.get("deduplication") != {
            "canonical labels": expected_count, "source sense IDs": counts["nouns"] + counts["actions"],
            "reviewed definitions": counts["nouns"] + counts["actions"],
            "source definitions (n)": counts["nouns"], "source definitions (v)": counts["actions"],
        }:
            raise ValueError(f"volume checkpoint did not audit the whole {gate}% inventory")
        voice = record.get("voice")
        conflict = next(item for item in logic_cases if item["name"] == "conflicting outcome")
        if (not isinstance(voice, dict) or voice.get("case") != conflict["name"]
                or voice.get("received") != conflict["received"]
                or voice.get("canonical_packet_bytes") != conflict["canonical_packet_bytes"]
                or not isinstance(voice.get("wav_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", voice["wav_sha256"])
                or type(voice.get("original_speed_seconds")) not in (int, float)
                or not 0 < voice["original_speed_seconds"] < float("inf")):
            raise ValueError(f"volume checkpoint lacks a verified recorded-call result for {gate}%")
        if counts["core"] + counts["nouns"] > source["base_count"] or counts["actions"] > len(source["reviewed_senses"]):
            raise ValueError(f"volume checkpoint exceeds the current catalog coverage at {gate}%")
        if volume["numerator"] == expected_count:
            if hashes != {"nouns": source["noun_catalog_sha256"], "actions": source["catalog_sha256"]}:
                raise ValueError(f"volume checkpoint catalog hashes changed at {gate}%")
    return audits


def main() -> None:
    """Run the volume review in preview mode without granting a checkpoint."""
    from experiments.language_progress import enrolled, enrolled_actions, fixed_core_signs, generate_days

    parser = argparse.ArgumentParser(description=main.__doc__)
    for option in ("wordnet", "noun-report", "noun-catalog", "action-report", "action-catalog", "out"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--wav", type=Path, help="replay the conflicting-evidence test over a recorded-call WAV")
    args = parser.parse_args()
    inputs = (args.wordnet, args.noun_report, args.noun_catalog, args.action_report, args.action_catalog)
    read_paths = {path.resolve() for path in inputs}
    outputs = [args.out.resolve()] + ([args.wav.resolve()] if args.wav else [])
    if len(set(outputs)) != len(outputs) or read_paths.intersection(outputs):
        parser.error("the preview output must be separate from its source files")
    core = fixed_core_signs()
    core.extend(day["key"] for day in generate_days())
    noun_keys, previous = enrolled(args.noun_report, args.noun_catalog, len(core))
    enrolled_actions(args.action_report, args.action_catalog, args.noun_report, args.noun_catalog,
                     len(core) + len(noun_keys), previous)
    nouns, actions = (json.loads(path.read_bytes()) for path in (args.noun_report, args.action_report))
    with closing(WordNet(args.wordnet)) as dictionary:
        result = review_inventory(core, nouns["reviewed_senses"], actions["reviewed_senses"], dictionary)
    output = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "kind": "volume-checkpoint-preview",
              "command": ["python", "experiments/inventory_checkpoint.py", *sys.argv[1:]],
              "catalog_hashes": {"nouns": nouns["catalog_sha256"], "actions": actions["catalog_sha256"]}, **result}
    if args.wav:
        args.wav.parent.mkdir(parents=True, exist_ok=True)
        output["voice"] = replay_voice(result["logic_cases"], args.wav)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Checked {result['entry_count']} entries in checkpoint preview.")


if __name__ == "__main__":
    main()
