from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from awlp import cat_script, cat_voice, codec, logic, noun_lexicon as lex, open_language
from experiments import language_progress, produce_cat_words
from experiments.inventory_checkpoint import source_definition


class NounLexiconTests(unittest.TestCase):
    def setUp(self):
        self.whale = lex.Noun("蓝鲸", "oewn-02067469-n", "oewn-02065397-n")
        self.catalog = lex.Nouns([self.whale])

    def test_semantic_entry_visible_in_written_and_acoustic_frames(self):
        packet = self.catalog.question("蓝鲸", ident=57)
        restored = cat_script.decode(cat_script.encode(packet))
        self.assertEqual(codec.encode(restored), codec.encode(packet))
        with tempfile.TemporaryDirectory() as folder:
            sound = Path(folder) / "blue-whale.wav"
            cat_voice.compile_score(restored).write(sound)
            decoder = cat_voice.read(sound)
        self.assertEqual(codec.encode(decoder), codec.encode(packet))
        knowledge = logic.Language({}, lexicon=open_language.lexicon())
        response = open_language.answer(decoder, knowledge)
        self.assertEqual(response["fields"]["state"], "unknown")
        self.assertEqual(decoder["fields"]["value"]["ask"], ["oewn_kind_of", self.whale.sense, self.whale.parent])

    def test_catalog_requires_unique_source_meanings(self):
        with self.assertRaisesRegex(ValueError, "synonymous"):
            lex.Nouns([self.whale, lex.Noun("蓝色巨鲸", self.whale.sense, self.whale.parent)])
        with self.assertRaisesRegex(ValueError, "reflexive"):
            lex.Noun("蓝鲸", self.whale.sense, self.whale.sense)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.catalog.question("蓝鲸", "未入库的类别")
        changed = self.catalog.to_json()
        changed["source"]["edition"] = "unverified"
        with self.assertRaisesRegex(ValueError, "pinned"):
            lex.Nouns.from_json(changed)

    def test_qualified_noun_pins_alternatives_and_cannot_steal_a_source_label(self):
        left, right = "oewn-03487606-n", "oewn-03821934-n"
        parent = "oewn-03983607-n"
        candidates = [{"id": left, "part_of_speech": "n", "definition": "clock hand"},
                      {"id": right, "part_of_speech": "n", "definition": "meter needle"}]
        with tempfile.TemporaryDirectory() as folder, patch("awlp.wordnet.WordNet") as index:
            path = Path(folder) / "source.db"
            with sqlite3.connect(path) as db:
                db.executescript("create table concept(id text, pos text, definition text);"
                                 "create table parent(child text, parent text);")
                db.execute("insert into concept values (?, 'n', 'indicator')", (parent,))
                db.execute("insert into parent values (?, ?)", (left, parent))
            db.close()
            dictionary = index.return_value
            dictionary.evidence.return_value = None
            translations = {"指针": candidates}
            dictionary.lookup.side_effect = lambda label, **kwargs: translations.get(label, [])
            shard = path.with_suffix(".tsv")
            header = "label\tsense\tgloss\tsource_label\tsource_alternatives\tcontrast\n"
            line = f"钟表指针\t{left}\t钟表表盘上指示时刻的针\t指针\t{json.dumps([left, right])}\t仪表指针显示读数\n"
            shard.write_text(header + line, encoding="utf-8")
            glossary, rows = produce_cat_words.reviewed([shard], path, dictionary)
            self.assertEqual(glossary.lookup("钟表指针").sense, left)
            self.assertEqual(source_definition(rows[0], "n", dictionary), "clock hand")
            self.assertEqual(rows[0]["source_alternatives"], [left, right])
            dictionary.evidence.side_effect = lambda atom: (
                frozenset(f"oewn2025:{sense}" for sense in (left, parent))
                if atom == ("oewn_kind_of", left, parent) else None
            )
            audited = produce_cat_words.audit(glossary, rows, dictionary, path.parent)
            self.assertEqual(audited["pcm_sample"][0]["source_definition"], "clock hand")
            with self.assertRaisesRegex(ValueError, "pinned alternatives"):
                source_definition({**rows[0], "source_alternatives": [left]}, "n", dictionary)
            with self.assertRaisesRegex(ValueError, "source sense held"):
                source_definition({**rows[0], "label": "新名", "sense": "oewn-06627082-n"}, "n", dictionary)
            translations["钟表指针"] = [candidates[1]]
            with self.assertRaisesRegex(ValueError, "already has a different"):
                produce_cat_words.reviewed([shard], path, dictionary)
            shard.write_text(f"label\tsense\tgloss\n指针\t{left}\t钟表上指示时刻的针\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "mapping changed"):
                produce_cat_words.reviewed([shard], path, dictionary)

    def test_explicit_category_resolves_its_own_stable_sense(self):
        other = lex.Noun("鲸鱼", "oewn-02065397-n", "oewn-01864419-n")
        loaded = lex.Nouns.from_json(json.loads(json.dumps(lex.Nouns([self.whale, other]).to_json())))
        self.assertEqual(loaded.lookup("鲸鱼"), other)
        self.assertEqual(loaded.question("蓝鲸", "鲸鱼")["fields"]["value"]["ask"][-1], other.sense)

    def test_witness_needs_type_evidence_on_the_same_entity(self):
        packet, domains = self.catalog.witness("蓝鲸", "水族馆", ["玩具甲", "鲸乙"], relation="contains")
        facts = [{"id": "toy-location", "literal": ["contains", "水族馆", "玩具甲"]},
                 {"id": "different-individual", "literal": ["instance_of", "鲸乙", self.whale.sense]}]

        def evaluate() -> str:
            program = logic.Language({"domains": domains, "facts": facts}, lexicon=open_language.lexicon())
            return open_language.answer(packet, program)["fields"]["state"]

        self.assertEqual(evaluate(), "unknown")
        facts.append({"id": "real-location", "literal": ["contains", "水族馆", "鲸乙"]})
        self.assertEqual(evaluate(), "true")
        with self.assertRaises(ValueError):
            self.catalog.witness("蓝鲸", "水族馆", [])

    def test_count_does_not_count_one_object_twice_when_two_types_fit(self):
        whale = lex.Noun("鲸鱼", self.whale.parent, "oewn-01864419-n")
        catalog = lex.Nouns([self.whale, whale])
        packet, domains = catalog.count("鲸鱼", "水族馆", ["甲", "甲", "乙"], relation="contains", at_least=2,
                                        categories=["蓝鲸", "鲸鱼", "蓝鲸"])
        self.assertEqual(domains, {"witnesses": ["乙", "甲"], "witness_types": [self.whale.sense]})
        decoded = cat_script.decode(cat_script.encode(codec.decode(codec.encode(packet))))
        self.assertEqual(decoded, packet)
        observations = [["contains", "水族馆", "甲"], ["instance_of", "甲", whale.sense],
                        ["instance_of", "甲", self.whale.sense], ["oewn_kind_of", self.whale.sense, whale.sense],
                        ["instance_of", "乙", self.whale.sense]]
        second = ["contains", "水族馆", "乙"]
        for expected, additions in (("unknown", []), ("true", [second]), ("false", [["not", second]]),
                                    ("both", [second, ["not", second]])):
            facts = [{"id": f"f{i}", "literal": atom} for i, atom in enumerate([*observations, *additions])]
            world = logic.Language({"domains": domains, "facts": facts}, lexicon=open_language.lexicon())
            self.assertEqual(open_language.answer(decoded, world)["fields"]["state"], expected)
        with self.assertRaises(ValueError):
            catalog.count("鲸鱼", "水族馆", ["甲"], at_least=-1)

    def test_exact_and_upper_bounds_preserve_missing_and_conflicting_evidence(self):
        first = [{"id": "inside-a", "literal": ["contains", "馆", "甲"]},
                 {"id": "type-a", "literal": ["instance_of", "甲", self.whale.sense]},
                 {"id": "type-b", "literal": ["instance_of", "乙", self.whale.sense]}]
        second = ["contains", "馆", "乙"]
        for option, operation in (("at_most", "count.atmost"), ("exactly", "count.exactly")):
            packet, domains = self.catalog.count("蓝鲸", "馆", ["甲", "乙"], relation="contains", **{option: 1})
            self.assertEqual(packet["fields"]["value"]["ask"][:2], [operation, 1])
            self.assertEqual(cat_script.decode(cat_script.encode(packet)), packet)
            for expected, facts in (("unknown", []), ("false", [second]), ("true", [["not", second]]),
                                    ("both", [second, ["not", second]])):
                with self.subTest(option=option, expected=expected):
                    local = [*first, *({"id": f"case-{i}", "literal": atom} for i, atom in enumerate(facts))]
                    world = logic.Language({"domains": domains, "facts": local}, lexicon=open_language.lexicon())
                    value = open_language.answer(packet, world)["fields"]["value"]
                    self.assertEqual(value["state"], expected)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.catalog.count("蓝鲸", "馆", ["甲"], at_least=0, at_most=2)

    def previous(self, base: int, gates: set[int]) -> tuple[dict, list[dict]]:
        reviews = [{"label": self.whale.label, "sense": self.whale.sense, "gloss": "一种大型须鲸"}]
        old = {"noun_audit": {"terms": [{**self.catalog.to_json()["entries"][0],
                                         "states": ["true", "unknown", "unknown", "both", "false"]}]},
               "catalog_sha256": sha256(produce_cat_words._plain(self.catalog.to_json())).hexdigest(),
               "base_count": base, "reviewed_senses": reviews,
               "volume": language_progress.progress(base + 1, 100, gates)}
        return old, reviews

    def test_new_batch_preserves_previous_meanings_and_stops_at_next_gate(self):
        other = lex.Noun("鲸鱼", "oewn-02065397-n", "oewn-01864419-n")
        more = lex.Noun("哺乳动物", "oewn-01864419-n", "oewn-00015388-n")
        with patch.object(produce_cat_words, "DICTIONARY_REFERENCE", 100), \
             patch.object(produce_cat_words, "GATE_SIZE", 10), \
             patch.object(language_progress, "DICTIONARY_REFERENCE", 100):
            old, reviews = self.previous(8, set())
            catalog = lex.Nouns([self.whale, other])
            added = [*reviews, {"label": other.label, "sense": other.sense, "gloss": "大型鲸类哺乳动物"}]
            self.assertEqual(produce_cat_words.gate_plan(old, 8, catalog, added)["new_gate"], 10)
            with self.assertRaisesRegex(ValueError, "rewrite"):
                produce_cat_words.gate_plan(old, 8, catalog, [{**reviews[0], "gloss": "new"}, added[1]])
            with self.assertRaisesRegex(ValueError, "exactly 10"):
                produce_cat_words.gate_plan(old, 8, lex.Nouns([self.whale, other, more]), added)

    def test_previous_gate_is_carried_when_generating_for_the_next_gate(self):
        other = lex.Noun("鲸鱼", "oewn-02065397-n", "oewn-01864419-n")
        with patch.object(produce_cat_words, "DICTIONARY_REFERENCE", 100), \
             patch.object(produce_cat_words, "GATE_SIZE", 10), \
             patch.object(language_progress, "DICTIONARY_REFERENCE", 100):
            old, reviews = self.previous(9, {10})
            catalog = lex.Nouns([self.whale, other])
            result = produce_cat_words.gate_plan(old, 9, catalog, reviews)
        self.assertEqual(result, {"previous_count": 10, "next_boundary": 20, "carry_gates": [10], "new_gate": None})

    def test_nouns_resume_from_a_checkpoint_previously_reached_with_actions(self):
        other = lex.Noun("鲸鱼", "oewn-02065397-n", "oewn-01864419-n")
        extra = lex.Noun("哺乳动物", "oewn-01864419-n", "oewn-00015388-n")
        with patch.object(produce_cat_words, "DICTIONARY_REFERENCE", 100), \
             patch.object(produce_cat_words, "GATE_SIZE", 10), \
             patch.object(language_progress, "DICTIONARY_REFERENCE", 100):
            old, reviews = self.previous(8, set())
            catalog = lex.Nouns([self.whale, other, extra])
            added = [*reviews, {"label": other.label, "sense": other.sense, "gloss": "鲸科动物"},
                     {"label": extra.label, "sense": extra.sense, "gloss": "兽类动物"}]
            with self.assertRaisesRegex(ValueError, "exactly 10"):
                produce_cat_words.gate_plan(old, 8, catalog, added)
            with self.assertRaisesRegex(ValueError, "consistent checkpoint"):
                produce_cat_words.gate_plan(old, 8, catalog, added, previous_inventory=(10, set()))
            self.assertEqual(produce_cat_words.gate_plan(old, 8, catalog, added, previous_inventory=(10, {10})),
                             {"previous_count": 10, "next_boundary": 20, "carry_gates": [10], "new_gate": None})

    def test_previous_gloss_can_only_change_with_a_matching_revision(self):
        previous, raw = self.previous(8, set())
        edit = {"label": self.whale.label, "sense": self.whale.sense, "before": raw[0]["gloss"],
                "after": "大型须鲸，体色通常呈蓝灰色", "reason": "区分其它大型须鲸"}
        corrected = produce_cat_words.revise_glosses(raw, [edit], require_all=True)
        self.assertEqual(corrected, [{**raw[0], "gloss": edit["after"]}])
        self.assertEqual(raw, previous["reviewed_senses"])
        self.assertEqual(produce_cat_words.revise_glosses(corrected, [edit]), corrected)
        with patch.object(language_progress, "DICTIONARY_REFERENCE", 100):
            produce_cat_words.gate_plan(previous, 8, self.catalog, corrected, [edit])
            with self.assertRaisesRegex(ValueError, "rewrite"):
                produce_cat_words.gate_plan(previous, 8, self.catalog, corrected)
        with self.assertRaisesRegex(ValueError, "does not match"):
            produce_cat_words.revise_glosses(raw, [{**edit, "label": "另一种鲸"}], require_all=True)


class LanguageProgressTests(unittest.TestCase):
    def test_incomplete_inventory_keeps_the_existing_verified_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            options = ("noun-catalog", "noun-report", "action-catalog", "action-report")
            outputs = [root / f"{option}.json" for option in options]
            verified = root / "summary.json"
            verified.write_text("previous verified result", encoding="utf-8")
            command = ["--work", str(root / "scratch"), "--out", str(verified)]
            for option, path in zip(options, outputs, strict=True):
                command.extend([f"--{option}", str(path)])
            for missing in ((0,), (1,), (2,), (3,), (0, 1), (2, 3), (0, 1, 2, 3)):
                with self.subTest(missing=missing):
                    for index, path in enumerate(outputs):
                        if index in missing:
                            path.unlink(missing_ok=True)
                        else:
                            path.write_text("{}", encoding="utf-8")
                    stdout, stderr = StringIO(), StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                        language_progress.main(command)
                    self.assertEqual(error.exception.code, 2)
                    for index in missing:
                        self.assertIn(str(outputs[index]), stderr.getvalue())
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertEqual(verified.read_text(encoding="utf-8"), "previous verified result")
                    self.assertFalse((root / "scratch").exists())
