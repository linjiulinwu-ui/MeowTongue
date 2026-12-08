import unittest

from awlp import attitude, cat_script, codec, logic, open_language


class AttitudeTests(unittest.TestCase):
    def test_three_attitudes_recover_their_original_proposition(self):
        content = ["not", ["happens", "出发事件"]]
        for stance, record, utterance in (("belief", None, None), ("suspicion", "疑问甲", None),
                                           ("prior-belief", "想法甲", "发话甲")):
            with self.subTest(stance=stance):
                body = attitude.assertion("小禾", content, stance, record=record, utterance=utterance)
                packet = open_language.packet(body, 73)
                for recovered in (codec.decode(codec.encode(packet)), cat_script.decode(cat_script.encode(packet))):
                    value = attitude.read_assertion(recovered["fields"]["value"])
                    self.assertEqual(value, {"holder": "小禾", "content": content, "stance": stance,
                                             "record": record, "utterance": utterance})

    def test_belief_and_content_use_independent_evidence(self):
        proposition = ["happens", "出发事件"]
        belief = attitude.assertion("小禾", proposition)["claim"]
        knowledge = logic.Language({"facts": [{"id": "belief", "literal": belief},
                                               {"id": "contrary", "literal": ["not", proposition]}]},
                                   lexicon=open_language.lexicon())
        self.assertEqual(knowledge.query(belief)["state"], "true")
        self.assertEqual(knowledge.query(proposition)["state"], "false")
        other = attitude.assertion("小禾", ["not", proposition])["claim"]
        self.assertEqual(knowledge.query(other)["state"], "unknown")

    def test_inconsistent_stance_record_and_noncanonical_quote_are_rejected(self):
        proposition = ["happens", "出发事件"]
        prior = attitude.assertion("小禾", proposition, "prior-belief", record="想法甲", utterance="发话甲")
        prior["claim"][-1][1] = "想法乙"
        with self.assertRaises(ValueError):
            attitude.read_assertion(prior)
        belief = attitude.assertion("小禾", proposition)
        belief["claim"][-1] += " "
        with self.assertRaises(ValueError):
            attitude.read_assertion(belief)

    def test_unbound_quote_or_unanchored_prior_belief_is_rejected(self):
        with self.assertRaises(ValueError):
            attitude.assertion("小禾", ["happens", "?unknown"])
        with self.assertRaises(ValueError):
            attitude.assertion("小禾", ["happens", "出发事件"], "prior-belief", record="想法甲")
