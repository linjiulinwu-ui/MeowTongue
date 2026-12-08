"""Admit reviewed action senses and verify binding, evidence and cat-sound round trips."""

import argparse
from contextlib import closing
import csv
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__, action_lexicon as actions, cat_script, cat_voice, codec, logic, noun_lexicon, open_language, wordnet
from experiments.inventory_checkpoint import TRANSLATION_FIELDS, audit_boundary, source_definition, validate_history
from experiments.language_progress import (
    DICTIONARY_REFERENCE, audit_current, fixed_core_signs, generate_days, logic_progress, progress, validate_catalog_audit,
)
from experiments.produce_cat_words import (
    BASE_INPUTS, DEFAULT_DB, GATE_SIZE, _answer, _plain, _replace, _sha, fixed_names, notices, revise_glosses,
)

WORK = ROOT / "runs/language-dev113"
REPORT = ROOT / "experiments/results/language-progress-dev113.json"
PREVIOUS_REPORT = ROOT / "experiments/results/language-progress-dev112.json"
REVIEWS = [ROOT / "data" / f"cat-actions-review-{batch}.tsv" for batch in
           ("dev66", "dev67", "home-dev67", "motion-dev67", "cooperation-dev67", "dev76", "dev77", "dev78",
            "translated-dev79", "mapped-dev79", "mapped-dev80", "translated-dev80",
            "translated-carry-dev81", "mapped-dev81", "translated-dev81",
            "mapped-dev82", "translated-dev82",
            "mapped-dev83", "translated-dev83",
            "mapped-dev84", "translated-dev84",
            "mapped-dev85", "translated-dev85", "translated-actions-dev88", "translated-actions-dev90", "translated-actions-dev92", "translated-actions-dev95", "translated-actions-dev97", "translated-actions-dev99", "translated-actions-dev101", "translated-actions-dev102", "translated-actions-dev107", "reviewed-actions-dev110")]
NOUN_REPORT = ROOT / "experiments/results/language-nouns-dev113.json"
NOUNS = ROOT / "runs/language-dev113/cat-nouns.json"
PREVIOUS_NOUN_REPORT = ROOT / "experiments/results/language-nouns-dev112.json"
PREVIOUS_NOUN_CATALOG = ROOT / "runs/language-dev112/cat-nouns.json"
_STATES = {"support": "true", "nothing_known": "unknown", "did_not_happen": "false",
           "conflict": "both", "other_event_roles": "unknown"}
_ROLES = {"agent": False, "agent,patient": True}
_REJECTIONS = {"慢跑": "对应词义是使骑乘对象以慢跑步态行进。", "卸载": "对应词义是把电脑数据传往周边设备。",
               "苏醒": "对应词义是出生或开始存在。", "奔跑": "与跑步映射到同一动作义项。",
               "磨碎": "与研磨映射到同一动作义项。", "擦除": "与此版数字删除同义。"}


def reviewed(paths: list[Path], dictionary: wordnet.WordNet, occupied: set[str]) -> tuple[actions.Actions, list[dict]]:
    rows = []
    accepted = []
    plain_fields = ["label", "sense", "roles", "gloss"]
    for path in paths:
        with path.open(encoding="utf-8", newline="") as source:
            reader = csv.DictReader(source, delimiter="\t")
            if reader.fieldnames not in (plain_fields, [*plain_fields, *TRANSLATION_FIELDS]):
                raise ValueError("action review requires label, sense, roles and gloss, with optional translation columns")
            for row in reader:
                if (None in row or row["roles"] not in _ROLES or not row["gloss"] or not row["gloss"].strip()
                        or row["label"] in occupied or row["label"] in _REJECTIONS):
                    raise ValueError(f"unreviewed or duplicate fixed action {row['label']!r}")
                entry = actions.Action(row["label"], row["sense"], _ROLES[row["roles"]])
                source_definition(row, "v", dictionary)
                accepted.append(entry)
                rows.append(row)
    if not accepted:
        raise ValueError("no reviewed action entries")
    return actions.Actions(accepted), rows


