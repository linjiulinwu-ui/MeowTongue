import unittest

from awlp import codec
from awlp.logic import Language
from awlp.logic_dialogue import ASK_INDEXED, DEFINE, SUPPLY, Responder
from awlp.open_language import lexicon
from awlp.open_session import EvidenceSharing, collaborate


WET = ["wet", "cover"]
BLOCKED = ["authorized", "operator", "start", "device"]
GOAL = {
    "ask": ["干燥锁", "cover"],
    "define": [{"name": "干燥锁", "params": ["?cover"],
                "body": ["and", ["wet", "?cover"], ["not", BLOCKED]]}],
}


def program(*facts):
    return Language({"facts": [{"id": f"local:{n}", "literal": value} for n, value in enumerate(facts)]},
                    lexicon=lexicon())


def run(sender, receiver, disclose, *, max_rounds=4):
    share = EvidenceSharing.from_config({"disclose": disclose}, knowledge=sender)
    peer = Responder(receiver)

    def exchange(client, request):
        reply = peer.receive(codec.decode(codec.encode(request)))
        return client.receive(codec.decode(codec.encode(reply)))

    return collaborate(GOAL, share, exchange, max_rounds=max_rounds)


class OpenCollaborationTests(unittest.TestCase):
    def test_same_goal_drives_different_evidence_turns(self):
        sender = program(WET, ["not", BLOCKED], ["powered", "private-device"])
        for receiver, expected in ((program(WET), ["not", BLOCKED]), (program(["not", BLOCKED]), WET)):
            with self.subTest(expected=expected):
                report = run(sender, receiver, [WET, BLOCKED])
                fields = report["result"]["fields"]
                self.assertEqual(fields["state"], "true")
                self.assertEqual(set(fields["value"]["support"]), {"local:0", "premise:0"})
                events = report["events"]
                self.assertEqual([event["request"]["fields"]["action"] for event in events[1:4]],
                                 [DEFINE, ASK_INDEXED, SUPPLY])
                self.assertEqual(events[3]["request"]["fields"]["value"], [expected])
                self.assertEqual(events[-1]["reply"]["fields"]["state"], "closed")

    def test_does_not_invent_or_disclose_unapproved_evidence(self):
        for sender, disclose, budget in ((program(["not", BLOCKED]), [], 4), (program(), [BLOCKED], 4),
                                         (program(["not", BLOCKED]), [BLOCKED], 0)):
            with self.subTest(disclose=disclose, budget=budget):
                report = run(sender, program(WET), disclose, max_rounds=budget)
                self.assertEqual(report["evidence_rounds"], 0)
                self.assertEqual(report["result"]["fields"]["state"], "unknown")
                self.assertEqual(report["unresolved"], [BLOCKED])

    def test_conflicting_evidence_retains_both_signs(self):
        report = run(program(BLOCKED, ["not", BLOCKED]), program(WET), [BLOCKED])
        fields = report["result"]["fields"]
        self.assertEqual(fields["state"], "both")
        self.assertEqual(report["events"][3]["request"]["fields"]["value"], [BLOCKED, ["not", BLOCKED]])
        self.assertIn("premise:1", fields["value"]["support"])
        self.assertIn("premise:0", fields["value"]["refute"])

    def test_disclosure_requires_facts_about_individual_objects(self):
        for value in (["not", WET], ["eq", 1, 1], ["wet", "?x"]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                EvidenceSharing.from_config({"disclose": [value]}, knowledge=program())
