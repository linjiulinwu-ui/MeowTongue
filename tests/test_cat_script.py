from importlib.resources import files
import json
from pathlib import Path
import tempfile
import unittest

from awlp import cat_script, codec, logic, open_language
from awlp.chat_definitions import Definitions


class CatScriptTests(unittest.TestCase):
    def test_writes_a_real_sentence_in_shared_pictograms(self):
        act = {"claim": ["located", "小猫", "窝"], "act": "assert"}
        inscription = cat_script.encode(act)
        lookup = {row.char: row.key for row in cat_script.signs()}
        self.assertEqual([lookup[char] for char in inscription],
                         ["seal", "map", "act", "assert", "claim", "list", "located", "小猫", "窝", "end", "end"])
        self.assertEqual(cat_script.decode(" \n".join(inscription)), act)

    def test_all_relations_speech_acts_and_operators_have_distinct_signs(self):
        rows = cat_script.signs()
        self.assertEqual(len({s.char for s in rows}), len(rows))
        self.assertEqual({s.key: s.roles for s in rows if s.kind == "relation"},
                         {n: r.roles for n, r in open_language.lexicon().entries.items()})
        keys = {row.key for row in rows if row.kind == "word"}
        self.assertLessEqual(set(open_language.ACTS) | logic.Reserved | logic.Arithmetic.keys(), keys)
        for row in rows:
            if row.kind in ("relation", "word"):
                with self.subTest(key=row.key):
                    self.assertEqual(cat_script.encode(row.key)[1:], row.char)
                    self.assertEqual(cat_script.decode(cat_script.encode(row.key)), row.key)

    def test_new_multilingual_names_and_values_are_lossless(self):
        value = {"空": "", "新物件☃": [None, True, False, "true", "false", "  三\n猫🐾", "́é", "猫",
                                  -2**63, 2**63 - 1, -0.0, 0.125, 1e-100, 1.25e20, 5e-324],
                 "嵌套": [[], {}, {"act": "define", "é": "日本語", "é": "한국어"}]}
        inscription = cat_script.encode(value)
        self.assertTrue(all(0xE000 <= ord(char) <= 0xF8FF for char in inscription))
        restored = cat_script.decode(inscription)
        self.assertEqual(json.dumps(restored, sort_keys=True), json.dumps(value, sort_keys=True))

    def test_bad_spelling_and_duplicate_fields_are_rejected(self):
        marks = {row.key: row.char for row in cat_script.signs() if row.kind == "mark"}
        _, field = cat_script.encode("claim")
        bad = ("", "1", cat_script.encode("小猫") + "X", cat_script.encode({})[:-1],
               marks["seal"] + marks["literal"] + "X" + marks["end"],
               marks["seal"] + marks["map"] + (field + marks["null"]) * 2 + marks["end"],
               marks["seal"] + marks["list"] * 25 + marks["null"] + marks["end"] * 25,
               cat_script.encode("小猫") + "\u200b")
        for value in bad:
            with self.assertRaises(ValueError):
                cat_script.decode(value)
        for value in (float("inf"), float("nan"), "\ud800", 2**63, "x" * cat_script.MAX_GLYPHS):
            with self.assertRaises(ValueError):
                cat_script.encode(value)

    def test_full_act_corpus_uses_existing_awlp_packet_and_logic(self):
        open_codebook = open_language.lexicon()
        common = {"domains": {"猫们": ["小猫"]}, "facts": [
            {"id": "seen_at_home", "literal": ["located", "小猫", "窝"]},
            {"id": "dry_home", "literal": ["not", ["wet", "窝"]]},
            {"id": "rain_seen", "literal": ["weather_at", "雨", "庭院"]},
        ]}
        knowledge = logic.Language(common, lexicon=open_codebook)
        source = Path(__file__).resolve().parents[1] / "examples/language/meowscript-demo.json"
        acts = json.loads(source.read_text(encoding="utf-8"))
        claim = ["located", "小猫", "窝"]
        acts.extend({"act": kind, "claim": claim} for kind in ("challenge", "correct"))
        acts.extend(({"act": "report", "claim": claim, "source": "铃铛日志"},
                     {"act": "clarify", "detail": "问的是哪只猫？"},
                     {"act": "propose", "goal": claim, "when": ["wet", "庭院"]}))
        self.assertEqual({act["act"] for act in acts}, set(open_language.ACTS))
        catalog = Definitions()
        for index, act in enumerate(acts, 1):
            restored = cat_script.decode(cat_script.encode(act))
            self.assertEqual(restored, act)
            dependencies = catalog.required(restored)
            envelope = open_language.packet(restored, index, domains=common["domains"], context=index - 1,
                                            shared_definitions=dependencies)
            self.assertEqual(codec.decode(codec.encode(envelope))["fields"]["value"], act)
            response = open_language.answer(envelope, knowledge, shared_definitions=dependencies)
            if restored["act"] == "ask":
                self.assertEqual(response["fields"]["state"], "true")
            if restored["act"] == "define":
                self.assertEqual(response["fields"]["state"], "definition-checked")
                catalog.confirm(restored)

    def test_cli_exports_font_and_round_trips_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            original, manuscript, result, font = (base / name for name in ("in.json", "text.meow", "out.json", "font.otf"))
            original.write_text('{"act":"ask","ask":["wet","猫"]}', encoding="utf-8")
            cat_script.main(["encode", str(original), str(manuscript)])
            cat_script.main(["decode", str(manuscript), str(result)])
            cat_script.main(["font", str(font)])
            self.assertEqual(json.loads(original.read_bytes()), json.loads(result.read_bytes()))
            self.assertEqual(font.read_bytes(), files("awlp").joinpath("assets/AWLP-Meowscript.otf").read_bytes())
            self.assertEqual(font.read_bytes()[:4], b"OTTO")
