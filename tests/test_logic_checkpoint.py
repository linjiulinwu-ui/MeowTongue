from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.coverage_dev78 import CASES
from experiments.language_progress import audit_current, logic_progress
from experiments.logic_checkpoint import MEDIA, REVIEW, _formula, second_checkpoint


class LogicCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()

    def test_active_checkpoint_includes_two_distinct_scoped_expressions(self):
        audit = second_checkpoint(self.audit)
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:2], [10, 20])
        self.assertEqual(audit["examined_count"], 48)
        self.assertEqual(audit["audio_evidence_trials"], 20)
        facilities = {row["id"]: row for row in audit["examined"] if row["decision"] == "facility"}
        self.assertEqual(set(facilities), set(CASES))
        forms = [row["utterance"]["claim"] for row in facilities.values()]
        self.assertNotEqual(forms[0][-1][-1], forms[1][-1][-1])
        for form in forms:
            self.assertEqual(form[1], form[2][1])
            self.assertEqual(form[1], form[3][1])

    def test_repeat_and_alpha_equivalent_words_are_detected(self):
        old = ["exists.open", "?room", ["within_region", "?room", "农场"],
               ["and", ["instance_of", "?room", "仓库"], ["near", "?room", "主屋"]]]
        equivalent = ["exists.open", "?place", ["within_region", "?place", "农场"],
                      ["and", ["near", "?place", "主屋"], ["instance_of", "?place", "仓库"]]]
        self.assertEqual(_formula(old, {}), _formula(equivalent, {}))
        with self.assertRaisesRegex(ValueError, "redundant"):
            _formula(["and", old, equivalent], {})
        duplicate = deepcopy(self.audit)
        facilities = [row for row in duplicate["requalified"] if row["id"] in CASES]
        facilities[0]["statement"] = facilities[1]["statement"]
        with self.assertRaisesRegex(ValueError, "duplicate active expression"):
            second_checkpoint(duplicate)

    def test_mismatched_review_or_audio_evidence_cannot_close_the_gate(self):
        with TemporaryDirectory() as folder:
            note = Path(folder) / "review.txt"
            raw = REVIEW.read_bytes()
            note.write_bytes(raw + raw.splitlines(keepends=True)[0])
            with self.assertRaisesRegex(ValueError, "reading notes"):
                second_checkpoint(self.audit, review=note)
            media = Path(folder) / "media.json"
            recordings = json.loads(MEDIA.read_bytes())
            recordings["exchanges"][0]["trials"]["typed-but-adjacent"]["decision"] = "true"
            media.write_text(json.dumps(recordings), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lost evidence"):
                second_checkpoint(self.audit, media=media)
