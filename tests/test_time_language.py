import unittest

from awlp import cat_script, codec, logic, open_language, time_language as cal, time_order
from experiments.language_progress import generate_days, progress


class CalendarLanguageTests(unittest.TestCase):
    def evaluate(self, body, domains, evidence):
        message = open_language.packet(body, 31, domains=domains)
        restored = cat_script.decode(cat_script.encode(codec.decode(codec.encode(message))))
        program = {"domains": domains, "facts": [{"id": str(i), "literal": lit} for i, lit in enumerate(evidence)]}
        answer = open_language.answer(restored, logic.Language(program, lexicon=open_language.lexicon()))
        return answer["fields"]["value"]

    def test_midnight_follows_the_speakers_local_calendar(self):
        start, stop = cal.day_window("2028-02-28T23:50:00+08:00", 1)
        self.assertEqual(start, cal.instant("2028-02-29T00:00:00+08:00"))
        self.assertEqual(stop, cal.instant("2028-02-29T16:00:00Z"))
        self.assertEqual(stop - start, 86400)
        self.assertEqual(cal.day_window("2026-01-01T00:30:00-05:30", -1)[0],
                         cal.instant("2025-12-31T05:30:00Z"))

    def test_schedule_uses_unique_in_scope_times_without_guessing(self):
        values = ["2026-12-03T00:00:00+08:00", "2026-12-02T16:00:00Z", "2026-12-03T09:00:00+08:00",
                  "2026-12-02T23:59:59+08:00", "2026-12-04T00:00:00+08:00"]
        midnight = cal.instant(values[0])
        morning = cal.instant(values[2])
        body, domain = cal.relative_query("集合", reference="2026-12-02T22:30:00+08:00", day=1, candidates=values)
        self.assertEqual(domain, {cal.TIME_DOMAIN: [midnight, morning]})
        rows = self.evaluate(body, domain, [["scheduled_for", "集合", morning]])["rows"]
        self.assertEqual([(row["bind"][cal.TIME_VAR], row["state"]) for row in rows],
                         [(midnight, "unknown"), (morning, "true")])
        invalid = {cal.TIME_DOMAIN: [midnight]}
        result = open_language.answer(open_language.packet(body, 31, domains=domain),
                                      logic.Language({"domains": invalid}, lexicon=open_language.lexicon()))
        self.assertEqual(result["kind"], "error")

    def test_negated_occurrence_preserves_unknown_and_conflicting_evidence(self):
        candidate = "2026-12-01T09:00:00+08:00"
        current = ["occurs_at", "下雨", cal.instant(candidate)]
        body, domain = cal.relative_query("下雨", reference="2026-12-02T22:30:00+08:00", day=-1,
                                          candidates=[candidate], kind="occurrence", mode="none")
        for records, expected in (([], "unknown"), ([current], "false"),
                                  ([["not", current]], "true"), ([current, ["not", current]], "both")):
            self.assertEqual(self.evaluate(body, domain, records)["state"], expected)

    def test_missing_or_malformed_civil_offset_rejected(self):
        for bad in ("2026-12-02T22:00:00", "2026-12-02T22:00:00-00:00", "2026-12-02T22:00:00+08:60",
                    "2026-02-29T22:00:00+08:00", "2026-W49-3T22:00:00+08:00"):
            with self.assertRaises(ValueError):
                cal.instant(bad)

    def test_fixed_calendar_rejects_exhausted_year_or_unpublished_identity(self):
        with self.assertRaises(ValueError):
            cal.day_window("9999-12-31T12:00:00Z", 0)
        with self.assertRaises(ValueError):
            cal.relative_query("?event", reference="2026-12-02T22:30:00+08:00", day=0, candidates=[])

    def test_generated_words_have_distinct_audited_day_meanings(self):
        rows = generate_days()
        self.assertEqual([row["key"] for row in rows], ["前天", "昨天", "今天", "明天", "后天"])
        self.assertEqual(len({row["verified_windows"][1]["start_inclusive"] for row in rows}), 5)
        with self.assertRaises(ValueError):
            cal.day_window("2026-12-02T22:00:00+08:00", "昨天晚上")

    def test_progress_reaches_the_gate_only_at_the_exact_count(self):
        self.assertEqual(progress(6_899, 69_000, set())["pending_gates"], [])
        self.assertEqual(progress(6_900, 69_000, set())["pending_gates"], [10])
        self.assertEqual(progress(20_700, 69_000, {10})["pending_gates"], [20, 30])


