import unittest
from unittest.mock import Mock, patch

from awlp.logic import Language
from awlp.logic_dialogue import DEFINE, DEFINITION_REF, DOMAIN_NAMES, SUPPLY, Responder
from awlp.open_language import lexicon
from awlp.open_session import EvidenceSharing, collaborate


WET = ["wet", "cover"]


def language(*facts, domains=None):
    return Language({"facts": [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(facts)],
                     "domains": domains or {}}, lexicon=lexicon())


def execute(plan, sender, receiver, *, disclose=()):
    share = EvidenceSharing.from_config({"disclose": list(disclose)}, knowledge=sender)
    responder = Responder(receiver)
    return collaborate(plan, share, lambda client, frame: client.receive(responder.receive(frame)))


class QuestionPlanTests(unittest.TestCase):
    def test_branches_use_final_state_and_temporary_evidence_starts_fresh(self):
        body = ["潮湿门", "cover"]
        plan = {"define": [{"name": "潮湿门", "params": ["?x"], "body": ["wet", "?x"]}], "questions": [
            {"id": "first", "ask": body},
            {"id": "later", "ask": body, "when": {"id": "first", "states": ["true"]}},
            {"id": "wrong-branch", "ask": ["powered", "pump"], "when": {"id": "first", "states": ["unknown"]}},
            {"id": "skipped-parent", "ask": ["powered", "pump"], "when": {"id": "wrong-branch", "states": ["true"]}},
        ]}
        report = execute(plan, language(WET), language(), disclose=[WET])
        definitions, = [e for e in report["events"] if e["request"]["fields"].get("action") == DEFINE]
        catalog_id = definitions["reply"]["id"]
        questions = [e for e in report["events"] if DEFINITION_REF in e["request"]["fields"]]
        self.assertEqual([e["request"]["fields"][DEFINITION_REF] for e in questions], [catalog_id, catalog_id])
        self.assertEqual([e["reply"]["fields"]["value"]["need"] for e in questions], [[WET], [WET]])
        self.assertEqual([item["status"] for item in report["questions"]], ["answered", "answered", "skipped", "skipped"])
        self.assertEqual([item["evidence_rounds"] for item in report["questions"][:2]], [1, 1])

    def test_reserves_room_for_later_questions_and_close(self):
        plan = {"questions": [{"id": str(i), "ask": WET} for i in range(2)]}
        with patch("awlp.open_session.MAX_TURNS", 4):
            report = execute(plan, language(WET), language(), disclose=[WET])
        self.assertEqual(len(report["events"]), 4)
        self.assertFalse(any(e["request"]["fields"].get("action") == SUPPLY for e in report["events"]))
        self.assertEqual([item["unresolved"] for item in report["questions"]], [[WET], [WET]])
        self.assertEqual(report["events"][-1]["reply"]["fields"]["state"], "closed")

    def test_public_scope_covers_every_possible_branch(self):
        plan = {"questions": [
            {"id": "first", "ask": ["exists", {"?x": "tools"}, ["powered", "?x"]]},
            {"id": "second", "ask": ["exists", {"?x": "rooms"}, ["closed", "?x"]],
             "when": {"id": "first", "states": ["true"]}},
        ]}
        domains = {"tools": ["pump"], "rooms": ["hall"], "private": ["not-negotiated"]}
        report = execute(plan, language(domains=domains), language(domains=domains))
        self.assertEqual(report["events"][0]["request"]["fields"][DOMAIN_NAMES], ["rooms", "tools"])
        self.assertEqual(report["questions"][1], {"id": "second", "status": "skipped"})

    def test_invalid_future_question_stops_before_opening(self):
        first = {"id": "first", "ask": WET}
        share = EvidenceSharing.from_config({"disclose": []}, knowledge=language())
        exchange = Mock()
        for later in (
            first,
            {"id": "second", "ask": WET, "when": {"id": "second", "states": ["true"]}},
            {"id": "second", "ask": WET, "when": {"id": "first", "states": ["skipped"]}},
            {"id": "second", "ask": ["not-in-codebook", "cover"]},
        ):
            with self.subTest(later=later), self.assertRaises(ValueError):
                collaborate({"questions": [first, later]}, share, exchange)
        exchange.assert_not_called()
