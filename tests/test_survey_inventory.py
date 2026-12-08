from hashlib import sha256
import json
import unittest

from experiments.language_progress import _received, audit_current
from experiments.survey_inventory import SCOPES, assess


class SurveyInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {case["id"]: case for case in audit_current()["requalified"] if case["id"] in SCOPES}

    def test_exact_count_requires_current_observations_of_the_same_unit(self):
        for key, case in self.cases.items():
            for name, expected in (
                ("complete-exact", "true"),
                ("complete-one-too-many", "false"),
                ("complete-one-too-few", "false"),
                ("unobserved-extra-category", "unknown"),
                ("contradictory-extra-category", "both"),
                ("negative-extra-from-before-reference-time", "unknown"),
                ("negative-extra-from-another-object", "unknown"),
                ("same-label-assigned-to-a-different-physical-unit", "unknown"),
                ("negative-extra-from-another-container", "unknown"),
            ):
                with self.subTest(case=key, trial=name):
                    self.assertEqual(case["trials"][name]["result"]["state"], expected)

    def test_scope_errors_withhold_exact_count_even_when_receipt_is_valid(self):
        for key, case in self.cases.items():
            with self.subTest(case=key):
                trials = case["trials"]
                self.assertEqual(trials["complete-exact"]["result"]["receipt"]["value"], {"act": "assert"})
                for name in ("one-partition-unexamined", "same-registered-identity-repeated",
                             "two-labels-point-to-one-registered-unit", "one-line-missing-in-capture"):
                    self.assertEqual(trials[name]["result"]["reason"], "survey-scope-unverified")
                self.assertEqual(trials["shared-shortlist"]["result"]["reason"], "scope-membership-mismatch")

    def test_explicit_seat_occupancy_cannot_be_replaced_by_booking_or_wrong_units(self):
        key = "02-03"
        trials = self.cases[key]["trials"]
        for name in ("reported-as-available-without-recorded-occupancy", "occupancy-record-uses-unrelated-units"):
            self.assertEqual(trials[name]["result"]["state"], "unknown")
        case = trials["complete-exact"]
        data = json.loads(case["record"])
        data["units"][0]["readings"][0]["value"] = False
        modified = json.dumps(data, ensure_ascii=False).encode()
        stale = assess(SCOPES[key], case["members"], modified, case["local_pin"], _received)
        self.assertEqual(stale["reason"], "survey-not-verified")
        checked = assess(SCOPES[key], case["members"], modified, sha256(modified).hexdigest(), _received)
        self.assertEqual(checked["state"], "unknown")
