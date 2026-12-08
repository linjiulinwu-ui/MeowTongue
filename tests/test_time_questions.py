import unittest

from experiments.language_progress import audit_current
from experiments.question_checkpoint import active_cases


class TimeQuestionTests(unittest.TestCase):
    def test_time_roles_preserve_missing_and_incompatible_evidence(self):
        active = active_cases(audit_current())
        for ident, name in (
                ("04-12", "report-write-time"), ("05-12", "revocation-only"),
                ("08-12", "previous-timetable-with-active-row"), ("10-12", "actual-rain-end"),
                ("11-12", "actual-start-without-schedule"), ("12-12", "meeting-without-keeping"),
                ("12-12", "later-start-with-another-cat")):
            with self.subTest(ident=ident, trial=name):
                trial = active[ident]["trials"][name]
                self.assertTrue(all(state == "unknown" for _, state in trial["expected"]))
        rain = dict(active["10-12"]["trials"]["disputed-estimate"]["expected"])
        self.assertEqual(rain[100], "both")
