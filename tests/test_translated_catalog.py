from contextlib import closing
import csv
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from awlp import omw, wordnet
from experiments import produce_cat_actions, produce_cat_words
from experiments.inventory_checkpoint import TRANSLATION_FIELDS, source_definition


NOUN = "oewn-00009101-n"
VERB = "oewn-00009102-v"
PARENT = "oewn-00009103-n"
VERB_PARENT = "oewn-00009104-v"


class TranslatedCatalogTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "lexicon.sqlite"
        omw_chinese = next(item for item in omw.SOURCES if item.language == "cmn-Hans")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(wordnet.SCHEMA)
            db.executemany("insert into metadata values (?, ?)", [("edition", wordnet.EDITION),
                           ("source_sha256", wordnet.SOURCE_SHA256)])
            db.execute("insert into omw_source values (?, ?, ?)",
                       (omw_chinese.language, omw_chinese.package, omw_chinese.sha256))
            db.executemany("insert into concept values (?, ?, ?)", [
                (NOUN, "n", "an edged block"), (VERB, "v", "close with a clamp"),
                (PARENT, "n", "a piece of solid material"), (VERB_PARENT, "v", "make fast")])
            db.executemany("insert into spelling values (?, ?, ?)", [("block", "block", NOUN), ("clamp", "clamp", VERB)])
            db.executemany("insert into parent values (?, ?)", [(NOUN, PARENT), (VERB, VERB_PARENT)])
            db.execute("insert into localized values ('cmn-Hans', '材料', '材料', ?)", (PARENT,))
        self.noun = {"label": "带棱方块", "sense": NOUN, "gloss": "边缘起棱的一块材料", "source_lemma": "block",
                     "source_definition": "an edged block", "source_parent": PARENT,
                     "source_parent_definition": "a piece of solid material", "contrast": "圆球没有这样的棱。"}
        self.action = {"label": "夹具夹紧", "sense": VERB, "roles": "agent,patient", "gloss": "用夹具夹牢物件",
                       "source_lemma": "clamp", "source_definition": "close with a clamp", "source_parent": VERB_PARENT,
                       "source_parent_definition": "make fast", "contrast": "把螺丝旋紧属于另一种紧固。"}

    def write(self, row: dict, fields: list[str]) -> Path:
        file = self.path.with_suffix(".tsv")
        with file.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fields, delimiter="\t")
            writer.writeheader()
            writer.writerow(row)
        return file

    def test_normal_generators_admit_both_kinds_without_altering_wire_terms(self):
        with closing(wordnet.WordNet(self.path)) as index:
            noun_file = self.write(self.noun, ["label", "sense", "gloss", *TRANSLATION_FIELDS])
            nouns, reviews = produce_cat_words.reviewed([noun_file], self.path, index)
            self.assertEqual(reviews, [self.noun])
            self.assertEqual(nouns.lookup("带棱方块").parent, PARENT)
            action_file = self.write(self.action, ["label", "sense", "roles", "gloss", *TRANSLATION_FIELDS])
            actions, reviews = produce_cat_actions.reviewed([action_file], index, set())
            self.assertEqual(reviews, [self.action])
            packet = actions.clause("夹具夹紧", "事件", "甲", patient="所指对象")
            self.assertIn(["instance_of", "事件", VERB], packet["fields"]["value"]["ask"])

    def test_lemma_parent_definition_and_contrast_are_checked(self):
        with closing(wordnet.WordNet(self.path)) as index:
            for field, value in (("source_lemma", "clamp"), ("source_definition", "other meaning"),
                                 ("source_parent", VERB_PARENT), ("source_parent", ""),
                                 ("source_parent_definition", ""), ("contrast", self.noun["gloss"])):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    source_definition(self.noun | {field: value}, "n", index)

    def test_existing_chinese_labels_or_mappings_cannot_enter_as_new_translations(self):
        with closing(wordnet.WordNet(self.path)) as index, self.assertRaisesRegex(ValueError, "existing Chinese"):
            source_definition(self.noun | {"label": "材料"}, "n", index)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("insert into localized values ('cmn-Hans', '方块', '方块', ?)", (NOUN,))
        with closing(wordnet.WordNet(self.path)) as index, self.assertRaisesRegex(ValueError, "existing Chinese"):
            source_definition(self.noun, "n", index)
