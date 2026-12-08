from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from awlp.live_chat import PROTOCOL, chat_pcm, model_policy
from awlp.logic import Language
from awlp.meow_compact import COMPACT_PROFILES
from awlp.open_language import lexicon, packet


def message(ident, kind, **fields):
    return {"version": 1, "id": ident, "kind": kind, "fields": fields}


class LiveChatTests(TestCase):
    def chat(self, messages, select, *, starts=False, max_turns=12, domains=None):
        self.sent = []
        knowledge = Language({"domains": domains or {}}, lexicon=lexicon())
        frames = iter(SimpleNamespace(message=item) for item in messages)
        with patch("awlp.live_chat.pcm_link", return_value=(self.sent.append, lambda _: next(frames, None))), \
                patch("awlp.live_chat.compact_pcm", side_effect=lambda item, **_: item), \
                patch("awlp.live_chat.secrets.randbits", return_value=100):
            return chat_pcm(select, knowledge, BytesIO(), BytesIO(), starts=starts, max_turns=max_turns,
                            profile=COMPACT_PROFILES["brief-meow"])

    def test_turn_limit_closes_session_without_another_model_call(self):
        lex = {"x-awlp-lexicon": lexicon().fingerprint}
        select = Mock(return_value={"act": "ask", "ask": ["wet", "gate"]})
        report = self.chat([
            message(101, "ack", context=100, state="ready", value=2, **lex),
            message(103, "ack", context=102, state="unknown", value={"state": "unknown"}),
            packet({"act": "clarify", "detail": "Which gate?"}, 104, context=102),
            message(107, "ack", context=106, state="closed"),
        ], select, starts=True)
        select.assert_called_once_with([])
        self.assertEqual([turn["speaker"] for turn in report["history"]], ["self", "peer"])
        self.assertEqual(self.sent[-1], message(106, "close", context=104))

    def test_incoming_question_cannot_quantify_a_nonpublic_domain(self):
        domains = {"secret": ["gate"]}
        select = Mock()
        with self.assertRaisesRegex(ValueError, "public scope"):
            self.chat([
                message(10, "hello", sender=PROTOCOL, versions=[1], value=4,
                        **{"x-awlp-lexicon": lexicon().fingerprint}),
                packet({"act": "ask", "ask": ["exists", {"?x": "secret"}, ["wet", "?x"]]},
                       12, domains=domains, context=10),
            ], select, domains=domains)
        select.assert_not_called()
        self.assertEqual(self.sent[-1], message(13, "error", context=12, detail="invalid speech act or public scope"))

    def test_model_policy_rejects_duplicate_control_fields(self):
        select = model_policy("Ask about the gate.", {}, model=lambda _prompt, _data: '{"say":null,"say":null}')
        with self.assertRaisesRegex(ValueError, "duplicate field"):
            select([])
