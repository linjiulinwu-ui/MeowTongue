from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec
from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import active_cases
from experiments.scoped_evidence_checkpoint import IDS, MEDIA, REVIEW, seventh_checkpoint


class ScopedEvidenceCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_exact_count_requires_coverage_and_unique_extensions(self):
        case = self.active["12-03"]
        self.assertEqual(len(set(case["domains"]["count_roster"])), 14)
        self.assertEqual(case["statement"]["claim"][2][:2], ["count.exactly", 13])
        self.assertEqual({name: trial["reply"]["state"] for name, trial in case["trials"].items()}, {
            "exact-with-audited-roster": "true", "too-many": "false", "too-few": "false",
            "conflicting-last-entry": "both", "missing-last-entry": "unknown", "unchecked-roster": "unknown",
            "same-ids-different-roster": "unknown",
        })

    def test_compare_exact_difference_and_cause_independently(self):
        comparison = self.active["06-18"]
        self.assertIn(["measured", "第二组经同法重算的均值", "该实验读数均值", 40, "统一刻度"],
                      [fact["literal"] for fact in comparison["trials"]["boundary-or-wrong-difference"]["facts"]])
        self.assertEqual(comparison["trials"]["boundary-or-wrong-difference"]["reply"]["state"], "false")
        self.assertEqual(comparison["trials"]["other-unit"]["reply"]["state"], "unknown")
        cause = self.active["10-06"]["trials"]
        self.assertEqual(cause["missing-anchor"]["reply"]["state"], "unknown")
        self.assertEqual(cause["temporal-order-only"]["reply"]["state"], "unknown")
        self.assertEqual(cause["link-explicitly-refuted"]["reply"]["state"], "false")

    def test_duplicate_form_fails_despite_different_frozen_text(self):
        audit = deepcopy(self.audit)
        source, target = (next(row for row in audit["requalified"] if row["id"] == ident)
                          for ident in ("01-06", "04-06"))
        for key in ("statement", "question", "domains"):
            target[key] = source[key]
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            seventh_checkpoint(audit)

    def test_incorrect_reply_cannot_close_gate(self):
        report = json.loads(MEDIA.read_bytes())
        case = next(row for row in report["exchanges"] if row["id"] == "01-18")
        trace = case["trials"]["other-unit"]
        trace["decoded"]["fields"]["state"] = "true"
        trace["canonical_packet_bytes"] = len(codec.encode(trace["decoded"]))
        with TemporaryDirectory() as directory:
            media = Path(directory) / "edited.json"
            media.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reply changed"):
                seventh_checkpoint(self.audit, media=media)

    def test_complete_cohort_closes_seventh_gate(self):
        gate = seventh_checkpoint(self.audit)
        self.assertEqual(len(IDS), 24)
        self.assertEqual((gate["examined_count"], gate["new_acoustic_replies"], gate["scope_refusals"]), (168, 168, 15))
        reviewed = set(REVIEW.read_text(encoding="utf8").splitlines())
        at_seventh_gate = {**self.audit, "counted": len(reviewed),
                           "requalified": [row for row in self.audit["requalified"] if row["id"] in reviewed]}
        self.assertEqual(logic_progress(at_seventh_gate)["audited_gates"], [10, 20, 30, 40, 50, 60, 70])
