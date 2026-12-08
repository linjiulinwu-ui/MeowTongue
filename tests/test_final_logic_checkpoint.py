import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec, policy
from experiments.final_logic_checkpoint import MEDIA, tenth_checkpoint
from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import active_cases


class FinalLogicCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.cases = active_cases(cls.audit)

    def test_concession_does_not_turn_into_an_activation_condition(self):
        appointment = self.cases["03-19"]
        claimed = policy.read(appointment["statement"])
        self.assertEqual(claimed.kind, "concessive")
        self.assertEqual(claimed.applicability(), appointment["checks"]["applicability"]["question"])
        evidence = appointment["checks"]["applicability"]["trials"]
        self.assertEqual(evidence["condition-explicitly-refuted"]["expected"], "true")
        self.assertEqual(evidence["scope-explicitly-excluded"]["expected"], "false")

    def test_lateness_uses_evidence_of_different_times_without_authorizing_on_receipt(self):
        lease = self.cases["09-04"]["checks"]
        evidence = lease["applicability"]["trials"]
        self.assertEqual(evidence["different-effective-times"]["expected"], "true")
        self.assertEqual(evidence["payment-on-deadline-with-no-other-evidence"]["expected"], "unknown")
        self.assertEqual(lease["consequence"]["trials"]["quoted-only"]["expected"], "unknown")

    def test_final_gate_rejects_a_changed_policy_reply(self):
        report = json.loads(MEDIA.read_bytes())
        row = next(frame for frame in report["exchanges"] if frame["id"] == "03-19")
        trace = row["checks"]["applicability"]["trials"]["condition-explicitly-refuted"]
        trace["decoded"]["fields"]["state"] = "false"
        trace["canonical_packet_bytes"] = len(codec.encode(trace["decoded"]))
        with TemporaryDirectory() as folder:
            edited = Path(folder) / "changed-reply.json"
            edited.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reply changed"):
                tenth_checkpoint(self.audit, media=edited)

    def test_frozen_benchmark_closes_all_ten_checkpoints(self):
        gate = tenth_checkpoint(self.audit)
        self.assertEqual((gate["examined_count"], gate["duplicate_expressions"]), (240, 0))
        self.assertEqual((gate["new_acoustic_replies"], gate["quoted_consequence_checks"]), (123, 4))
        self.assertEqual(logic_progress(self.audit)["audited_gates"], list(range(10, 101, 10)))
