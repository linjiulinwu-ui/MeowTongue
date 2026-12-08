from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import random
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/coverage"
RESULT = ROOT / "experiments/results/coverage-dev60.json"
ARCHIVED_VERSION = "0.2.0.dev60"
FROZEN_SHA256 = "894b49179e04033348b25b33c14fb091b3e8024f365bef9da3eb0a8a3e50909c"


class CoverageArtifactTests(unittest.TestCase):
    def test_frozen_corpus(self):
        raw = (DATA / "corpus.jsonl").read_bytes()
        lock = json.loads((DATA / "corpus.lock.json").read_bytes())
        self.assertEqual(sha256(raw).hexdigest(), FROZEN_SHA256)
        self.assertEqual(lock["sha256"], FROZEN_SHA256)
        self.assertEqual((DATA / "corpus.sha256").read_text().split()[0], FROZEN_SHA256)
        rows = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(len(rows), 240)
        self.assertEqual(len(set(row["id"] for row in rows)), 240)
        self.assertEqual(sorted(Counter(row["domain"] for row in rows).values()), [20] * 12)

    def test_annotations_and_counts(self):
        data = json.loads(RESULT.read_bytes())
        corpus = [json.loads(line) for line in (DATA / "corpus.jsonl").read_bytes().splitlines()]
        annotations = data["annotations"]
        summary = data["summary"]
        self.assertEqual(data["version"], ARCHIVED_VERSION)
        self.assertEqual(data["corpus_sha256"], FROZEN_SHA256)
        self.assertLess(datetime.fromisoformat(data["corpus_locked_at"]),
                        datetime.fromisoformat(data["generated_at"]))
        labels = Counter()
        gaps = Counter()
        domains = {}
        kinds = {}
        trials = 0
        for original, row in zip(corpus, annotations, strict=True):
            with self.subTest(id=original["id"]):
                self.assertEqual({key: row[key] for key in original}, original)
                self.assertTrue(row["rationale"])
                label = row["classification"]
                labels[label] += 1
                self.assertIn(label, ("精确", "有损", "降格", "不可"))
                self.assertIsInstance(row["utterance"], dict)
                exact = label == "精确"
                for dimension, key in ((domains, row["domain"]), (kinds, row["analysis_kind"])):
                    bucket = dimension.setdefault(key, {"total": 0, "exact": 0})
                    bucket["total"] += 1
                    bucket["exact"] += exact
                if exact:
                    self.assertIsNone(row["gap"])
                    self.assertIsNone(row["free_text"])
                    self.assertTrue(row["validation"]["passed"])
                    pairs = row["validation"]["evidence_trials"]
                    self.assertEqual({test["expected"] for test in pairs}, {"true", "false"})
                    for test in pairs:
                        self.assertTrue(test["facts"])
                        self.assertEqual(test["expected"], test["observed"]["state"])
                    trials += len(pairs)
                else:
                    self.assertTrue(row["gap"])
                    gaps[row["gap"]] += 1
        self.assertEqual(labels, Counter(summary["classes"]))
        self.assertEqual(gaps, Counter(dict(summary["gaps"])))
        self.assertEqual(domains, summary["domains"])
        self.assertEqual(kinds, summary["kinds"])
        self.assertEqual(summary["exact_validated"], labels["精确"])
        self.assertEqual(summary["exact_evidence_trials"], trials)
        review = data["second_pass"]
        sample = random.Random(review["seed"]).sample(corpus, 48)
        self.assertEqual({row["id"] for row in sample}, {row["id"] for row in review["rows"]})
        self.assertEqual(review["agreement"], sum(row["first"] == row["second"] for row in review["rows"]))
        self.assertEqual(len(data["recommendations"]), 10)
        for proposal in data["recommendations"]:
            self.assertEqual(len(proposal["examples"]), 3)
            self.assertEqual(proposal["count"], gaps[proposal["gap"]])

    def test_independent_review_covers_same_sample_and_explains_disagreements(self):
        data = json.loads(RESULT.read_bytes())
        review = data["independent_review"]
        raw = (DATA / "independent-review.jsonl").read_bytes()
        originals = {row["id"]: row for row in map(json.loads, raw.splitlines())}
        rows = review["rows"]
        self.assertTrue(review["blind"])
        self.assertTrue(review["separate_annotator"])
        self.assertEqual(review["source_sha256"], sha256(raw).hexdigest())
        self.assertEqual(len(rows), 48)
        self.assertEqual(set(originals), {row["id"] for row in data["second_pass"]["rows"]})
        for row in rows:
            with self.subTest(id=row["id"]):
                self.assertEqual(row["independent"], originals[row["id"]])
                first, second = row["main"], row["independent"]
                self.assertEqual(row["agreement"], first["classification"] == second["classification"])
                self.assertEqual(row["gap_agreement"], first["gap"] == second["gap"])
                self.assertEqual(bool(row["comparison_note"]), not (row["agreement"] and row["gap_agreement"]))
        self.assertEqual(review["agreement"], sum(row["agreement"] for row in rows))
        self.assertEqual(review["binary_agreement"], sum(row["binary_agreement"] for row in rows))
        self.assertEqual(review["class_and_gap_agreement"],
                         sum(row["agreement"] and row["gap_agreement"] for row in rows))
