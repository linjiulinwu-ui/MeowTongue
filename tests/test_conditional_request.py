import unittest

from experiments.coverage_dev80 import CASES, guard_state
from experiments.language_progress import audit_current


class ConditionalRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {row["id"]: row for row in audit_current()["requalified"] if row["id"] in CASES}

    def test_temperature_separates_receipt_guard_and_goal(self):
        trials = self.cases["06-04"]["trials"]
        self.assertEqual(trials["exactly-four"]["guard"], "false")
        self.assertEqual(trials["contradictory-observations"]["guard"], "both")
        self.assertEqual(trials["measured-another-sample"]["guard"], "unknown")
        trial = trials["guard-known-goal-denied"]
        self.assertEqual((trial["receipt"]["state"], trial["guard"], trial["goal"]), ("received", "true", "false"))
        self.assertEqual(guard_state("false", "true"), "false")

    def test_frost_and_transit_bind_the_operational_context(self):
        frost = self.cases["10-04"]["trials"]
        self.assertEqual(frost["morning-start-and-correct-cover"]["goal"], "true")
        self.assertEqual(frost["forecast-is-not-observation"]["guard"], "unknown")
        self.assertEqual(frost["wrong-cover-material"]["goal"], "unknown")
        self.assertEqual(frost["another-event-produced-covering"]["goal"], "unknown")
        transit = self.cases["02-04"]["trials"]
        self.assertEqual(transit["canceled-and-taxi-replacement"]["goal"], "true")
        self.assertEqual(transit["replacement-in-another-trip"]["goal"], "unknown")
        self.assertEqual(transit["only-booked-a-taxi"]["goal"], "unknown")
