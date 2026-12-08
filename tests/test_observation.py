import unittest

from awlp import cat_script, codec, logic, observation, open_language
from experiments.language_progress import audit_current


class ObservationTests(unittest.TestCase):
    def test_threshold_uses_two_sides_and_distinguishes_equal_and_missing(self):
        body, domains = observation.threshold("本次测量", "相对误差", "ppm", 10_000)
        packet = open_language.packet(body, 77, domains=domains)
        packet = cat_script.decode(cat_script.encode(codec.decode(codec.encode(packet))))
        low = ["measured", "本次测量", "相对误差", 9999, "ppm"]
        equal = ["measured", "本次测量", "相对误差", 10_000, "ppm"]
        wrong = ["measured", "本次测量", "相对误差", 9999, "百分点"]
        for atoms, expected in (([low], "true"), ([equal], "false"), ([low, equal], "both"),
                                ([wrong], "unknown"), ([], "unknown")):
            with self.subTest(expected=expected, atoms=atoms):
                facts = [{"id": f"f{i}", "literal": atom} for i, atom in enumerate(atoms)]
                world = logic.Language({"domains": domains, "facts": facts}, lexicon=open_language.lexicon())
                fields = open_language.answer(packet, world)["fields"]
                self.assertEqual(observation.threshold_state(fields), expected)
        for bound in (False, 1.5, 2**63):
            with self.assertRaisesRegex(ValueError, "signed integer"):
                observation.threshold("测量", "误差", "ppm", bound)
        bounded, same_domain = observation.threshold("本次测量", "相对误差", "ppm", 10_000, minimum=0)
        negative = [{"id": "invalid", "literal": ["measured", "本次测量", "相对误差", -1, "ppm"]}]
        peer = logic.Language({"domains": same_domain, "facts": negative}, lexicon=open_language.lexicon())
        sent = open_language.packet(bounded, 77, domains=same_domain)
        self.assertEqual(observation.threshold_state(open_language.answer(sent, peer)["fields"]), "unknown")

    def test_threshold_rejects_incomplete_or_mislabelled_replies(self):
        below = {"bind": {"?side": "below"}, "state": "true"}
        for rows in ([below], [below, below], [below, {"bind": {"?side": []}, "state": "true"}],
                     [below, {"bind": {"?side": "at_or_above"}, "state": []}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                observation.threshold_state({"state": "bindings", "value": {"rows": rows}})

    def test_measured_order_keeps_objects_and_scale_distinct(self):
        claim = observation.measured_order("甲", "乙", "质量", "毫克")
        sent = open_language.packet(claim, 78)
        peer = logic.Language({}, lexicon=open_language.lexicon())
        self.assertEqual(open_language.answer(sent, peer)["fields"]["value"], {"act": "assert"})
        body = observation.measured_order("甲", "乙", "质量", "毫克", ask=True)
        self.assertEqual(body["ask"], claim["claim"])
        wrong = [{"id": "left", "literal": ["measured", "甲", "面积", 3000, "毫克"]},
                 {"id": "right", "literal": ["measured", "乙", "质量", 2000, "毫克"]}]
        local = logic.Language({"facts": wrong}, lexicon=open_language.lexicon())
        self.assertEqual(open_language.answer(open_language.packet(body, 79), local)["fields"]["state"], "unknown")

    def test_baseline_replacements_do_not_count_a_second_copy_of_the_old_sentence(self):
        audit = audit_current()
        repairs = {row["id"]: row for row in audit["baseline_replacements"]}
        self.assertEqual(len(repairs), 8)
        self.assertEqual(audit["counted"], audit["initial_exact"] - len(audit["removed_from_accuracy_count"])
                         + len(audit["requalified"]))
        self.assertEqual(repairs["11-17"]["archived_overreach"]["state"], "true")
        self.assertEqual(repairs["11-17"]["trials"]["archived-overreach"]["received"]["state"], "false")
        self.assertEqual(repairs["12-16"]["trials"]["archived-overreach"]["received"]["state"], "unknown")
