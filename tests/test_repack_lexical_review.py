import unittest

from experiments.lexical_review_packets import pack
from experiments.repack_lexical_review import evidence, regroup, render, restore


class RepackLexicalReviewTests(unittest.TestCase):
    def setUp(self):
        first = {"sense": "reference-a", "label": "叶片", "gloss": "叶形部分",
                 "source_definition": "flat leaf"}
        second = {"sense": "reference-b", "label": "岩块", "gloss": "岩石块",
                  "source_definition": "rock fragment"}
        self.rows = [
            {"sense": "candidate-a", "label": "树叶", "gloss": "树的叶子", "contrast": "区别于叶片",
             "source_definition": "the leaf of a tree", "comparisons": [first, second]},
            {"sense": "candidate-b", "label": "碎石", "gloss": "碎成小粒的石块",
             "source_definition": "small pieces of stone", "comparisons": [second]},
            {"sense": "candidate-c", "label": "叶面", "gloss": "叶的表面",
             "source_definition": "leaf surface", "comparisons": [first]},
        ]

    def test_shared_references_round_trip_with_original_order(self):
        packets = [pack([row]) for row in self.rows]
        original = evidence(packets)
        grouped = regroup(original, 2)
        self.assertEqual(sum(len(packet["references"]) for packet in grouped), 3)
        self.assertEqual(len(grouped), 2)
        restored = []
        for packet in grouped:
            prompt, index = render(packet)
            self.assertNotIn("candidate-", prompt)
            self.assertNotIn("reference-", prompt)
            restored.append(restore(prompt, index, {key: packet[key] for key in
                                                    ("candidate_columns", "reference_columns")}))
        self.assertEqual(evidence(restored), original)

    def test_restore_rejects_sidecar_for_different_prompt(self):
        original, wrong = [render(pack([row])) for row in self.rows[:2]]
        with self.assertRaisesRegex(ValueError, "row index do not match"):
            restore(original[0], wrong[1], {})

    def test_evidence_rejects_duplicate_and_negative_pointer(self):
        packet = pack(self.rows)
        with self.assertRaisesRegex(ValueError, "duplicate candidate ID"):
            evidence([packet, packet])
        packet["candidates"][0][-1] = [-1]
        with self.assertRaisesRegex(ValueError, "invalid reference"):
            evidence([packet])
