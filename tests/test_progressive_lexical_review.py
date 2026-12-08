import unittest

from experiments.progressive_lexical_review import expand, select_references, visible_references


class ProgressiveLexicalReviewTests(unittest.TestCase):
    def setUp(self):
        self.packet = {
            "candidate_columns": ["sense", "label", "gloss", "source_definition",
                                  "parent_definition", "contrast", "roles", "references"],
            "reference_columns": ["sense", "label", "gloss", "source_definition"],
            "references": [
                ["a", "叶片", "叶形部分", "flat leaf"],
                ["b", "石块", "岩石的一块", "piece of rock"],
                ["c", "木桩", "插入地面的木段", "wooden stake driven into the ground"],
            ],
            "candidates": [
                ["x", "树叶", "树上的叶", "leaf growing on a tree", "plant part", None, None, [0, 1, 2]],
                ["y", "木桩", "施工地上的木桩", "wooden stake driven into the ground",
                 "stake", "区别于界桩", None, [0, 1, 2]],
            ],
        }

    def test_keeps_candidate_evidence_and_high_priority_later_reference(self):
        reduced = select_references(self.packet, minimum=1, threshold=0.72)
        self.assertEqual(visible_references([reduced]), {"x": ["a"], "y": ["a", "c"]})
        self.assertEqual([row[:-1] for row in reduced["candidates"]],
                         [row[:-1] for row in self.packet["candidates"]])

    def test_expansion_recovers_original_evidence_and_reference_order(self):
        output = expand([self.packet], ["y"])
        self.assertEqual(output[0]["candidates"], [self.packet["candidates"][1]])
        self.assertEqual(output[0]["references"], self.packet["references"])
        self.assertEqual(visible_references(output), {"y": ["a", "b", "c"]})

    def test_expansion_disallows_unknown_senses(self):
        with self.assertRaisesRegex(ValueError, "unrecognized candidate IDs: z"):
            expand([self.packet], ["x", "z"])
