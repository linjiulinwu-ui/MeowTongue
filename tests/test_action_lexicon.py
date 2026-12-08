from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from awlp import action_lexicon as lex, cat_script, cat_voice, codec, logic, noun_lexicon, open_language, time_language
from experiments import produce_cat_actions
from experiments.inventory_checkpoint import audit_boundary, validate_history
from experiments.language_progress import DICTIONARY_REFERENCE, progress
from experiments.produce_cat_actions import _check


class ActionLexiconTests(unittest.TestCase):
    def setUp(self):
        self.close = lex.Action("关上", "oewn-01347791-v", True)
        self.arrive = lex.Action("抵达", "oewn-02009962-v", False)
        self.catalog = lex.Actions([self.close, self.arrive])

    def test_role_and_event_specific_evidence_survives_wav(self):
        packet = self.catalog.clause("关上", "门事件", "小猫", patient="门甲", at="2026-12-02T09:30:00+08:00")
        written = cat_script.decode(cat_script.encode(packet))
        with tempfile.TemporaryDirectory() as work:
            wav = Path(work) / "event.wav"
            cat_voice.compile_score(written).write(wav)
            actual = cat_voice.read(wav)
        self.assertEqual(codec.encode(actual), codec.encode(packet))
        states = {case: outcome["result"]["state"] for case, outcome in _check(actual, "门事件").items()}
        self.assertEqual(states, {"support": "true", "nothing_known": "unknown", "did_not_happen": "false",
                                  "conflict": "both", "other_event_roles": "unknown"})

    def test_actor_present_at_destination_is_not_proof_of_arrival(self):
        requested = self.catalog.clause("抵达", "抵达事件", "栗栗", place="门厅", at="2026-12-02T09:30:00+08:00")
        formula = requested["fields"]["value"]["ask"]
        self.assertIn(["located", "抵达事件", "门厅"], formula)
        self.assertIn(["occurs_at", "抵达事件", time_language.instant("2026-12-02T01:30:00Z")], formula)
        base = logic.Language({"facts": [{"id": "presence", "literal": ["located", "栗栗", "门厅"]}]},
                              lexicon=open_language.lexicon())
        self.assertEqual(open_language.answer(requested, base)["fields"]["state"], "unknown")

    def test_roles_and_duplicate_meanings_fail_early(self):
        restored = lex.Actions.from_json(json.loads(json.dumps(self.catalog.to_json())))
        with self.assertRaisesRegex(ValueError, "patient role"):
            restored.clause("关上", "门事件", "小猫")
        with self.assertRaisesRegex(ValueError, "patient role"):
            restored.clause("抵达", "抵达事件", "栗栗", patient="地点甲")
        with self.assertRaisesRegex(ValueError, "synonymous"):
            lex.Actions([self.arrive, lex.Action("到达", self.arrive.sense, False)])
        self.assertEqual(restored.clause("抵达", "抵达事件", "栗栗", mode="request")["fields"]["value"]["act"], "request")

    def test_who_requires_one_matching_event_and_the_same_shared_scope(self):
        domains = {lex.EVENTS: ["event-a", "event-b"], lex.ACTORS: ["Milo", "Ollie"]}
        packet = self.catalog.who("关上", domains=domains, patient="door")
        packet = cat_script.decode(cat_script.encode(packet))
        facts = [["happens", "event-a"], ["instance_of", "event-a", self.close.sense], ["patient_of", "door", "event-a"],
                 ["agent_of", "Milo", "event-a"], ["agent_of", "Ollie", "event-b"]]
        evidence = [{"id": f"fact-{i}", "literal": atom} for i, atom in enumerate(facts)]
        knowledge = logic.Language({"facts": evidence, "domains": domains}, lexicon=open_language.lexicon())
        answer = open_language.answer(packet, knowledge)
        rows = {row["bind"]["?actor"]: row for row in answer["fields"]["value"]["rows"]}
        self.assertEqual(rows["Milo"]["state"], "true")
        self.assertEqual(set(rows["Milo"]["support"]), {"fact-0", "fact-1", "fact-2", "fact-3"})
        self.assertEqual(rows["Ollie"]["state"], "unknown")
        other = logic.Language({"facts": evidence, "domains": {**domains, lex.EVENTS: ["event-a"]}},
                               lexicon=open_language.lexicon())
        self.assertEqual(open_language.answer(packet, other)["kind"], "error")
        with self.assertRaisesRegex(ValueError, lex.EVENTS):
            self.catalog.who("关上", domains={lex.ACTORS: ["Milo"]}, patient="door")

    def test_script_resumes_after_an_audited_inventory_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root / "fixture.sqlite"
            db.touch()
            nouns = root / "nouns.json"
            nouns.write_text(json.dumps(noun_lexicon.Nouns([]).to_json()), encoding="utf-8")
            noun_report = root / "noun-audit.json"
            noun_report.write_text(json.dumps({
                "catalog_sha256": sha256(nouns.read_bytes()).hexdigest(), "base_count": 210,
                "noun_audit": {"terms": []}, "reviewed_senses": [],
                "volume": progress(210, DICTIONARY_REFERENCE, set()),
            }), encoding="utf-8")
            first = root / "first.tsv"
            first.write_text("label\tsense\troles\tgloss\n抵达\toewn-02009962-v\tagent\t到达指定地点\n", encoding="utf-8")
            second = root / "second.tsv"
            second.write_text("label\tsense\troles\tgloss\n关上\toewn-01347791-v\tagent,patient\t让物体处于关闭状态\n", encoding="utf-8")
            audit = root / "action-audit.json"
            command = ["--wordnet", str(db), "--noun-catalog", str(nouns), "--noun-report", str(noun_report),
                       "--work", str(root), "--out", str(audit), "--review", str(first)]
            extended = [*command, "--review", str(second)]
            definitions = {"抵达": self.arrive.sense, "关上": self.close.sense}
            with (patch.object(produce_cat_actions, "DICTIONARY_REFERENCE", 2110),
                  patch.object(produce_cat_actions, "GATE_SIZE", 211),
                  patch.object(produce_cat_actions, "notices", return_value={}),
                  patch.object(produce_cat_actions.wordnet, "WordNet") as dictionary,
                  redirect_stdout(StringIO())):
                dictionary.return_value.lookup.side_effect = (
                    lambda term, **kwargs: [{"id": definitions[term], "part_of_speech": "v", "definition": term}]
                )
                with self.assertRaisesRegex(ValueError, "split the batch at the 211-entry gate"):
                    produce_cat_actions.main(extended)
                produce_cat_actions.main(command)
                checkpoint = json.loads(audit.read_bytes())["volume"]
                self.assertEqual(checkpoint["audited_gates"], [10])
                self.assertEqual(checkpoint["numerator"], 211)
                frozen_checkpoint = audit.read_bytes()
                original = json.loads(frozen_checkpoint)
                receipt = original["checkpoint_audits"]["10"]
                self.assertEqual(receipt["entry_count"], 211)
                self.assertEqual(len(receipt["logic_cases"]), 7)
                self.assertEqual(receipt["voice"]["received"]["state"], "both")
                with self.assertRaisesRegex(ValueError, "matching audit records"):
                    validate_history({**original, "checkpoint_audits": {}}, 2110)
                missing_wav = {key: value for key, value in receipt.items() if key != "voice"}
                with self.assertRaisesRegex(ValueError, "recorded-call result"):
                    validate_history({**original, "checkpoint_audits": {"10": missing_wav}}, 2110)
                with self.assertRaisesRegex(ValueError, "catalog hashes changed"):
                    validate_history({**original, "catalog_sha256": "f" * 64}, 2110)
                resumed = root / "next-audit.json"
                produce_cat_actions.main([
                    *extended, "--work", str(root / "next"), "--out", str(resumed), "--previous-report", str(audit),
                ])
                self.assertEqual(audit.read_bytes(), frozen_checkpoint)
                new_version = json.loads(resumed.read_bytes())
                self.assertEqual(new_version["volume"]["audited_gates"], [10])
                self.assertEqual(new_version["volume"]["numerator"], 212)
                self.assertEqual(new_version["predecessor_sha256"], sha256(frozen_checkpoint).hexdigest())
                self.assertEqual(new_version["checkpoint_audits"], original["checkpoint_audits"])
                expanded = root / "expanded-nouns.json"
                extra = noun_lexicon.Noun("蓝鲸", "oewn-02067469-n", "oewn-02065397-n")
                expanded_data = noun_lexicon.Nouns([extra]).to_json()
                expanded.write_text(json.dumps(expanded_data), encoding="utf-8")
                expanded_audit = root / "expanded-noun-audit.json"
                expanded_audit.write_text(json.dumps({
                    "catalog_sha256": sha256(expanded.read_bytes()).hexdigest(), "base_count": 210,
                    "noun_audit": {"terms": [{**expanded_data["entries"][0],
                                              "states": ["true", "unknown", "unknown", "both", "false"]}]},
                    "reviewed_senses": [{"label": extra.label, "sense": extra.sense, "gloss": "一种须鲸"}],
                    "volume": progress(211, DICTIONARY_REFERENCE, set()),
                }), encoding="utf-8")
                combined = root / "combined.json"
                produce_cat_actions.main([
                    *extended, "--work", str(root / "combined"), "--out", str(combined), "--previous-report", str(audit),
                    "--noun-catalog", str(expanded), "--noun-report", str(expanded_audit), "--previous-noun-report", str(noun_report),
                    "--previous-noun-catalog", str(nouns),
                ])
                expanded_version = json.loads(combined.read_bytes())
                self.assertEqual(expanded_version["volume"]["audited_gates"], [10])
                self.assertEqual(expanded_version["volume"]["numerator"], 213)
                self.assertEqual(expanded_version["checkpoint_audits"], original["checkpoint_audits"])
                produce_cat_actions.main(extended)
                after = json.loads(audit.read_bytes())["volume"]
                self.assertEqual(after["audited_gates"], [10])
                self.assertEqual(after["numerator"], 212)

    def test_checkpoint_rejects_duplicate_meanings_under_distinct_lexical_ids(self):
        terms = [{"label": "蓝鲸", "sense": "oewn-02067469-n", "gloss": "释义甲"},
                 {"label": "座头鲸", "sense": "oewn-02067979-n", "gloss": "释义乙"}]
        lookup = {row["label"]: row["sense"] for row in terms}
        with tempfile.TemporaryDirectory() as folder, patch.object(produce_cat_actions.wordnet, "WordNet") as dictionary:
            dictionary.return_value.lookup.side_effect = (
                lambda word, **kwargs: [{"id": lookup[word], "part_of_speech": "n", "definition": "Same  definition"}]
            )
            with self.assertRaisesRegex(ValueError, "duplicate source definitions"):
                audit_boundary(10, 30, ["甲"], terms, [], dictionary.return_value,
                               {"nouns": "0" * 64, "actions": "1" * 64}, Path(folder) / "test.wav")
