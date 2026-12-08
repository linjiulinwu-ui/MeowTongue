from io import BytesIO
import json
import unittest

from awlp import codec, logic_session_wire, speech
from awlp.chat_compact import SHARED_PROTOCOL, Vocabulary
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from awlp.lexicon import FIELD
from awlp.meow_compact import RATE
from awlp.meow_input import iter_pcm
from experiments.blind_model_costs import compare_costs, natural_text, text_pcm


def message(ident, kind, **fields):
    return {"version": 1, "id": ident, "kind": kind, "fields": fields}


class BlindModelCostsTests(unittest.TestCase):
    def test_same_semantics_and_separate_cost_measures(self):
        lexicon = logic_session_wire.OPEN_LEXICON_V1.hex()
        definition = {"act": "define", "define": [{"name": "unfrozen", "params": ["?x"],
                                                   "body": ["not", ["frozen", "?x"]]}]}
        query = {"act": "ask", "ask": ["unfrozen", "raven"]}
        vocab, catalog = Vocabulary(), Definitions()
        define = message(12, "request", context=10, action="open.language/1", value=definition,
                         **{FIELD: lexicon})
        packed_define = vocab.pack(define)
        vocab.confirm(definition)
        catalog.confirm(definition)
        ask = message(14, "request", context=12, action="open.language/1", value=query,
                      **{FIELD: lexicon, CATALOG_FIELD: catalog.fingerprint})
        packed_ask = vocab.pack(ask)
        messages = [
            message(10, "hello", sender=SHARED_PROTOCOL, versions=[3], value=2),
            message(11, "ack", context=10, state="ready", value=2),
            packed_define,
            message(13, "ack", context=12, state="definition-checked"),
            packed_ask,
            message(15, "ack", context=14, state="true", value={"support": ["thaw-log"]}),
            message(16, "close", context=14),
            message(17, "ack", context=16, state="closed"),
        ]
        expanded = [*messages[:2], define, messages[3], ask, *messages[5:]]
        report = {
            "protocol": SHARED_PROTOCOL,
            "wire": [{"message": item} for item in messages],
            "history": [{"act": definition}, {"act": query}],
        }
        audio = {"a_to_b": {"seconds": 3.5, "frames": 4},
                 "b_to_a": {"seconds": 2.0, "frames": 4}}
        tokens = {"prompt_tokens": 25, "completion_tokens": 15, "total_tokens": 40}

        costs = compare_costs(report, audio, "brief-meow", tokens)

        self.assertEqual(set(costs), {"natural_language", "compact_json", "awlp_binary"})
        self.assertTrue(all(row["effective_semantics"]["useful_turns"] == 2 for row in costs.values()))
        binary = costs["awlp_binary"]
        self.assertEqual(binary["serialized_bytes"], sum(len(codec.encode(item)) for item in messages))
        self.assertEqual(binary["audio_seconds"], 5.5)
        self.assertEqual(binary["model_tokens"], tokens)
        expected_json = sum(len(json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
                            for item in expanded)
        self.assertEqual(costs["compact_json"]["serialized_bytes"], expected_json)
        for key in ("natural_language", "compact_json"):
            row = costs[key]
            self.assertGreater(row["audio_seconds"], 0)
            self.assertIsNone(row["model_tokens"])
            self.assertTrue(row["model_tokens_reason"])

    def test_prose_audio_recovers_conditions_and_negation(self):
        act = {"act": "ask", "ask": ["and", ["ready", "raven"], ["not", ["frozen", "raven"]]]}
        frame = message(121, "request", context=119, action="open.language/1", value=act)
        prose = natural_text(frame)
        self.assertIn("ready", prose)
        self.assertIn("并非", prose)
        self.assertNotIn('"act"', prose)

        for payload in (prose, json.dumps(frame, ensure_ascii=False, separators=(",", ":"))):
            with self.subTest(payload=payload):
                pcm = b"".join(text_pcm(payload, frame["id"], "brief-meow"))
                results = list(iter_pcm(BytesIO(pcm), RATE))
                self.assertEqual(len(results), 1)
                self.assertEqual(speech.content(results[0].message), payload)
