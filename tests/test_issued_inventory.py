from hashlib import sha256
import json
import unittest

from experiments.issued_scope import same_roster, verified_issuance
from experiments.language_progress import _received, audit_current
from experiments.statement_inventory import extra_facts, extra_question, partial


class IssuedInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {case["id"]: case for case in audit_current()["requalified"] if case["id"] in {"04-03", "09-03"}}

    def test_count_uses_all_pages_and_classifies_lines_independently(self):
        trials = self.cases["04-03"]["trials"]
        for name, expected in (
            ("five-formal-refunds-with-same-original-transaction", "true"),
            ("four-formal-refunds", "false"),
            ("six-formal-refunds", "false"),
            ("one-additional-line-has-no-classification", "unknown"),
            ("issued-pdf-missing-page-two", "unknown"),
            ("issued-pdf-missing-one-line", "unknown"),
            ("same-line-cannot-fill-two-inventory-slots", "unknown"),
            ("one-line-imported-from-another-revision", "unknown"),
            ("joint-shortlist-of-five-omits-sixth-refund", "unknown"),
        ):
            with self.subTest(name=name):
                self.assertEqual(trials[name]["result"]["state"], expected)

    def test_verified_extra_requires_five_confirmed_baseline_witnesses(self):
        case = self.cases["04-03"]
        trial = case["lower_bounds"]["six-distinct-refute-exactly-five"]
        version = case["issued_version"]
        known = case["trials"]["joint-shortlist-of-five-omits-sixth-refund"]["members"]
        bundle = trial["candidate"].encode()
        pins = trial["local_pins"]
        facts = extra_facts(version, known, bundle, pins)
        self.assertEqual(_received({"act": "ask", "ask": extra_question(version, known)}, facts)["state"], "true")
        self.assertEqual(extra_facts(version, known[:-1] + ["未有分录的别名"], bundle, pins), [])
        self.assertEqual(extra_facts(version, known[:4] + known[:1], bundle, pins), [])
        self.assertEqual(extra_facts(version, known, bundle, {}), [])
        self.assertEqual(trial["result"]["exact_state"], "false")
        missing = case["lower_bounds"]["five-distinct-do-not-prove-exactly-five"]["result"]
        self.assertEqual((missing["at_least_state"], missing["exact_state"]), ("true", "unknown"))
        disputed = case["lower_bounds"]["conflicting-classifications-withhold-sixth-refund"]
        self.assertEqual(len(disputed["result"]["disputed_lines"]), 1)
        self.assertEqual(disputed["result"]["exact_state"], "unknown")
        self.assertEqual(extra_facts(version, known, disputed["candidate"].encode(), disputed["local_pins"]), [])
        many = json.loads(bundle)
        many["received_lines"].extend(
            {"id": f"额外行{i:03}", "issued_version": version, "category": "refund"} for i in range(200)
        )
        raw = json.dumps(many).encode()
        many_pins = {version: sha256(raw).hexdigest()}
        self.assertEqual(len(extra_facts(version, known, raw, many_pins)), 7)
        self.assertEqual(partial(version, 64, raw, many_pins, _received)["exact_state"], "unknown")

    def test_pinned_artifact_still_requires_unambiguous_fields(self):
        repeated = b'{"issued_version":"v2","issued_version":"v3"}'
        self.assertIsNone(verified_issuance("v3", repeated, {"v3": sha256(repeated).hexdigest()}))
        nested = b'{"issued_version":"v3","pages":[{"page":1,"page":2}]}'
        self.assertIsNone(verified_issuance("v3", nested, {"v3": sha256(nested).hexdigest()}))
        self.assertFalse(same_roster("ABCDEF", list("ABCDEF")))
        annexes = self.cases["09-03"]["trials"]
        self.assertEqual(annexes["ten-issued"]["result"]["state"], "true")
        self.assertEqual(annexes["shared-ten-omits-eleventh"]["result"]["reason"], "scope-membership-mismatch")