def _check(packet: dict, event: str) -> dict:
    carry = packet["fields"]["value"]["ask"][1:]
    happened, roles = carry[0], carry[2:]
    other_event = [*carry[:2], *[[part[0], *("另一次" if arg == event else arg for arg in part[1:])] for part in roles]]
    cases = {"support": carry, "nothing_known": [], "did_not_happen": [["not", happened], *carry[1:]],
             "conflict": [*carry, ["not", happened]], "other_event_roles": other_event}
    traced = {}
    for key, atoms in cases.items():
        facts = [{"id": f"e{i}", "literal": atom} for i, atom in enumerate(atoms)]
        proof = _answer(packet, logic.Language({"facts": facts}, lexicon=open_language.lexicon()))
        if proof["state"] != _STATES[key] or (key == "support" and set(proof["support"]) != {x["id"] for x in facts}):
            raise ValueError(f"action clause did not preserve the required evidence: {key}")
        traced[key] = {"facts": facts, "result": proof}
    return traced


def audit(inventory: actions.Actions, reviews: list[dict], folder: Path) -> dict:
    terms, samples = [], []
    count = len(inventory.entries)
    positions = {i * (count - 1) // 15 for i in range(16)}
    for i, action in enumerate(inventory.entries):
        event = "事件甲"
        packet = inventory.clause(action.label, event, "实施者甲", patient="对象甲" if action.patient_required else None,
                                  place="地点甲", at="2026-12-02T09:30:00+08:00", ident=i + 1)
        frame = codec.encode(packet)
        decoded = cat_script.decode(cat_script.encode(codec.decode(frame)))
        if codec.encode(decoded) != frame:
            raise ValueError(f"{action.label}: writing changed the action clause")
        if decoded["fields"]["value"]["ask"][2] != ["instance_of", event, action.sense]:
            raise ValueError(f"{action.label}: compile selected the wrong sense")
        traced = _check(decoded, event)
        terms.append({**asdict(action), "gloss": reviews[i]["gloss"], "packet_sha256": sha256(frame).hexdigest(),
                      "cases": {key: value["result"]["state"] for key, value in traced.items()}})
        if i in positions:
            wav = folder / f"action-{i + 1:03}.wav"
            score = cat_voice.compile_score(packet)
            score.write(wav)
            received = cat_voice.read(wav)
            if codec.encode(received) != frame or _check(received, event) != traced:
                raise ValueError(f"{action.label}: WAV changed the action or proof")
            samples.append({"label": action.label, "packet": received, "evidence": traced, "file": wav.name,
                            "sha256": _sha(wav), "canonical_packet_bytes": len(frame),
                            "seconds": sum(c.slot_samples for c in score.calls()) / cat_voice.RATE,
                            "semantic_acts": 1, "model_tokens": None})
    return {"terms": terms, "sampled_wav": samples, "expected_states": _STATES}


def previous_nouns(prior: dict, roster: noun_lexicon.Nouns, current: dict, report_sha: str,
                   old_report_path: Path, old_catalog_path: Path) -> tuple[int, set[int]]:
    """Recover the noun layer that was part of the previous aggregate count."""
    bound = (prior["noun_report_sha256"], prior["noun_catalog_sha256"])
    if bound == (report_sha, current["catalog_sha256"]):
        return current["volume"]["numerator"], set(current["volume"]["audited_gates"])
    old_bytes = old_report_path.read_bytes()
    old = json.loads(old_bytes)
    if bound != (sha256(old_bytes).hexdigest(), old["catalog_sha256"]):
        raise ValueError("the previous noun audit is not the one bound to the action inventory")
    previous, gates = validate_catalog_audit(old, old_catalog_path.read_bytes(), current["base_count"])
    length = len(previous.entries)
    expected = revise_glosses(old["reviewed_senses"], current.get("gloss_revisions", ()))
    if roster.entries[:length] != previous.entries or current["reviewed_senses"][:length] != expected:
        raise ValueError("the expanded noun inventory would replace an already fixed noun")
    return current["base_count"] + length, gates


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wordnet", type=Path, default=DEFAULT_DB)
    parser.add_argument("--sources", type=Path, default=BASE_INPUTS)
    parser.add_argument("--review", type=Path, action="append")
    parser.add_argument("--previous-report", type=Path, help="previous action audit when writing to a new directory")
    parser.add_argument("--noun-catalog", type=Path, default=NOUNS)
    parser.add_argument("--noun-report", type=Path, default=NOUN_REPORT)
    parser.add_argument("--previous-noun-report", type=Path, default=PREVIOUS_NOUN_REPORT,
                        help="noun audit referenced by the previous action report, if nouns were added")
    parser.add_argument("--previous-noun-catalog", type=Path, default=PREVIOUS_NOUN_CATALOG,
                        help="original noun catalog referenced by that audit")
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = args.review or REVIEWS
    predecessor = args.previous_report or (PREVIOUS_REPORT if args.review is None else None)
    pins = notices(args.work, args.sources)
    core = fixed_core_signs()
    core.extend(day["key"] for day in generate_days())
    base = len(core)
    noun_data = args.noun_catalog.read_bytes()
    noun_evidence = json.loads(args.noun_report.read_bytes())
    nouns, previous_gates = validate_catalog_audit(noun_evidence, noun_data, base)
    noun_report_sha = _sha(args.noun_report)
    noun_catalog_sha = sha256(noun_data).hexdigest()
    previous = base + len(nouns.entries)
    baseline = audit_current()
    logic_bar = logic_progress(baseline)
    if logic_bar["pending_gates"]:
        raise ValueError("a logical audit gate must be closed before admitting actions")
    with closing(wordnet.WordNet(args.wordnet)) as dictionary:
        inventory, reviews = reviewed(rows, dictionary, fixed_names() | {noun.label for noun in nouns.entries})
    target = args.work / "cat-actions.json"
    last_count = previous
    gates = set(previous_gates)
    checkpoints = {}
    prior_path = args.out if target.exists() else predecessor
    if prior_path is not None:
        prior = json.loads(prior_path.read_bytes())
        if target.exists():
            old_data = target.read_bytes()
            old = actions.Actions.from_json(json.loads(old_data))
        else:
            old = actions.Actions([actions.Action(row["label"], row["sense"], row["patient_required"])
                                   for row in prior["action_audit"]["terms"]])
            old_data = _plain(old.to_json())
        length = len(old.entries)
        if (inventory.entries[:length] != old.entries or reviews[:length] != prior["reviewed_senses"]
                or sha256(old_data).hexdigest() != prior["catalog_sha256"]):
            raise ValueError("the batch would change a fixed action gloss or an unaudited catalog")
        earlier_base, earlier_gates = previous_nouns(
            prior, nouns, noun_evidence, noun_report_sha, args.previous_noun_report, args.previous_noun_catalog
        )
        if prior["base_count"] != earlier_base:
            raise ValueError("the previous action audit does not match its bound noun count")
        last_count = earlier_base + length
        gates = set(prior["volume"]["audited_gates"])
        checked = progress(last_count, DICTIONARY_REFERENCE, gates)
        if (prior["volume"] != checked or checked["pending_gates"] or not earlier_gates <= gates
                or gates - set(checked["reached_gates"])):
            raise ValueError("the previous action audit does not verify its inventory gates")
        checkpoints = validate_history(prior, DICTIONARY_REFERENCE).copy()
    total = previous + len(inventory.entries)
    boundary = min(DICTIONARY_REFERENCE, (last_count // GATE_SIZE + 1) * GATE_SIZE)
    if total > boundary:
        raise ValueError(f"split the batch at the {boundary:,}-entry gate")
    traces = audit(inventory, reviews, args.work)
    contents = _plain(inventory.to_json())
    digest = sha256(contents).hexdigest()
    if last_count < boundary == total:
        gate = 100 * boundary // DICTIONARY_REFERENCE
        with closing(wordnet.WordNet(args.wordnet)) as dictionary:
            checkpoints[str(gate)] = audit_boundary(
                gate, DICTIONARY_REFERENCE, core, noun_evidence["reviewed_senses"], reviews,
                dictionary, {"nouns": noun_catalog_sha, "actions": digest}, args.work / f"checkpoint-{gate}.wav"
            )
        gates.add(gate)
    bar = progress(total, DICTIONARY_REFERENCE, gates)
    if bar["pending_gates"]:
        raise ValueError("inventory gate not verified")
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None, "model": "local AWLP reference engine",
              "command": ["python", "experiments/produce_cat_actions.py", *(sys.argv[1:] if argv is None else argv)],
              "base_count": previous, "noun_report_sha256": noun_report_sha,
              "noun_catalog_sha256": noun_catalog_sha, "catalog_sha256": digest,
              "predecessor_sha256": _sha(predecessor) if predecessor else None,
              "review_sha256": [_sha(path) for path in rows], "reviewed_senses": reviews, "source_notices": pins,
              "wordnet_index_sha256": _sha(args.wordnet), "excluded_examples": _REJECTIONS,
              "action_audit": traces, "volume": bar, "logic_quality_gate": logic_bar,
              "checkpoint_audits": checkpoints}
    validate_history(report, DICTIONARY_REFERENCE)
    _replace(target, contents)
    _replace(args.out, _plain(report))
    print(f"{total}/{DICTIONARY_REFERENCE} = {bar['percent']:.3f}%")


if __name__ == "__main__":
    main()
