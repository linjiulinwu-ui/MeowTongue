import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.translation_review import assemble, pack, render, restore, staged_holds


def sense(number, kind="n", parent="oewn-00000100-n"):
    return {"id": f"oewn-{number:08}-{kind}", "pos": kind, "lemma": f"source {number}",
            "definition": f"separate meaning {number}", "parent_id": parent,
            "parent_definition": "a common parent definition", "example_parent_label": "共同类别"}


class TranslationReviewTests(unittest.TestCase):
    def test_resume_on_newer_baseline_reuses_only_pinned_staged_holds(self):
        first, second, pending = (sense(number)["id"] for number in (1, 2, 3))
        record = {"version": "0.2.0.dev107", "source_sha256": "source",
                  "held": {first: "missing distinction"}, "input_conflicts": {second: {"reason": "duplicate"}},
                  "staged": {"n": 1}}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            source_ids = {first, second, pending}
            self.assertEqual(staged_holds([path], "source", source_ids, "dev108"), {first, second})
            with self.assertRaisesRegex(ValueError, "another source"):
                staged_holds([path], "other", source_ids, "dev108")
            with self.assertRaisesRegex(ValueError, "later baseline"):
                staged_holds([path], "source", source_ids, "dev106")
            with self.assertRaisesRegex(ValueError, "outside the pinned source"):
                staged_holds([path], "source", {pending}, "dev108")

    def test_source_evidence_survives_shared_parent_projection(self):
        source = [sense(1), sense(2, parent="oewn-00000200-n"), sense(3)]
        packets = pack(source, [0, 1, 2], 2)
        first, prompt = packets[0]
        self.assertEqual(first["offsets"], [0, 2])
        self.assertEqual(prompt.count("a common parent definition"), 1)
        self.assertNotIn(source[0]["id"], prompt)
        self.assertEqual(restore(first, prompt), [source[0], source[2]])
        self.assertEqual(restore(*packets[1]), [source[1]])

    def test_budget_splits_requests_without_dropping_rows(self):
        source = [sense(1), sense(2), sense(3)]
        budget = len(render(source, [0])[1]) + 1
        packets = pack(source, [0, 1, 2], 3, len, budget)
        self.assertEqual([entry["offsets"] for entry, _ in packets], [[0], [1], [2]])
        self.assertTrue(all(len(prompt) <= budget for _, prompt in packets))
        with self.assertRaisesRegex(ValueError, "smaller than one"):
            pack(source, [0], 3, len, 10)

    def test_resume_combines_overlapping_plans_with_disjoint_replies(self):
        from experiments.translation_review import checksum

        source = [sense(1), sense(2), sense(3, "v")]
        first, first_text = render(source, [0, 1])
        second, second_text = render(source, [1])
        third, third_text = render(source, [2])
        manifest = [{**entry, "prompt_sha256": checksum(prompt.encode())}
                    for entry, prompt in ((first, first_text), (second, second_text), (third, third_text))]
        replies = [{"packet": first["id"], "approve": [[0, "源词", "逐项核过的词义", "不同于第二条"]]},
                   {"packet": second["id"], "hold": [[0, "需要补足词义范围"]]},
                   {"packet": third["id"], "approve": [[0, "掀起", "把原先低放的对象抬起", "区别于平移", "agent,patient"]]}]
        staged, held = assemble(source, manifest, replies, set())
        self.assertEqual(staged["n"][0]["source_parent"], source[0]["parent_id"])
        self.assertEqual(staged["v"][0]["roles"], "agent,patient")
        self.assertEqual(held, {source[1]["id"]: "需要补足词义范围"})
        with self.assertRaisesRegex(ValueError, "reviewed twice"):
            assemble(source, manifest, [*replies, {"packet": first["id"], "hold": [[1, "重复决定"]]}], set())
        with self.assertRaisesRegex(ValueError, "duplicate label"):
            assemble(source, manifest, replies, {"源词"})
        manifest[0]["prompt_sha256"] = "tampered"
        with self.assertRaisesRegex(ValueError, "pinned source"):
            assemble(source, manifest, replies, set())

    def test_conflict_mode_stages_unrelated_rows_and_preserves_the_failed_source(self):
        from experiments.translation_review import checksum

        source = [sense(1), sense(2), sense(3)]
        packet, prompt = render(source, [0, 1, 2])
        manifest = [{**packet, "prompt_sha256": checksum(prompt.encode())}]
        responses = [{"packet": packet["id"], "approve": [
            [0, "舊詞", "此行与词表冲突", "说明独立义项"],
            [1, "异义", "候选的第二个解释", "区别于首行"],
            [2, "专词", "受来源限制的词义", "区别于宽泛说法"],
        ]}]
        conflicts = {}

        def check(row, kind):
            if row["sense"] == source[2]["id"]:
                raise ValueError("source conflict")

        staged, _ = assemble(source, manifest, responses, {"旧词"}, check=check, conflicts=conflicts,
                             normalize=lambda label: label.translate(str.maketrans({"舊": "旧", "詞": "词"})))
        self.assertEqual([row["sense"] for row in staged["n"]], [source[1]["id"]])
        self.assertEqual(set(conflicts), {source[0]["id"], source[2]["id"]})
