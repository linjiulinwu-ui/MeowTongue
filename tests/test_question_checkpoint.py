from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import MEDIA, _signature, active_cases, third_checkpoint


class QuestionCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_frozen_cohort_and_audio_close_third_gate(self):
        report = third_checkpoint(self.audit)
        self.assertEqual(report["examined_count"], 72)
        self.assertEqual(report["audio_evidence_trials"], 58)
        self.assertEqual(report["audio_scope_refusals"], 6)
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:3], [10, 20, 30])

    def test_structural_review_keeps_binding_scope_and_rejects_duplicate(self):
        first = self.active["01-11"]
        equivalent = deepcopy(first)
        question = equivalent["question"]
        question["bind"] = {"?actor": question["bind"].pop("?who")}
        question["ask"][2][1][1] = "?actor"
        self.assertEqual(_signature(first), _signature(equivalent))
        duplicate = deepcopy(self.audit)
        mirror = next(row for row in duplicate["requalified"] if row["id"] == "11-11")
        mirror["question"] = first["question"]
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            third_checkpoint(duplicate)

    def test_missing_voice_reply_and_wrong_version_cannot_close_gate(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "media.json"
            audio = json.loads(MEDIA.read_bytes())
            removed = next(iter(audio["exchanges"][0]["trials"]))
            del audio["exchanges"][0]["trials"][removed]
            p.write_text(json.dumps(audio), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing audio trials"):
                third_checkpoint(self.audit, media=p)
        current = self.active["02-12"]["trials"]["previous-timetable-with-active-row"]
        self.assertTrue(all(state == "unknown" for _, state in current["expected"]))
