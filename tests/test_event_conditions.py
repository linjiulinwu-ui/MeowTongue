import unittest

from experiments.annex_inventory import run
from experiments.coverage_dev82 import CASES
from experiments.language_progress import audit_current


class EventConditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {row["id"]: row["trials"] for row in audit_current()["requalified"] if row["id"] in CASES}

    def test_full_disk_is_observed_storage_on_the_same_volume(self):
        trials = self.cases["05-04"]
        self.assertEqual(trials["other-disk-full"]["guard"], "unknown")
        self.assertEqual(trials["same-disk-old-full-record"]["guard"], "unknown")
        self.assertEqual(trials["zero-without-current-qualification-for-that-reading"]["guard"], "unknown")
        self.assertEqual(trials["one-byte-is-still-free"]["guard"], "false")
        self.assertEqual(trials["free-space-conflict"]["guard"], "both")
        self.assertEqual(trials["independent-current-readings-disagree"]["guard"], "both")
        self.assertEqual(trials["stop-before-this-full-observation"]["goal"], "false")
        self.assertEqual(trials["only-the-record-write-time-is-known"]["goal"], "unknown")
        self.assertEqual(trials["a-later-sample-is-not-a-second-adopted-trigger"]["goal"], "true")
        self.assertEqual(trials["full-volume-but-adopted-reading-is-unknown"]["goal"], "unknown")
        self.assertEqual(trials["one-write-failed-but-run-is-not-stopped"]["goal"], "false")

    def test_return_binds_the_form_purpose_and_actual_delivery(self):
        trials = self.cases["08-04"]
        self.assertEqual(trials["unsigned-is-not-inferred-from-a-missing-record"]["guard"], "unknown")
        self.assertEqual(trials["later-unrelated-handover-produces-receipt"]["goal"], "unknown")
        self.assertEqual(trials["same-student-signs-a-different-paper"]["goal"], "unknown")
        self.assertEqual(trials["student-did-not-sign-yet-after-the-return"]["goal"], "true")
        self.assertEqual(trials["return-before-the-check"]["goal"], "false")
        self.assertEqual(trials["return-time-is-in-conflict"]["goal"], "both")

    def test_one_new_outer_bag_must_result_from_the_same_action(self):
        trials = self.cases["11-04"]
        self.assertEqual(trials["outer-surface-only-wet"]["guard"], "unknown")
        self.assertEqual(trials["another-event-produces-nesting"]["goal"], "unknown")
        self.assertEqual(trials["this-operation-uses-two-outer-bags"]["goal"], "false")
        self.assertEqual(trials["reports-of-added-bag-count-conflict"]["goal"], "both")
        self.assertEqual(trials["outer-bag-was-added-before-the-leak"]["goal"], "false")
        self.assertEqual(trials["same-outer-bag-nesting-is-reported-and-denied"]["goal"], "both")
        self.assertEqual(trials["only-another-outer-bags-nesting-is-denied"]["goal"], "true")

    def test_shared_but_incomplete_annex_rosters_yield_no_exact_claim(self):
        trials = run()["trials"]
        self.assertEqual(trials["ten-issued"]["result"]["state"], "true")
        self.assertEqual(trials["eleven-issued"]["result"]["state"], "false")
        self.assertEqual(trials["shared-ten-omits-eleventh"]["result"]["state"], "unknown")
        self.assertEqual(trials["shared-shortlist-omits-tenth"]["result"]["state"], "unknown")
        self.assertEqual(trials["repeated-canonical-annex"]["result"]["state"], "unknown")
