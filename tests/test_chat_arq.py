from collections import deque
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from awlp import codec, logic_session_wire
from awlp.chat_arq import FIELD, ReliableLink, unwrap, wrap
from awlp.meow_compact import COMPACT_PROFILES


def message(ident, kind, **fields):
    return {"version": 1, "id": ident, "kind": kind, "fields": fields}


class ReliableLinkTests(TestCase):
    def setUp(self):
        self.profile = COMPACT_PROFILES["brief-meow"]
        self.hello = message(100, "hello", sender="open.chat/3", versions=[3])

    def test_compact_frames_preserve_both_ids_and_crc_on_wraparound(self):
        session = 0xFFFFFFFE
        for original in (None, self.hello, message(102, "close", context=100)):
            frame = wrap(session, 0, "poll", original)
            payload = logic_session_wire.encode(frame, codec.encode(frame), sense_ids=True)
            self.assertEqual(logic_session_wire.decode(payload, sense_ids=True), frame)
            self.assertEqual(unwrap(frame), (session, "poll", original))
            broken = payload[:-1] + bytes((payload[-1] ^ 1,))
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                logic_session_wire.decode(broken, sense_ids=True)

    def test_foreign_extension_falls_back_to_regular_encoding(self):
        frame = message(20, "status", state="other", **{FIELD: ["unknown"]})
        canonical = codec.encode(frame)
        self.assertIsNone(logic_session_wire.encode(frame, canonical, sense_ids=False))

    def test_timeout_spends_only_one_budget_and_resends_the_exact_same_poll(self):
        emitted = []
        with patch("awlp.chat_arq.compact_pcm", side_effect=lambda frame, **_: frame):
            link = ReliableLink(emitted.append, lambda _: None, starts=True, profile=self.profile, timeout=1, retries=2)
            with self.assertRaisesRegex(ValueError, "after 3 attempts"):
                link.send(self.hello)
        self.assertEqual(len(emitted), 3)
        self.assertTrue(all(frame == emitted[0] for frame in emitted))
        self.assertEqual(link.report()["retransmissions"], 2)

    def test_different_payload_at_the_same_poll_id_is_rejected(self):
        session = 3
        inbox = deque((wrap(session, session, "poll", self.hello),
                       wrap(session, session, "poll", message(101, "hello", sender="changed", versions=[3]))))
        with patch("awlp.chat_arq.compact_pcm", side_effect=lambda frame, **_: frame):
            link = ReliableLink(lambda _: None, lambda _: SimpleNamespace(message=inbox.popleft()),
                                starts=False, profile=self.profile, timeout=1, retries=2)
            self.assertEqual(link.receive(None), self.hello)
            link.send(message(101, "ack", context=100, state="ready"))
            with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
                link.receive(None)

    def test_closing_listener_replays_receipt_until_final_marker(self):
        session = 0xFFFFFFFF
        close = message(102, "close", context=100)
        closed_poll = wrap(session, 0, "poll", close)
        queue = iter((wrap(session, session, "poll", self.hello), closed_poll, closed_poll, wrap(session, 1, "finish")))
        emitted = []
        with patch("awlp.chat_arq.compact_pcm", side_effect=lambda frame, **_: frame):
            link = ReliableLink(emitted.append, lambda _: SimpleNamespace(message=next(queue)),
                                starts=False, profile=self.profile, timeout=1, retries=2)
            self.assertEqual(link.receive(None), self.hello)
            link.send(message(101, "ack", context=100, state="ready"))
            self.assertEqual(link.receive(None), close)
            link.send(message(103, "ack", context=102, state="closed"))
            link.finish()
        self.assertEqual(emitted[1], emitted[2])
        self.assertEqual(link.report()["replayed_replies"], 1)
        self.assertTrue(link.report()["finish_seen"])

    def test_missing_output_for_best_effort_marker_is_reported(self):
        def broken(_):
            raise BrokenPipeError("peer stdout already closed")

        link = ReliableLink(broken, lambda _: None, starts=True, profile=self.profile, timeout=1, retries=0)
        link.finish()
        self.assertFalse(link.report()["finish_sent"])
