import unittest

from experiments.coverage_dev81 import CASES
from experiments.language_progress import audit_current


class ScopedConditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {item["id"]: item for item in audit_current()["requalified"] if item["id"] in CASES}

    def test_frontdesk_requires_applicable_service_state_and_waiting_scope(self):
        trials = self.cases["01-04"]["trials"]
        self.assertEqual(trials["closed-before-window-and-still-current"]["guard"], "true")
        self.assertEqual(trials["closed-earlier-but-reopened"]["guard"], "false")
        self.assertEqual(trials["physical-door-shut"]["guard"], "unknown")
        self.assertEqual(trials["awaits-another-person"]["goal"], "unknown")
        self.assertEqual(trials["began-waiting-before-arrival"]["goal"], "false")
        self.assertEqual(trials["two-contradictory-starts"]["goal"], "both")

    def test_fees_require_matching_financial_scope_and_next_actual_action(self):
        trials = self.cases["04-04"]["trials"]
        self.assertEqual(trials["different-currency"]["guard"], "unknown")
        self.assertEqual(trials["conflicting-voucher-records"]["guard"], "both")
        self.assertEqual(trials["actual-fee-check-is-second"]["goal"], "false")
        self.assertEqual(trials["two-actual-steps-claim-first"]["goal"], "both")
        self.assertEqual(trials["unrelated-phase-has-first-step"]["goal"], "true")
        self.assertEqual(trials["later-rank-without-current-step-binding"]["goal"], "unknown")
        self.assertEqual(trials["same-action-first-only-in-another-phase"]["goal"], "unknown")
        self.assertEqual(trials["same-action-second-in-another-phase"]["goal"], "true")
