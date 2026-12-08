import json
from pathlib import Path
import tempfile
import unittest

from awlp.lexicon import FIELD, Lexicon
from awlp.logic import Language
from awlp.logic_exchange import answer
from awlp.logic_syntax import question
from awlp.meow_compact import read_compact, write_compact

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/logic/everyday-lexicon.json"


class LexiconTests(unittest.TestCase):
    def test_named_roles_preserve_direction_and_survive_wav(self):
        lexicon = Lexicon.read(EXAMPLE)
        named = question("可达(destination=lab, start=hub)", 8, lexicon=lexicon)
        positional = question("reachable(hub, lab)", 8, lexicon=lexicon)
        self.assertEqual(named, positional)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "question.wav")
            write_compact(named, path)
            heard = read_compact(path)
        self.assertEqual(heard, positional)
        knowledge = Language({"facts": [{"id": "route", "literal": ["reachable", "hub", "lab"]}]},
                             lexicon=lexicon)
        self.assertEqual(answer(heard, knowledge)["fields"]["state"], "true")
        reverse = question("可达(start=lab, destination=hub)", 9, lexicon=lexicon)
        self.assertEqual(answer(reverse, knowledge)["fields"]["state"], "unknown")

    def test_lexicon_id_ignores_object_order_but_rejects_semantic_drift(self):
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        lexicon = Lexicon(spec)
        self.assertEqual(Lexicon(dict(reversed(list(spec.items())))).fingerprint, lexicon.fingerprint)
        packet = question("关闭(lab)", 8, lexicon=lexicon)
        self.assertEqual(packet["fields"][FIELD], lexicon.fingerprint)
        self.assertEqual(answer(packet, Language({}))["fields"]["detail"], "lexicon-required")
        spec["words"]["closed"]["meaning"] = "The shop will close tomorrow."
        changed = Lexicon(spec)
        self.assertEqual(answer(packet, Language({}, lexicon=changed))["fields"]["detail"], "lexicon-mismatch")

    def test_ambiguous_alias_or_conflicting_local_signatures(self):
        lexicon = Lexicon.read(EXAMPLE)
        with self.assertRaisesRegex(ValueError, "conflicts"):
            Language({"predicates": {"reachable": 1}}, lexicon=lexicon)
        with self.assertRaisesRegex(ValueError, "exactly these roles"):
            question("可达(origin=hub, destination=lab)", 2, lexicon=lexicon)
        spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        spec["words"]["closed"]["aliases"].append("位于")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            Lexicon(spec)
