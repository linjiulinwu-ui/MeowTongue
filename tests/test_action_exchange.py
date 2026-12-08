from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import msgspec

from awlp import codec, logic_wire
from awlp.action_exchange import Action, Responder, request
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_syntax import sentence


class ActionExchangeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name, "state.db")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE effects (room TEXT NOT NULL)")
        self.knowledge = Language({"predicates": {"ready": 1, "authorized": 1}, "facts": [
            {"id": "policy", "literal": ["authorized", "studio"]},
            {"id": "signal", "literal": ["ready", "studio"]},
        ]})

    @staticmethod
    def apply(db, args, ident):
        db.execute("INSERT INTO effects VALUES (?)", (args["room"],))
        return {"ticket": ident}

    def peer(self, apply=None):
        return Responder(self.knowledge, {"room.reserve/1": Action(
            {"room": str}, lambda args: ["authorized", args["room"]], apply or self.apply,
        )}, self.db)

    def effects(self):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute("SELECT room FROM effects").fetchall()

    def test_condition_cannot_grant_local_authorization_or_inject_assumptions(self):
        peer = self.peer()
        outgoing = request("room.reserve/1", {"room": "other"}, 50, when=sentence("1 == 1"))
        reply = peer.receive(outgoing)
        self.assertEqual(reply["fields"]["state"], "blocked")
        self.assertEqual(reply["fields"]["value"]["check"], "local")
        self.assertEqual(reply["fields"]["value"]["evidence"]["state"], "unknown")
        injected = request("room.reserve/1", {"room": "other"}, 51)
        injected["fields"]["value"]["with"] = [["authorized", "other"]]
        self.assertEqual(peer.receive(injected)["fields"]["detail"], "invalid-action-request")
        wrong_type = request("room.reserve/1", {"room": 7}, 52)
        self.assertEqual(peer.receive(wrong_type)["fields"]["detail"], "invalid-action-arguments")
        self.assertEqual(self.effects(), [])

    def test_restart_and_concurrent_replay_return_original_receipt(self):
        outgoing = request("room.reserve/1", {"room": "studio"}, 53, when=sentence("ready(studio)"), context=8)
        peer = self.peer()
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(peer.receive, [outgoing] * 6))
        self.assertTrue(all(reply == replies[0] for reply in replies))
        self.assertEqual(replies[0]["fields"], {"context": 53, "state": "applied", "value": {"ticket": 53}})
        self.assertEqual(self.peer().receive(outgoing), replies[0])
        changed = request("room.reserve/1", {"room": "studio"}, 53, context=9)
        self.assertEqual(peer.receive(changed)["fields"]["detail"], "id-conflict")
        self.assertEqual(self.effects(), [("studio",)])

    def test_partial_write_rolls_back_on_exception_and_unavailable_result(self):
        def broken(db, args, ident):
            self.apply(db, args, ident)
            raise RuntimeError("interrupted")

        def declined(db, args, ident):
            self.apply(db, args, ident)

        outgoing = request("room.reserve/1", {"room": "studio"}, 60)
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            self.peer(broken).receive(outgoing)
        self.assertEqual(self.effects(), [])
        self.assertEqual(self.peer().receive(outgoing)["fields"]["state"], "applied")
        declined_request = request("room.reserve/1", {"room": "studio"}, 61)
        declined_reply = self.peer(declined).receive(declined_request)
        self.assertEqual(declined_reply["fields"]["state"], "unavailable")
        self.assertEqual(self.peer().receive(declined_request), declined_reply)
        self.assertEqual(self.effects(), [("studio",)])

    def test_cli_authors_closed_condition_and_exact_named_arguments(self):
        audio = self.db.with_suffix(".wav")
        command = [sys.executable, "-m", "awlp.meow"]
        values = {"hour": 17, "room": "studio"}
        subprocess.run([*command, "ask-action", str(audio), "room.reserve/1", json.dumps(values),
                        "--when", "quiet(studio) and not occupied(studio)", "--id", "430", "--context", "5"],
                       check=True)
        decoded = json.loads(subprocess.check_output([*command, "decode", str(audio), "--carrier", "short-meow"]))
        self.assertEqual(decoded, request("room.reserve/1", values, 430, context=5,
                                         when=["and", ["quiet", "studio"], ["not", ["occupied", "studio"]]]))

    def test_compact_action_preserves_context_fingerprint_and_original_crc(self):
        lexicon = Lexicon.read(Path(__file__).resolve().parents[1] / "examples/logic/everyday-lexicon.json")
        outgoing = request("room.reserve/1", {"room": "北门", "hour": 16}, 5,
                           when=sentence("not closed(lab)", lexicon=lexicon), context=0, lexicon=lexicon)
        canonical = codec.encode(outgoing)
        for words in (False, True):
            payload = logic_wire.encode(outgoing, canonical, sense_ids=True, word_ids=words)
            self.assertIsNotNone(payload)
            self.assertEqual(logic_wire.decode(payload, sense_ids=True, word_ids=words), outgoing)
            self.assertLess(len(payload), len(canonical))
        plain = logic_wire.encode(outgoing, canonical)
        fields = msgspec.msgpack.decode(plain[:-4])
        self.assertEqual(fields[0], logic_wire.ACTION_MARKER)
        fields[4] = [logic_wire.TOKENS["and"]]
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            logic_wire.decode(msgspec.msgpack.encode(fields) + plain[-4:])
