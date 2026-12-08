from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import logic, open_language, reason_question
from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import active_cases
from experiments.reason_checkpoint import MEDIA, fourth_checkpoint, scoped_signature


class ReasonCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_actual_cause_and_documented_basis_have_distinct_evidence(self):
        domains = {"reasons": ["两区段的调度决定"]}
        candidate = domains["reasons"][0]
        facts = [{"id": "rule", "literal": ["derived_from", "要换车", candidate]},
                 {"id": "schedule", "literal": ["scheduled_for", candidate, 100]}]
        knowledge = logic.Language({"facts": facts, "domains": domains}, lexicon=open_language.lexicon())
        for mode, wanted in (("cause", "unknown"), ("basis", "true")):
            body = reason_question.question("要换车", mode=mode)
            sent = open_language.packet(body, 5, domains=domains)
            reply = open_language.answer(sent, knowledge)
            self.assertEqual(reply["fields"]["value"]["rows"][0]["state"], wanted)

    def test_quantified_evidence_and_domain_mismatch_are_distinct(self):
        for ident, scope in (("06-13", "points"), ("10-13", "high_sites"), ("12-13", "daytime_calls")):
            with self.subTest(ident=ident):
                case = self.active[ident]
                visible = case["trials"]["incomplete-roster-evidence"]["expected"]
                self.assertTrue(all(state == "unknown" for _, state in visible))
                request = open_language.packet(case["question"], 7, domains=case["domains"])
                domains = {**case["domains"], scope: case["domains"][scope][:-1]}
                receiver = logic.Language({"domains": domains}, lexicon=open_language.lexicon())
                result = open_language.answer(request, receiver)
                self.assertEqual(result["fields"], {"context": 7, "detail": "domain-mismatch"})

    def test_domain_renaming_does_not_hide_a_duplicate(self):
        source = self.active["06-13"]
        clone = deepcopy(source)
        clone["domains"]["samples"] = clone["domains"].pop("points")[::-1]
        clone["domains"]["alternatives"] = clone["domains"].pop("reasons")[::-1]
        clone["question"]["bind"] = {"?reason": "alternatives"}
        clone["question"]["ask"][3][2] = {"?point": "samples"}
        self.assertEqual(scoped_signature(source), scoped_signature(clone))
        candidate = deepcopy(self.audit)
        old_id = next(row for row in candidate["requalified"] if row["id"] == "07-13")
        old_id.update(question=clone["question"], domains=clone["domains"])
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            fourth_checkpoint(candidate)

    def test_checkpoint_rejects_missing_or_rewritten_wav_evidence(self):
        archive = json.loads(MEDIA.read_bytes())
        with TemporaryDirectory() as directory:
            changed = Path(directory) / "changed.json"
            missing = deepcopy(archive)
            del missing["exchanges"][0]["trials"]["one-reason"]
            changed.write_text(json.dumps(missing), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing audio trials"):
                fourth_checkpoint(self.audit, media=changed)
            rewritten = deepcopy(archive)
            reply = rewritten["exchanges"][0]["trials"]["mere-sequence-or-association"]["decoded"]
            reply["fields"]["value"]["rows"][0]["state"] = "true"
            changed.write_text(json.dumps(rewritten), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reply changed"):
                fourth_checkpoint(self.audit, media=changed)

    def test_exact_cohort_must_pass_all_four_gates(self):
        result = fourth_checkpoint(self.audit)
        self.assertEqual(result["examined_count"], 96)
        self.assertEqual((result["duplicate_expressions"], result["duplicate_texts"]), (0, 0))
        self.assertEqual(result["audio_evidence_trials"], 116)
        self.assertEqual(result["audio_scope_refusals"], 12)
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:4], [10, 20, 30, 40])
