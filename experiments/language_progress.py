"""Build AWLP's fixed-entry progress bar and audit the quality of generated entries."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__, action_lexicon, cat_script, cat_voice, codec, logic, noun_lexicon, open_language, time_language as cal, time_order
from experiments.inventory_checkpoint import validate_history
from experiments.coverage_dev77 import repaired_baseline, reviewed_cases
from experiments.coverage_dev78 import reviewed_facilities
from experiments.coverage_dev79 import reviewed_causes
from experiments.coverage_dev80 import reviewed_conditionals
from experiments.coverage_dev81 import reviewed_scoped_conditions
from experiments.coverage_dev82 import reviewed_event_conditions
from experiments.coverage_dev83 import reviewed_inventory_counts
from experiments.survey_inventory import reviewed_surveys
from experiments.definition_cases import reviewed_definitions
from experiments.question_cases import reviewed_questions
from experiments.question_checkpoint import third_checkpoint
from experiments.time_questions import reviewed_time_questions
from experiments.attitude_cases import reviewed_attitudes
from experiments.reason_cases import reviewed_reasons
from experiments.reason_checkpoint import fourth_checkpoint
from experiments.procedure_cases import reviewed_procedures
from experiments.commitment_cases import reviewed_commitments
from experiments.commitment_checkpoint import fifth_checkpoint
from experiments.polarity_cases import reviewed_polarity
from experiments.event_order_cases import reviewed_event_order
from experiments.polarity_checkpoint import sixth_checkpoint
from experiments.anchored_cause_cases import reviewed_anchored_causes
from experiments.measured_readings import reviewed_measurements
from experiments.scoped_evidence_checkpoint import seventh_checkpoint
from experiments.scoped_word_cases import reviewed_scoped_words
from experiments.operational_cases import reviewed_operational_cases
from experiments.operational_checkpoint import eighth_checkpoint
from experiments.contextual_cases import reviewed_contexts
from experiments.contextual_checkpoint import ninth_checkpoint
from experiments.scenario_cases import IDS as SCENARIO_IDS, reviewed_scenarios
from experiments.scenario_checkpoint import verify_scenario_exchanges
from experiments.final_context_cases import reviewed_final_contexts
from experiments.final_policy_cases import reviewed_final_policies
from experiments.final_logic_checkpoint import tenth_checkpoint
from experiments.logic_checkpoint import second_checkpoint

CORPUS_HASH = "894b49179e04033348b25b33c14fb091b3e8024f365bef9da3eb0a8a3e50909c"
BASELINE_HASH = "3bac203f6c249c75e1b22b27c8adc5893c8d5643ce8e0f79eac1b51a96896d25"
DICTIONARY_REFERENCE = 69_000
WITNESS_GAPS = {"03-17": "药房", "10-17": "仓库", "12-17": "自行车"}
DEMO_REFERENCE = "2026-12-02T22:30:00+08:00"


def _json(path: Path, content: object) -> None:
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def progress(numerator: int, denominator: int, audited: set[int]) -> dict:
    """Check all reached checkpoints with integer arithmetic, without rounding into a gate."""
    if not 0 <= numerator <= denominator or denominator <= 0:
        raise ValueError("invalid progress counts")
    reached = [value for value in range(10, 101, 10) if numerator * 100 >= denominator * value]
    return {"numerator": numerator, "denominator": denominator,
            "percent": round(100 * numerator / denominator, 6), "reached_gates": reached,
            "audited_gates": sorted(audited), "pending_gates": [value for value in reached if value not in audited]}


def logic_progress(audit: dict) -> dict:
    gates = {audit["audited_gate"]}
    if audit["counted"] >= 48:
        gates.add(second_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 72:
        gates.add(third_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 96:
        gates.add(fourth_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 120:
        gates.add(fifth_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 144:
        gates.add(sixth_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 168:
        gates.add(seventh_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 192:
        gates.add(eighth_checkpoint(audit)["audited_gate"])
    if audit["counted"] >= 216:
        gates.add(ninth_checkpoint(audit)["audited_gate"])
    if any(row["id"] in SCENARIO_IDS for row in audit["requalified"]):
        verify_scenario_exchanges(audit)
    if audit["counted"] >= 240:
        gates.add(tenth_checkpoint(audit)["audited_gate"])
    return progress(audit["counted"], 240, gates)


def fixed_core_signs() -> list[str]:
    """Return the vocabulary baseline, excluding new glyphs for grammatical structure."""
    return [sign.key for sign in cat_script.signs()
            if sign.kind in {"relation", "word"} and sign.group != cat_script.GRAMMAR_EXTENSION]


def _received(body: dict, facts: list[dict], domains: dict | None = None) -> dict:
    domains = {} if domains is None else domains
    message = open_language.packet(body, 41, domains=domains)
    packet = cat_script.decode(cat_script.encode(codec.decode(codec.encode(message))))
    knowledge = logic.Language({"facts": facts, "domains": domains}, lexicon=open_language.lexicon())
    received = open_language.answer(packet, knowledge)
    if received["kind"] != "ack":
        raise ValueError("receiver rejected a progress audit fixture")
    return received["fields"]


def audit_baseline() -> dict:
    corpus_path = ROOT / "data/coverage/corpus.jsonl"
    source = corpus_path.read_bytes()
    if sha256(source).hexdigest() != CORPUS_HASH:
        raise ValueError("the frozen logic denominator changed")
    originals = [json.loads(line) for line in source.splitlines()]
    if len(originals) != 240 or any(len({row[key] for row in originals}) != len(originals) for key in ("id", "text")):
        raise ValueError("the fixed corpus contains a duplicate ID or sentence")
    archive = json.loads((ROOT / "experiments/results/coverage-dev60.json").read_bytes())
    canonical = json.dumps(archive, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != BASELINE_HASH or archive["lexicon_fingerprint"] != open_language.lexicon().fingerprint:
        raise ValueError("coverage baseline requires requalification")
    exact = []
    for source_row, row in zip(originals, archive["annotations"], strict=True):
        if any(row[key] != value for key, value in source_row.items()):
            raise ValueError("coverage archive does not match the frozen inputs")
        if row["classification"] != "精确":
            continue
        act = row["utterance"]
        receipt = _received(act, [])
        if receipt["state"] != row["validation"]["receipt"]:
            raise ValueError(f"{row['id']} changed its receipt")
        formula = next(body for tag, body in act.items() if tag != "act")
        exercised = []
        for trial in row["validation"]["evidence_trials"]:
            result = _received({"act": "ask", "ask": formula}, trial["facts"])["value"]
            if result["state"] != trial["expected"]:
                raise ValueError(f"{row['id']} changed its logic result")
            exercised.append({"expected": trial["expected"], "received": result})
        exact.append({"id": row["id"], "text": row["text"], "utterance": act, "formula": formula, "trials": exercised})

    excluded = []
    for row in exact:
        if row["id"] not in WITNESS_GAPS:
            continue
        relation, owner, witness = row["formula"]
        cls = WITNESS_GAPS[row["id"]]
        domain = {"witnesses": [witness]}
        facts = [{"id": "linked", "literal": row["formula"]},
                 {"id": "wrong-kind", "literal": ["not", ["instance_of", witness, cls]]}]
        intended = ["exists", {"?w": "witnesses"}, ["and", [relation, owner, "?w"], ["instance_of", "?w", cls]]]
        old = _received({"act": "ask", "ask": row["formula"]}, facts)["value"]
        gold = _received({"act": "ask", "ask": intended}, facts, domain)["value"]
        if (old["state"], gold["state"]) != ("true", "false"):
            raise ValueError("an audit exclusion no longer has its documented counterexample")
        excluded.append({"id": row["id"], "text": row["text"], "old_formula": row["formula"], "intended": intended,
                         "witness_domain": domain, "facts": facts, "old": old, "intended_result": gold})
    if len(exact) != 40 or len(excluded) != len(WITNESS_GAPS):
        raise ValueError("the known baseline audit scope changed")
    return {"audited_gate": 10, "initial_exact": len(exact), "counted": len(exact) - len(excluded),
            "examined": exact, "removed_from_accuracy_count": excluded,
            "frozen_corpus_sha256": CORPUS_HASH, "canonical_archive_sha256": BASELINE_HASH,
            "scope": "fixed task corpus; executable positive and negative replay; selective semantic counterexamples"}


def _chopping_request() -> dict:
    """Recover the recipient, action sense, and target in the frozen request."""
    corpus = (ROOT / "data/coverage/corpus.jsonl").read_bytes()
    source = next(row for line in corpus.splitlines() if (row := json.loads(line))["id"] == "07-08")
    if source["text"] != "请把葱切碎。":
        raise ValueError("the frozen chopping request changed")
    event = "切碎葱的任务事件"
    occurred = ["happens", event]
    chopped = ["instance_of", event, "oewn-01563365-v"]
    participant = ["agent_of", "受话方", event]
    patient = ["patient_of", "葱", event]
    goal = ["and", occurred, chopped, participant, patient]
    request = {"act": "request", "goal": goal}
    worlds = {
        "requested-action-completed": ([occurred, chopped, participant, patient], "true"),
        "wrong-patient": ([occurred, chopped, participant, ["patient_of", "蒜", event], ["not", patient]], "false"),
        "different-actor": ([occurred, chopped, patient, ["agent_of", "旁人", event], ["not", participant]], "false"),
        "coarse-cut": ([occurred, ["not", chopped], participant, patient], "false"),
        "chopped-different-event": ([occurred, ["instance_of", "另一次切碎", chopped[2]], participant, patient], "unknown"),
        "conflicting-cut-detail": ([occurred, chopped, ["not", chopped], participant, patient], "both"),
        "no-execution-recorded": ([], "unknown"),
    }
    trials = {}
    for name, (atoms, expected) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        reply = _received({"act": "ask", "ask": goal}, facts)["value"]
        receipt = _received(request, facts)
        if reply["state"] != expected or receipt["state"] != "received" or receipt["value"] != {"act": "request"}:
            raise ValueError(f"the repaired frozen request failed in {name}")
        trials[name] = {"facts": facts, "expected": expected, "received": reply, "receipt": receipt}
    return {"id": source["id"], "text": source["text"], "request": request, "reading": "mince the context's scallion",
            "role_binding": {"受话方": "request recipient"}, "trials": trials}


def _exact_duration() -> dict:
    """Replay the frozen three-minute clause as a statement about actual events."""
    corpus = (ROOT / "data/coverage/corpus.jsonl").read_bytes()
    source = next(row for line in corpus.splitlines() if (row := json.loads(line))["id"] == "06-05")
    if source["text"] != "读数在加热结束三分钟后取得。":
        raise ValueError("the frozen three-minute statement changed")
    heat, read = "同次加热", "本次取得读数"
    claim = time_order.offset(heat, read, 180)
    query = time_order.offset(heat, read, 180, ask=True)
    ended = ["ends_at", heat, 1000]
    exact = ["occurs_at", read, 1180]
    worlds = {
        "at-three-minutes": ([ended, exact], "true"),
        "one-second-early": ([ended, ["occurs_at", read, 1179]], "unknown"),
        "one-second-late": ([ended, ["occurs_at", read, 1181]], "unknown"),
        "planned-only": ([["scheduled_for", heat, 1000], ["scheduled_for", read, 1180]], "unknown"),
        "another-reading": ([ended, ["occurs_at", "其它读数", 1180]], "unknown"),
        "another-heating": ([["ends_at", "其它加热", 1000], exact], "unknown"),
        "position-of-end-required": ([["starts_at", heat, 1000], exact], "unknown"),
        "time-conflict-with-support": ([ended, exact, ["not", exact], ["occurs_at", read, 1181]], "true"),
    }
    trials = {}
    for name, (atoms, expected) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        evidence = _received(query, facts)["value"]
        receipt = _received(claim, facts)
        if evidence["state"] != expected or receipt["state"] != "received" or receipt["value"] != {"act": "assert"}:
            raise ValueError(f"the repaired frozen time statement failed in {name}")
        trials[name] = {"facts": facts, "expected": expected, "received": evidence, "receipt": receipt}
    return {"id": source["id"], "text": source["text"], "claim": claim, "question": query,
            "agreement": {"earlier": heat, "later": read, "unit": "second", "offset": 180},
            "reading": "the specified actual reading occurred exactly 180 seconds after the specified actual end",
            "trials": trials}


def audit_current() -> dict:
    """Requalify frozen statements and requests with their original speech acts."""
    baseline = audit_baseline()
    source = next(row for row in baseline["removed_from_accuracy_count"] if row["id"] == "12-17")
    if source["text"] != "小周有一辆自行车。" or source["old_formula"][:2] != ["owns", "小周"]:
        raise ValueError("the reviewed reading of the bicycle statement changed")
    bicycle = "oewn-02837983-n"
    linked = ["owns", "小周", "脚踏车乙"]
    typed = ["instance_of", "脚踏车乙", bicycle]
    toy = ["owns", "小周", "玩具甲"]
    different_type = ["instance_of", "别人的车", bicycle]
    formula = [logic.OPEN_EXISTS, "?w", ["owns", "小周", "?w"], ["instance_of", "?w", bicycle]]
    claim = {"act": "assert", "claim": formula}
    # The only declared members are known nonwitnesses. The open statement does not depend on this roster.
    domains = {"objects": ["校登记旧车", "玩具甲"]}
    worlds = {
        "absent-evidence": ([], "unknown"),
        "split-roles": ([toy, different_type], "unknown"),
        "all-known-ruled-out": ([toy, ["not", ["instance_of", "玩具甲", bicycle]],
                                 ["not", ["owns", "小周", "校登记旧车"]]], "unknown"),
        "actual-witness-outside-roster": ([linked, typed], "true"),
        "positive-witness-with-local-conflict": ([linked, typed, ["not", typed]], "true"),
    }
    trials = {}
    for name, (atoms, wanted) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        got = _received({"act": "ask", "ask": formula}, facts, domains)["value"]
        receipt = _received(claim, facts, domains)
        if got["state"] != wanted or receipt["state"] != "received" or receipt["value"] != {"act": "assert"}:
            raise ValueError(f"the repaired frozen statement failed in {name}")
        trials[name] = {"facts": facts, "expected": wanted, "received": got, "receipt": receipt}
    repairs = [{"id": source["id"], "text": source["text"], "claim": claim,
                "reading": "the established ownership reading, with at least one bicycle",
                "known_nonexhaustive_domain": domains, "trials": trials}, _chopping_request(), _exact_duration()]
    corpus = {row["id"]: row for line in (ROOT / "data/coverage/corpus.jsonl").read_bytes().splitlines()
              if (row := json.loads(line))}
    repairs.extend(reviewed_cases(corpus, _received))
    repairs.extend(reviewed_facilities(corpus, _received))
    repairs.extend(reviewed_causes(corpus, _received))
    repairs.extend(reviewed_conditionals(corpus, _received))
    repairs.extend(reviewed_scoped_conditions(corpus, _received))
    repairs.extend(reviewed_event_conditions(corpus, _received))
    repairs.extend(reviewed_inventory_counts(corpus, _received))
    repairs.extend(reviewed_surveys(corpus, _received))
    repairs.extend(reviewed_definitions(corpus, _received))
    repairs.extend(reviewed_questions(corpus, _received))
    repairs.extend(reviewed_time_questions(corpus, _received))
    repairs.extend(reviewed_attitudes(corpus, _received))
    repairs.extend(reviewed_reasons(corpus, _received))
    repairs.extend(reviewed_procedures(corpus, _received))
    repairs.extend(reviewed_commitments(corpus, _received))
    repairs.extend(reviewed_polarity(corpus, _received))
    repairs.extend(reviewed_event_order(corpus, _received))
    repairs.extend(reviewed_measurements(corpus, _received))
    repairs.extend(reviewed_anchored_causes(corpus, _received))
    repairs.extend(reviewed_scoped_words(corpus, _received))
    repairs.extend(reviewed_operational_cases(corpus, _received))
    repairs.extend(reviewed_contexts(corpus, _received))
    repairs.extend(reviewed_scenarios(corpus, _received))
    repairs.extend(reviewed_final_policies(corpus, _received))
    repairs.extend(reviewed_final_contexts(corpus, _received))
    if len({row["id"] for row in repairs}) != len(repairs):
        raise ValueError("the frozen requalification set contains duplicate IDs")
    removed = {row["id"] for row in baseline["removed_from_accuracy_count"]}
    active = {row["id"]: row for row in baseline["examined"] if row["id"] not in removed}
    corrections = repaired_baseline(corpus, active, _received)
    return {**baseline, "counted": baseline["counted"] + len(repairs), "requalified": repairs,
            "baseline_replacements": corrections}


def generate_days() -> list[dict]:
    """Generate reviewed vocabulary from named templates with distinct executable meanings."""
    window_tests = ("2026-01-01T00:15:00+08:00", "2028-02-28T23:50:00-05:30")
    gold = (("2025-12-30", "2025-12-31", "2026-01-01", "2026-01-02", "2026-01-03"),
            ("2028-02-26", "2028-02-27", "2028-02-28", "2028-02-29", "2028-03-01"))
    seen = set()
    entries = []
    for word, offset in cal.DAY_WORDS.items():
        key = ("civil-day-offset", offset)
        if key in seen:
            raise ValueError("a duplicate day template was generated")
        windows = []
        for reference, dates in zip(window_tests, gold, strict=True):
            suffix = reference[-6:]
            expected_start = cal.instant(dates[offset + 2] + "T00:00:00" + suffix)
            start, stop = cal.day_window(reference, word)
            if stop - start != 86_400 or start != expected_start:
                raise ValueError(f"wrong calendar interpretation for {word}")
            windows.append({"reference": reference, "start_inclusive": start, "stop_exclusive": stop})
        entries.append({"key": word, "meaning": {"operator": key[0], "days_from_reference": offset},
                        "entrypoint": "awlp-time --day", "verified_windows": windows})
        seen.add(key)
    return entries


def demo(folder: Path) -> dict:
    options = ["2026-12-03T00:00:00+08:00", "2026-12-02T16:00:00Z", "2026-12-03T09:00:00+08:00",
               "2026-12-03T20:00:00+08:00", "2026-12-04T00:00:00+08:00"]
    body, domains = cal.relative_query("集合", reference=DEMO_REFERENCE, day="明天", candidates=options)
    source = cat_voice.frame(body, ident=41, domains=domains)
    wav = folder / "tomorrow.wav"
    score = cat_voice.compile_score(source)
    score.write(wav)
    restored = cat_voice.read(wav)
    if codec.encode(source) != codec.encode(restored):
        raise ValueError("calendar audio did not recover the same query")
    morning = cal.instant(options[2])
    local = {"domains": domains, "facts": [{"id": "agenda-9am", "literal": ["scheduled_for", "集合", morning]}]}
    reply = open_language.answer(restored, logic.Language(local, lexicon=open_language.lexicon()))
    rows = reply["fields"]["value"]["rows"]
    if [(row["bind"][cal.TIME_VAR], row["state"]) for row in rows] != [
            (cal.instant(options[0]), "unknown"), (morning, "true"), (cal.instant(options[3]), "unknown")]:
        raise ValueError("agenda answer changed a candidate or guessed absent evidence")
    return {"source_case": "01-12", "classification": "conditional fixture, not promoted in the frozen corpus",
            "reference": DEMO_REFERENCE, "candidate_instants": options, "normalized_domain": domains,
            "body": body, "codec_packet_bytes": len(codec.encode(source)), "glyphs": cat_script.encode(body),
            "decoded_packet": restored, "received_rows": rows, "seconds": sum(x.slot_samples for x in score.calls()) / cat_voice.RATE,
            "wav_sha256": sha256(wav.read_bytes()).hexdigest(), "model_tokens": None}


def validate_catalog_audit(source: dict, data: bytes, base_count: int) -> tuple[noun_lexicon.Nouns, set[int]]:
    """Validate the roster against an audit, including its exact digest and gate count."""
    fixed = noun_lexicon.Nouns.from_json(json.loads(data))
    audit = source["noun_audit"]["terms"]
    reviewed = source["reviewed_senses"]
    if (source["catalog_sha256"] != sha256(data).hexdigest() or source["base_count"] != base_count
            or len(audit) != len(fixed.entries) or len(reviewed) != len(fixed.entries)):
        raise ValueError("noun catalog and audit do not match")
    states = ["true", "unknown", "unknown", "both", "false"]
    if any((row["label"], row["sense"], row["parent"], row["states"]) != (term.label, term.sense, term.parent, states)
           or (review["label"], review["sense"]) != (term.label, term.sense) or not review["gloss"].strip()
           for row, review, term in zip(audit, reviewed, fixed.entries, strict=True)):
        raise ValueError("noun verification rows did not cover the cataloged language entries")
    passed = set(source["volume"]["audited_gates"])
    expected = progress(base_count + len(fixed.entries), DICTIONARY_REFERENCE, passed)
    if source["volume"] != expected or expected["pending_gates"] or passed - set(expected["reached_gates"]):
        raise ValueError("noun inventory audit gates require reconciliation")
    return fixed, passed


def enrolled(report: Path, catalog: Path, base_count: int) -> tuple[list[str], set[int]]:
    fixed, passed = validate_catalog_audit(json.loads(report.read_bytes()), catalog.read_bytes(), base_count)
    return [item.label for item in fixed.entries], passed


def enrolled_actions(report: Path, catalog: Path, noun_report: Path, noun_catalog: Path,
                     base_count: int, prior: set[int]) -> tuple[list[str], set[int], dict[str, dict]]:
    data = catalog.read_bytes()
    roster = action_lexicon.Actions.from_json(json.loads(data))
    source = json.loads(report.read_bytes())
    if (source["catalog_sha256"] != sha256(data).hexdigest() or source["base_count"] != base_count
            or source["noun_catalog_sha256"] != sha256(noun_catalog.read_bytes()).hexdigest()
            or source["noun_report_sha256"] != sha256(noun_report.read_bytes()).hexdigest()):
        raise ValueError("action audit does not match the fixed catalog and preceding noun inventory")
    declared = {"support": "true", "nothing_known": "unknown", "did_not_happen": "false",
                "conflict": "both", "other_event_roles": "unknown"}
    entries = roster.entries
    for row, review, action in zip(source["action_audit"]["terms"], source["reviewed_senses"], entries, strict=True):
        if ((row["label"], row["sense"], row["patient_required"], row["cases"])
                != (action.label, action.sense, action.patient_required, declared)
                or (review["label"], review["sense"], review["gloss"]) != (action.label, action.sense, row["gloss"])):
            raise ValueError("a fixed action entry lacks matching verified evidence")
    passed = set(source["volume"]["audited_gates"])
    checked = progress(base_count + len(entries), DICTIONARY_REFERENCE, passed)
    if source["volume"] != checked or checked["pending_gates"] or not prior <= passed or passed - set(checked["reached_gates"]):
        raise ValueError("action inventory audit gates require reconciliation")
    return [entry.label for entry in entries], passed, validate_history(source, DICTIONARY_REFERENCE)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    version = __version__.rsplit(".", 1)[-1]
    parser.add_argument("--work", type=Path, default=ROOT / "runs" / f"language-summary-{version}")
    parser.add_argument("--out", type=Path, default=ROOT / "experiments/results" / f"language-summary-{version}.json")
    parser.add_argument("--noun-report", type=Path, default=ROOT / "experiments/results" / f"language-nouns-{version}.json")
    parser.add_argument("--noun-catalog", type=Path, default=ROOT / "runs" / f"language-{version}" / "cat-nouns.json")
    parser.add_argument("--action-report", type=Path, default=ROOT / "experiments/results" / f"language-progress-{version}.json")
    parser.add_argument("--action-catalog", type=Path, default=ROOT / "runs" / f"language-{version}" / "cat-actions.json")
    args = parser.parse_args(argv)
    missing = [str(path) for path in (args.noun_catalog, args.noun_report, args.action_catalog, args.action_report)
               if not path.is_file()]
    if missing:
        parser.error(f"complete noun and action audits are required. Missing: {', '.join(missing)}")
    audit = audit_current()
    logic_bar = logic_progress(audit)
    if logic_bar["pending_gates"]:
        parser.error(f"logic gates require audit before generation: {logic_bar['pending_gates']}")
    inventory = fixed_core_signs()
    base = progress(len(inventory), DICTIONARY_REFERENCE, set())
    if base["pending_gates"]:
        parser.error(f"inventory gates require audit before generation: {base['pending_gates']}")
    entries = generate_days()
    keys = inventory + [entry["key"] for entry in entries]
    noun_keys, audited_gates = enrolled(args.noun_report, args.noun_catalog, len(keys))
    keys.extend(noun_keys)
    action_keys, audited_gates, checkpoints = enrolled_actions(args.action_report, args.action_catalog, args.noun_report,
                                                                args.noun_catalog, len(keys), audited_gates)
    keys.extend(action_keys)
    duplicates = [key for key, count in Counter(unicodedata.normalize("NFC", key).casefold() for key in keys).items()
                  if count > 1]
    if duplicates:
        parser.error(f"counted entries contain duplicate spellings: {duplicates}")
    volume_bar = progress(len(keys), DICTIONARY_REFERENCE, audited_gates)
    record = {"version": __version__, "date": date.today().isoformat(), "seed": None, "model": "local AWLP reference engine",
              "command": ["python", "experiments/language_progress.py", *(sys.argv[1:] if argv is None else argv)],
              "logic_quality_gate": logic_bar,
              "volume": volume_bar, "volume_prior": base, "glyph_inventory": len(cat_script.signs()),
              "logic_audit": audit, "duplicate_spellings": duplicates, "calendar_entries": entries,
              "enrolled_nouns": len(noun_keys), "enrolled_actions": len(action_keys), "checkpoint_audits": checkpoints}
    if volume_bar["pending_gates"]:
        parser.error(f"inventory gates require audit before accepting the batch: {volume_bar['pending_gates']}")
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    record["calendar_demo"] = demo(args.work)
    _json(args.work / "generated-calendar.json", entries)
    _json(args.out, record)
    print(f"{volume_bar['numerator']}/{volume_bar['denominator']} = {volume_bar['percent']:.3f}%")


if __name__ == "__main__":
    main()
