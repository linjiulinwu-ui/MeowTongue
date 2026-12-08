from pathlib import Path
import tempfile
import unittest

from awlp import codec, logic_wire
from awlp.logic import Language
from awlp.logic_exchange import answer
from awlp.logic_syntax import question
from awlp.meow_compact import read_compact, write_compact


class SymbolicLogicTests(unittest.TestCase):
    def test_scoped_variables_roles_and_quoted_identity(self):
        packet = question("forall(p, 人员, implies(负责(p, 文稿), 知道(p, 'p')))", 15)
        self.assertEqual(packet["fields"]["value"]["ask"],
                         ["forall", {"?p": "人员"}, ["implies", ["负责", "?p", "文稿"], ["知道", "?p", "p"]]])
        with self.assertRaisesRegex(ValueError, "new variable"):
            question("exists(p, names, ready(p))", 15, bind={"p": "names"})

    def test_precedence_arithmetic_and_four_states(self):
        knowledge = Language({"predicates": {"ready": 0}, "facts": [
            {"id": "yes", "literal": ["ready"]}, {"id": "no", "literal": ["not", ["ready"]]}
        ]})
        packet = question("ready() and -5 <= 1 + 2 * 3 < 11", 2)
        self.assertEqual(answer(packet, knowledge)["fields"]["state"], "both")

    def test_rejects_executable_syntax_and_non_literal_premises(self):
        for formula in ("tool.run()", "eval(x=1)", "7 in values", "open([x])", "ready(9223372036854775808)"):
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                question(formula, 1)
        with self.assertRaisesRegex(ValueError, "one fact"):
            question("open(hall)", 5, premises=["open(hall) and ready()"])

    def test_native_audio_retains_premises_bindings_context_and_evidence(self):
        knowledge = Language({"domains": {"rooms": ["lab", "hall"]}, "predicates": {"clear": 1}})
        packet = question("exists(room, rooms, clear(room))", 17,
                          premises=["clear(lab)"], context=16)
        bound = question("not clear(room)", 18, bind={"room": "rooms"})
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp, "utterance.wav")
            for original in (packet, bound):
                with self.subTest(original=original):
                    self.assertEqual(logic_wire.decode(logic_wire.encode(original, codec.encode(original))),
                                     original)
                    write_compact(original, wav, symbolic=False)
                    longer_size = wav.stat().st_size
                    write_compact(original, wav)
                    self.assertLess(wav.stat().st_size, longer_size)
                    heard = read_compact(wav)
                    self.assertEqual(heard, original)
                    reply = answer(heard, knowledge)
                    self.assertEqual(reply["fields"]["state"], "true" if original is packet else "bindings")
                    write_compact(reply, wav)
                    self.assertEqual(read_compact(wav), reply)

    def test_native_crc_and_nonrepresentable_payload(self):
        packet = question("ready()", 7)
        native = logic_wire.encode(packet, codec.encode(packet))
        self.assertEqual(native, bytes.fromhex("93 07 c0 91 a5 72 65 61 64 79 27 84 35 cd"))
        with self.assertRaisesRegex(ValueError, "CRC"):
            logic_wire.decode(native[:-1] + bytes([native[-1] ^ 1]))
        packet["fields"]["x-rationale"] = "private clue"
        self.assertIsNone(logic_wire.encode(packet, codec.encode(packet)))
