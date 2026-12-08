import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from awlp import codec
from experiments.contextual_checkpoint import MEDIA, ninth_checkpoint
from experiments.language_progress import audit_current, logic_progress
from experiments.question_checkpoint import active_cases


class ContextualCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = audit_current()
        cls.cases = active_cases(cls.audit)

    def test_first_known_appointment_requires_excluding_earlier_candidates(self):
        trials = self.cases["03-12"]["trials"]
        self.assertEqual(dict(trials["earlier-slot-unchecked"]["expected"])[200], "unknown")
        self.assertEqual(dict(trials["earlier-slot-explicitly-unavailable"]["expected"])[200], "true")
        self.assertEqual(dict(trials["contested-earlier-slot"]["expected"])[200], "both")

    def test_an_attributed_report_does_not_confer_permission(self):
        case = self.cases["03-20"]
        self.assertEqual(case["statement"]["act"], "report")
        with TemporaryDirectory() as directory:
            data = json.loads(MEDIA.read_bytes())
            row = next(item for item in data["exchanges"] if item["id"] == "03-20")
            reply = row["quote_reply"]
            reply["decoded"]["fields"]["state"] = "true"
            reply["canonical_packet_bytes"] = len(codec.encode(reply["decoded"]))
            edited = Path(directory) / "wrong-permission.json"
            edited.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reply changed"):
                ninth_checkpoint(self.audit, media=edited)

    def test_gate_preserves_prior_audits_and_covers_24_new_readings(self):
        gate = ninth_checkpoint(self.audit)
        self.assertEqual(gate["examined_count"], 216)
        self.assertEqual(gate["new_acoustic_replies"], 169)
        self.assertEqual(gate["quoted_content_checks"], 7)
        self.assertEqual(logic_progress(self.audit)["audited_gates"][:9], list(range(10, 91, 10)))
