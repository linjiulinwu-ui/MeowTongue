import json
from pathlib import Path
import tempfile
import unittest

import msgspec

from awlp import codec, logic_wire
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_exchange import DOMAIN_FIELD, answer, fingerprint_domains
from awlp.logic_syntax import question
from awlp.meow_compact import RHYTHM, QUESTION_RAW, QUESTION_ZLIB, _payload, read_compact, write_compact

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "logic"


class CompactQuestionTests(unittest.TestCase):
    def setUp(self):
        self.lexicon = Lexicon.read(EXAMPLES / "everyday-lexicon.json")
        self.source = json.loads((EXAMPLES / "public-language.json").read_text(encoding="utf-8"))
        self.public = IntentLanguage(self.lexicon, self.source)

    def test_public_domain_codes_expand_to_full_fingerprints(self):
        for mask, fingerprint in logic_wire.PUBLIC_DOMAIN_MASKS.items():
            members = {name: self.public.domains[name]
                       for i, name in enumerate(logic_wire.PUBLIC_DOMAINS) if mask & (1 << i)}
            self.assertEqual(bytes.fromhex(fingerprint_domains(members)), fingerprint)
        packet = self.public.packet(self.public.propose("样品在哪里，并且那里没有关闭吗？"), 653)
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory, "question.wav")
            value = packet["fields"]["value"]
            _, *clauses = value["ask"]
            for multiple, encoding in ((1, QUESTION_RAW), (6, QUESTION_ZLIB)):
                value["ask"] = ["and", *(clauses * multiple)]
                mode, _ = _payload(packet, True, RHYTHM, False, False, dense_logic=True, compact_questions=True)
                self.assertEqual(mode, encoding)
                write_compact(packet, audio, profile=RHYTHM, dense_logic=True, compact_questions=True)
                recovered = read_compact(audio, profile=RHYTHM)
                self.assertEqual(codec.encode(recovered), codec.encode(packet))
                wrong = Language({"domains": {"places": ["lab", "hub"]}}, lexicon=self.lexicon)
                self.assertEqual(answer(recovered, wrong)["fields"]["detail"], "domain-mismatch")

    def test_custom_domains_and_nested_variables_remain_exact(self):
        self.source["domains"]["places"].append("garden")
        self.source["entities"]["garden"] = ["花园"]
        custom = IntentLanguage(self.lexicon, self.source)
        for text in ("谁把哪件物品交给小梅了？", "样品在哪里，并且那里没有关闭吗？"):
            packet = custom.packet(custom.propose(text), 71)
            if "places" in packet["fields"]["value"]["bind"].values():
                digest = bytes.fromhex(packet["fields"][DOMAIN_FIELD])
                self.assertNotIn(digest, logic_wire.PUBLIC_DOMAIN_IDS)
            wire = logic_wire.encode(packet, codec.encode(packet), compact_questions=True)
            self.assertEqual(codec.encode(logic_wire.decode(wire, compact_questions=True)), codec.encode(packet))
        packet = question("forall(地点, places, implies(located(item, 地点), exists(n, ns, n + -3 >= -10)))",
                          72, bind={"item": "items"}, premises=["not closed(lab)"], context=16,
                          lexicon=self.lexicon)
        canonical = codec.encode(packet)
        wire = logic_wire.encode(packet, canonical, compact_questions=True)
        self.assertEqual(codec.encode(logic_wire.decode(wire, compact_questions=True)), canonical)
        with self.assertRaises(ValueError):
            logic_wire.decode(wire, dense_words=True)

    def test_invalid_references_and_changed_checksums_are_rejected(self):
        for names, reference in [(["?a"], 1), ([], 0), (["?a", "?a"], 0)]:
            term = msgspec.msgpack.Ext(logic_wire.VARIABLE_EXT, bytes([reference]))
            values = [logic_wire.QUESTION_MARKER, names, [20, None, ["ready", term]]]
            payload = msgspec.msgpack.encode(values) + bytes(4)
            with self.assertRaisesRegex(ValueError, "variable"):
                logic_wire.decode(payload, compact_questions=True)
        domain_marker = msgspec.msgpack.Ext(logic_wire.DENSE_INTEGER_EXT, b"\x05")
        unknown_domain = [logic_wire.QUESTION_MARKER, [], [domain_marker, bytes(16), 16, 20, None, ["ready"]]]
        with self.assertRaisesRegex(ValueError, "domain code"):
            logic_wire.decode(msgspec.msgpack.encode(unknown_domain) + bytes(4), compact_questions=True)
        packet = question("forall(x, rooms, ready(x))", 73)
        wire = logic_wire.encode(packet, codec.encode(packet), compact_questions=True)
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(wire[:-1] + bytes([wire[-1] ^ 1]), compact_questions=True)