class EventOrderTests(unittest.TestCase):
    def test_exact_offset_uses_actual_end_and_occurrence_with_no_public_roster(self):
        statement = time_order.offset("甲", "乙", 180)
        self.assertEqual(statement["act"], "assert")
        query = time_order.offset("甲", "乙", 180, ask=True)
        packet = open_language.packet(query, 80)
        self.assertNotIn("x-awlp-domains", packet["fields"])
        self.assertEqual(cat_script.decode(cat_script.encode(codec.decode(codec.encode(packet)))), packet)
        cases = (([["ends_at", "甲", 1000], ["occurs_at", "乙", 1180]], "true"),
                 ([["ends_at", "甲", 1000], ["occurs_at", "乙", 1179]], "unknown"),
                 ([["starts_at", "甲", 1000], ["occurs_at", "乙", 1180]], "unknown"),
                 ([["ends_at", "甲", 1000], ["scheduled_for", "乙", 1180]], "unknown"))
        for atoms, expected in cases:
            with self.subTest(evidence=atoms):
                facts = [{"id": f"f{i}", "literal": atom} for i, atom in enumerate(atoms)]
                program = logic.Language({"facts": facts}, lexicon=open_language.lexicon())
                self.assertEqual(open_language.answer(packet, program)["fields"]["state"], expected)
        for number in (True, 0, -1, 180.5, 2**63):
            with self.subTest(seconds=number), self.assertRaisesRegex(ValueError, "integer seconds"):
                time_order.offset("甲", "乙", number)

    def test_actual_endpoint_order_does_not_follow_the_plan(self):
        earlier, later = "检查甲", "连接乙"
        times = ["2026-12-03T08:00:00+08:00", "2026-12-03T00:00:00Z", "2026-12-03T00:05:00Z"]
        start, finish = (cal.instant(stamp) for stamp in times[1:])
        packet = open_language.packet(time_order.question(earlier, later), 70)
        packet = cat_script.decode(cat_script.encode(codec.decode(codec.encode(packet))))
        left = ["ends_at", earlier, start]
        right = ["starts_at", later, finish]
        reverse = ["ends_at", earlier, finish]
        cases = {
            "ordered": ([left, right], "true"),
            "same instant": ([reverse, right], "false"),
            "reversed": ([reverse, ["starts_at", later, start]], "false"),
            "conflicting": ([left, right, reverse], "both"),
            "schedule only": ([["scheduled_for", earlier, start], ["scheduled_for", later, finish]], "unknown"),
            "wrong event": ([left, ["starts_at", "连接丙", finish]], "unknown"),
            "missing endpoint": ([left, ["not", right]], "unknown"),
        }
        for description, (observations, expected) in cases.items():
            with self.subTest(case=description):
                facts = [{"id": f"obs:{i}", "literal": literal} for i, literal in enumerate(observations)]
                program = time_order.with_order_rules({"facts": facts}, earlier, later, times)
                self.assertEqual(next(iter(program["domains"].values())), [start, finish])
                language = logic.Language(program, lexicon=open_language.lexicon())
                value = open_language.answer(packet, language)["fields"]["value"]
                self.assertEqual(value["state"], expected)
                if description == "ordered":
                    self.assertTrue({"obs:0", "obs:1"} <= set(value["support"]))
                if description == "conflicting":
                    self.assertIn("obs:2", value["refute"])

    def test_order_rule_generation_preserves_local_program_and_is_repeatable(self):
        base = {"domains": {"items": ["箱甲"]}, "facts": [{"id": "fact-a", "literal": ["available", "箱甲"]}]}
        times = ["2026-12-03T02:00:00Z", "2026-12-03T01:00:00Z"]
        program = time_order.with_order_rules(base, "甲", "乙", times)
        self.assertEqual(program["domains"]["items"], ["箱甲"])
        self.assertEqual(program["facts"], base["facts"])
        self.assertEqual(time_order.with_order_rules(program, "甲", "乙", times[::-1]), program)
        with self.assertRaisesRegex(ValueError, "different endpoint domain"):
            time_order.with_order_rules(program, "甲", "乙", times[:1])
        with self.assertRaisesRegex(ValueError, "itself"):
            time_order.question("甲", "甲")
