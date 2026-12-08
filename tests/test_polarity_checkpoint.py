from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec
from experiments.language_progress import audit_current, logic_progress
from experiments.polarity_checkpoint import MEDIA, sixth_checkpoint
from experiments.question_checkpoint import active_cases


class PolarityCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.active = active_cases(cls.audit)

    def test_absence_checks_require_completed_scope_and_all_members(self):
        for ident in ("01-02", "09-02"):
            with self.subTest(ident=ident):
                trials = self.active[ident]["trials"]
                self.assertEqual(trials["all-reviewed-absent"]["expected"], "true")
                self.assertEqual(trials["verified-witness"]["expected"], "false")
                self.assertEqual(trials["conflicting-entry"]["expected"], "both")
                self.assertEqual(trials["roster-not-verified"]["expected"], "unknown")
                self.assertEqual(trials["one-entry-unreviewed"]["expected"], "unknown")

    def test_closed_door_and_powered_host_leave_other_claims_unknown(self):
        for ident in ("01-10", "05-10", "10-10"):
            with self.subTest(ident=ident):
                trials = self.active[ident]["trials"]
                self.assertEqual(trials["nearby-but-different"]["expected"], "unknown")
                self.assertEqual(trials["explicitly-opposed"]["expected"], "false")

    def test_scheduled_predecessor_cannot_support_actual_order(self):
        for ident in ("02-05", "07-05", "08-05", "12-05"):
            with self.subTest(ident=ident):
                trials = self.active[ident]["trials"]
                self.assertEqual(trials["scheduled-but-not-actual"]["expected"], "unknown")
                self.assertEqual(trials["confirmed-order"]["expected"], "true")
        noodle = self.active["07-05"]
        self.assertEqual(noodle["statement"]["act"], "request")
        self.assertEqual(noodle["trigger_trials"]["only-heating"]["expected"], "unknown")

    def test_checkpoint_detects_duplicate_active_expression(self):
        evidence = deepcopy(self.audit)
        candidate = next(case for case in evidence["requalified"] if case["id"] == "08-05")
        candidate["statement"] = self.active["07-05"]["statement"]
        with self.assertRaisesRegex(ValueError, "duplicate expression"):
            sixth_checkpoint(evidence)

    def test_false_acoustic_completion_cannot_close_checkpoint(self):
        modified = json.loads(MEDIA.read_bytes())
        value = next(case for case in modified["exchanges"] if case["id"] == "07-05")
        trace = value["trials"]["scheduled-but-not-actual"]
        trace["decoded"]["fields"]["state"] = "true"
        trace["canonical_packet_bytes"] = len(codec.encode(trace["decoded"]))
        with TemporaryDirectory() as directory:
            media = Path(directory) / "modified.json"
            media.write_text(json.dumps(modified), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reply changed"):
                sixth_checkpoint(self.audit, media=media)

    def test_complete_cohort_and_media_close_sixty_percent_gate(self):
        gate = sixth_checkpoint(self.audit)
        self.assertEqual(gate["examined_count"], 144)
        self.assertEqual(gate["new_acoustic_replies"], 168)
        self.assertEqual((gate["scope_refusals"], gate["trigger_replies"]), (2, 2))
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:6], [10, 20, 30, 40, 50, 60])
