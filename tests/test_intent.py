from pathlib import Path
import json
import unittest
from unittest.mock import patch

from awlp import codec, logic_wire
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_exchange import DOMAIN_ACTION, DOMAIN_FIELD, answer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/logic"


class IntentTests(unittest.TestCase):
    def setUp(self):
        words = Lexicon.read(EXAMPLES / "everyday-lexicon.json")
        self.language = IntentLanguage.read(words, EXAMPLES / "public-language.json")

    def test_two_languages_keep_direction_negation_and_conjunction(self):
        zh = self.language.propose("能从调度中心到西实验室，并且西实验室没有关闭吗？")
        en = self.language.propose("Is the west lab reachable from the dispatch center, and the west lab is not closed?")
        expected = ["and", ["reachable", "hub", "lab"], ["not", ["closed", "lab"]]]
        self.assertEqual(self.language.packet(zh, 1)["fields"]["value"]["ask"], expected)
        self.assertEqual(self.language.packet(en, 1)["fields"]["value"]["ask"], expected)

    def test_ambiguous_or_unknown_referents_do_not_make_packets(self):
        proposal = self.language.propose("能从调度中心到实验室吗？")
        self.assertEqual(proposal["status"], "clarify")
        self.assertEqual([option["id"] for option in proposal["options"]], ["east_lab", "lab"])
        self.assertEqual(self.language.propose("Did it leave?")["status"], "clarify")
        with self.assertRaisesRegex(ValueError, "ready draft"):
            self.language.packet(proposal, 1)

    def test_assumption_is_scoped_to_its_question(self):
        proposal = self.language.propose("假设允许进入西实验室，已经获准进入西实验室吗？")
        packet = self.language.packet(proposal, 15)
        peer = Language({}, lexicon=self.language.lexicon)
        self.assertEqual(answer(packet, peer)["fields"]["state"], "true")
        later = self.language.packet(self.language.propose("已经获准进入西实验室吗？"), 16)
        self.assertEqual(answer(later, peer)["fields"]["state"], "unknown")

    def test_compound_assumptions_share_grounded_names_in_source_order(self):
        sources = (
            "假设获准进入那里，并且文件夹在那里，能从调度中心到那里吗？",
            "Assuming I am allowed to enter there and the folder is in that place, can the dispatch center reach there?",
        )
        referents = {"places": {"lab": True}}
        packets = [self.language.packet(self.language.propose(text, referents=referents), 19) for text in sources]
        self.assertEqual(codec.encode(packets[0]), codec.encode(packets[1]))
        self.assertEqual(packets[0]["fields"]["value"], {
            "ask": ["reachable", "hub", "lab"], "with": [["authorized", "lab"], ["located", "folder", "lab"]],
        })
        self.assertEqual(referents, {"places": {"lab": True}})

    def test_names_in_assumptions_resolve_locally_without_asserting_a_disjunction(self):
        text = "假设样品在西实验室并且那里没有关闭，那里关闭了吗？"
        prior = {"places": {"east_lab": True}}
        packet = self.language.packet(self.language.propose(text, referents=prior), 20)
        self.assertEqual(packet["fields"]["value"], {
            "ask": ["closed", "lab"], "with": [["located", "sample", "lab"], ["not", ["closed", "lab"]]],
        })
        self.assertEqual(answer(packet, Language({}, lexicon=self.language.lexicon))["fields"]["value"],
                         {"state": "false", "refute": ["premise:1"]})
        for text in (
            "假设样品在西实验室并且文件夹在东实验室，那里关闭了吗？",
            "假设样品在西实验室或者样品在东实验室，西实验室关闭了吗？",
            "假设样品在哪里并且西实验室没有关闭，那里关闭了吗？",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.language.propose(text)["status"], "clarify")

    def test_conditional_becomes_implication_without_asserting_antecedent(self):
        proposal = self.language.propose("如果允许进入西实验室，那么能从调度中心到西实验室吗？")
        query = self.language.packet(proposal, 1)["fields"]["value"]
        self.assertEqual(query, {"ask": ["implies", ["authorized", "lab"], ["reachable", "hub", "lab"]]})

    def test_short_follow_up_preserves_negation_and_the_other_role(self):
        previous = {"ask": ["not", ["closed", "lab"]]}
        drafts = [self.language.propose(text, previous=previous)
                  for text in ("那东实验室呢？", "What about the east lab?")]
        left, right = [self.language.packet(draft, 71) for draft in drafts]
        self.assertEqual(codec.encode(left), codec.encode(right))
        self.assertEqual(left["fields"]["value"], {"ask": ["not", ["closed", "east_lab"]]})
        previous = {"ask": ["owns", "mei", "sample"]}
        draft = self.language.propose("文件夹呢？", previous=previous)
        self.assertEqual(self.language.packet(draft, 72)["fields"]["value"],
                         {"ask": ["owns", "mei", "folder"]})

    def test_short_follow_up_requires_one_name_and_one_role(self):
        previous = {"ask": ["closed", "lab"]}
        ambiguous = self.language.propose("实验室呢？", previous=previous)
        self.assertEqual(ambiguous["status"], "clarify")
        self.assertEqual([option["id"] for option in ambiguous["options"]], ["east_lab", "lab"])
        for context in (None, {"ask": ["reachable", "hub", "lab"]},
                        {"ask": ["closed", "lab"], "with": [["authorized", "lab"]]},
                        {"ask": ["closed", "?place"], "bind": {"?place": "places"}},
                        {"ask": ["and", ["closed", "lab"], ["closed", "hub"]]},
                        {"ask": []}):
            with self.subTest(context=context):
                self.assertEqual(self.language.propose("东实验室呢？", previous=context)["status"], "clarify")

    def test_public_templates_cover_other_typed_relationships(self):
        cases = [
            ("样品在走廊吗？", ["located", "sample", "junction"]),
            ("Does the folder belong to Maya?", ["owns", "maya", "folder"]),
            ("快递员把样品交给小梅了吗？", ["deliver", "courier", "sample", "mei"]),
            ("Does the review finish before the release starts?", ["before", "review", "release"]),
            ("发布依赖审阅吗？", ["depends_on", "release", "review"]),
            ("西实验室关闭了或者样品在走廊吗？", ["or", ["closed", "lab"], ["located", "sample", "junction"]]),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                draft = self.language.propose(text)
                self.assertEqual(self.language.packet(draft, 1)["fields"]["value"]["ask"], expected)

    def test_bilingual_question_words_bind_roles_and_keep_the_same_place(self):
        pairs = [
            ("样品在哪里，并且那里没有关闭吗？", "Which place is the sample in, and that place is not closed?",
             {"ask": ["and", ["located", "sample", "?q_place"], ["not", ["closed", "?q_place"]]],
              "bind": {"?q_place": "places"}}),
            ("谁把哪件物品交给小梅了？", "Who delivered which item to Mei?",
             {"ask": ["deliver", "?q_courier", "?q_item", "mei"],
              "bind": {"?q_courier": "actors", "?q_item": "items"}}),
        ]
        for zh, en, expected in pairs:
            with self.subTest(zh=zh):
                question = self.language.packet(self.language.propose(zh), 17)
                self.assertEqual(question, self.language.packet(self.language.propose(en), 17))
                self.assertEqual(question["fields"]["value"], expected)
                self.assertEqual(question["fields"]["action"], DOMAIN_ACTION)
                exact = codec.encode(question)
                for dense in (False, True):
                    wire = logic_wire.encode(question, exact, dense_words=dense)
                    self.assertEqual(codec.encode(logic_wire.decode(wire, dense_words=dense)), exact)

    def test_quantifier_scope_and_ambiguity_are_kept_explicit(self):
        not_all = self.language.packet(self.language.propose("并非每个地点都关闭了吗？"), 32)
        none = self.language.packet(self.language.propose("每个地点都没有关闭吗？"), 33)
        exists = self.language.packet(self.language.propose("有没有地点关闭了？"), 34)
        all_closed = ["forall", {"?q_place": "places"}, ["closed", "?q_place"]]
        self.assertEqual(not_all["fields"]["value"]["ask"], ["not", all_closed])
        self.assertEqual(none["fields"]["value"]["ask"],
                         ["forall", {"?q_place": "places"}, ["not", ["closed", "?q_place"]]])
        self.assertEqual(exists["fields"]["value"]["ask"], ["exists", *all_closed[1:]])
        receiver = Language({"domains": self.language.domains, "facts": [
            {"id": "shut", "literal": ["closed", "hub"]},
            {"id": "open", "literal": ["not", ["closed", "lab"]]},
        ]}, lexicon=self.language.lexicon)
        self.assertEqual([answer(packet, receiver)["fields"]["state"] for packet in (not_all, none, exists)],
                         ["true", "false", "true"])
        for utterance in ("那里没有关闭吗？", "能从调度中心到西实验室，并且那里没有关闭吗？",
                          "每个人都把某件物品交给小梅了吗？", "假设样品在哪里，那里没有关闭吗？"):
            with self.subTest(utterance=utterance):
                self.assertEqual(self.language.propose(utterance)["status"], "clarify")

    def test_nested_quantifier_order_and_alpha_equivalent_words(self):
        atom = ["owns", "?q_scope", "?q_scope2"]
        own_item_per_person = ["forall", {"?q_scope": "actors"},
                               ["exists", {"?q_scope2": "items"}, atom]]
        shared_item = ["exists", {"?q_scope": "items"},
                       ["forall", {"?q_scope2": "actors"}, ["owns", "?q_scope2", "?q_scope"]]]
        cases = [
            ("对每个人（＠人）：存在物品（＠物）：＠人拥有＠物吗？",
             "For every person (@owner): there exists item (@thing): does @owner own @thing?", own_item_per_person),
            ("存在物品(@物)：对每个人(@人)：@人拥有@物吗？",
             "There exists item (@thing): for every person (@owner): does @owner own @thing?", shared_item),
        ]
        domains = self.language.domains
        facts = []
        for actor in domains["actors"]:
            for item in domains["items"]:
                literal = ["owns", actor, item]
                owns = (actor == "maya") == (item == "sample")
                facts.append({"id": f"{actor}-{item}", "literal": literal if owns else ["not", literal]})
        peer = Language({"domains": domains, "facts": facts}, lexicon=self.language.lexicon)
        results = []
        for zh, en, expected in cases:
            with self.subTest(zh=zh):
                original = self.language.packet(self.language.propose(zh), 723)
                translated = self.language.packet(self.language.propose(en), 723)
                self.assertEqual(codec.encode(original), codec.encode(translated))
                self.assertEqual(original["fields"]["value"], {"ask": expected})
                self.assertEqual(original["fields"]["action"], DOMAIN_ACTION)
                canonical = codec.encode(original)
                native = logic_wire.encode(original, canonical, compact_questions=True)
                self.assertEqual(codec.encode(logic_wire.decode(native, compact_questions=True)), canonical)
                results.append(answer(original, peer)["fields"]["state"])
        self.assertEqual(results, ["true", "false"])

    def test_scope_can_wrap_conditions_counts_negation_and_free_questions(self):
        cases = [
            ("对每个地点(@地)：如果@地关闭了，那么样品在@地吗？",
             "For every place (@p): if @p is closed, then the sample is in @p?",
             {"ask": ["forall", {"?q_scope": "places"},
                      ["implies", ["closed", "?q_scope"], ["located", "sample", "?q_scope"]]]}),
            ("对每个人(@人)：恰好一件物品(@物)：@人拥有@物吗？",
             "For every person (@p): exactly one item (@i): does @p own @i?",
             {"ask": ["forall", {"?q_scope": "actors"}, ["count.exactly", 1, {"?q_scope2": "items"},
                      ["owns", "?q_scope", "?q_scope2"]]]}),
            ("并非对每个人(@人)：@人拥有样品吗？",
             "It is not the case that for every person (@p): does @p own the sample?",
             {"ask": ["not", ["forall", {"?q_scope": "actors"}, ["owns", "?q_scope", "sample"]]]}),
            ("对每个人(@人)：@人拥有哪件物品？",
             "For every person (@p): does @p own which item?",
             {"ask": ["forall", {"?q_scope": "actors"}, ["owns", "?q_scope", "?q_item"]],
              "bind": {"?q_item": "items"}}),
        ]
        for left, right, expected in cases:
            with self.subTest(left=left):
                first, second = (self.language.packet(self.language.propose(text), 823) for text in (left, right))
                self.assertEqual(first, second)
                self.assertEqual(first["fields"]["value"], expected)

    def test_unbound_and_mistyped_references_request_clarification(self):
        for text in (
            "对每个地点(@a)：存在物品(@a)：@a在@a吗？",
            "对每个地点(@a)：@a拥有样品吗？",
            "对每个地点(@a)：样品在@other吗？",
            "对每个星球(@p)：样品在@p吗？",
            "样品在西实验室，并且对每个人(@p)：@p拥有样品吗？",
            "假设对每个人(@p)：@p拥有样品，样品在西实验室吗？",
            "Does @p own the sample?",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.language.propose(text)["status"], "clarify")
        invalid = json.loads((EXAMPLES / "public-language.json").read_text(encoding="utf-8"))
        invalid["domain_words"]["items"].append("person")
        with self.assertRaisesRegex(ValueError, "ambiguous domain word"):
            IntentLanguage(self.language.lexicon, invalid)

    def test_previous_turn_bindings_stay_typed_and_preserve_uncertainty(self):
        def propose(text, referents):
            return self.language.propose(text, referents=referents)

        previous = self.language.packet(propose("样品在哪里？", {}), 15)["fields"]["value"]
        rows = [{"bind": {"?q_place": place}, "state": "true" if place == "lab" else "false"}
                for place in self.language.domains["places"]]
        known = self.language.dialogue_referents(previous, {"rows": rows})
        for wording in ("那里没有关闭吗？", "Is it still open there?"):
            draft = propose(wording, known)
            self.assertEqual(self.language.packet(draft, 16)["fields"]["value"]["ask"],
                             ["not", ["closed", "lab"]])
        same_sentence = propose("样品在走廊，并且那里没有关闭吗？", known)
        self.assertEqual(self.language.packet(same_sentence, 16)["fields"]["value"]["ask"],
                         ["and", ["located", "sample", "junction"], ["not", ["closed", "junction"]]])
        self.assertEqual(propose("这个人拥有样品吗？", known)["status"], "clarify")
        for alternative in ("unknown", "both", "true"):
            uncertain_rows = [{**row, "state": alternative} if row["bind"]["?q_place"] == "east_lab" else row
                              for row in rows]
            ambiguous = self.language.dialogue_referents(previous, {"rows": uncertain_rows})
            draft = propose("那里关闭了吗？", ambiguous)
            self.assertEqual(draft["status"], "clarify")
            self.assertEqual([option["id"] for option in draft["options"]], ["east_lab", "lab"])
        for state in ("unknown", "both"):
            uncertain_rows = [{**row, "state": state} if row["state"] == "true" else row for row in rows]
            ambiguous = self.language.dialogue_referents(previous, {"rows": uncertain_rows})
            self.assertEqual(propose("那里关闭了吗？", ambiguous)["status"], "clarify")

    def test_incomplete_or_duplicate_bindings_cannot_ground_pronouns(self):
        draft = self.language.propose("谁拥有样品？")
        previous = self.language.packet(draft, 17)["fields"]["value"]
        row = {"bind": {"?q_owner": "maya"}, "state": "true"}
        for rows in ([row], [row, row, row], [row, row, None]):
            with self.assertRaises(ValueError):
                self.language.dialogue_referents(previous, {"rows": rows})

    def test_named_entity_remains_a_referent_after_negative_reply(self):
        draft = self.language.propose("玛雅拥有样品吗？")
        previous = self.language.packet(draft, 17)["fields"]["value"]
        known = self.language.dialogue_referents(previous, {"state": "false"})
        draft = self.language.propose("它在西实验室吗？", referents=known)
        self.assertEqual(self.language.packet(draft, 18)["fields"]["value"],
                         {"ask": ["located", "sample", "lab"]})

    def test_receiver_matches_only_referenced_domain_membership(self):
        proposal = self.language.propose("谁拥有文件夹？")
        question = self.language.packet(proposal, 51)
        self.assertIn(DOMAIN_FIELD, question["fields"])
        self.assertEqual(proposal["domain_fingerprint"], question["fields"][DOMAIN_FIELD])
        members = self.language.domains["actors"]
        vocabulary = json.loads((EXAMPLES / "public-language.json").read_text(encoding="utf-8"))
        vocabulary["domains"]["actors"] = members[:1]
        changed = IntentLanguage(self.language.lexicon, vocabulary)
        with self.assertRaisesRegex(ValueError, "domains changed"):
            changed.packet(proposal, 51)
        sender_different_order = {"actors": members[::-1], "unrelated": ["note"]}
        for domains, expected in ((sender_different_order, "ack"), ({"actors": members[:1]}, "error"), ({}, "error")):
            with self.subTest(domains=domains):
                receiver = Language({"domains": domains}, lexicon=self.language.lexicon)
                result = answer(question, receiver)
                self.assertEqual(result["kind"], expected)
                self.assertEqual(result["fields"]["context"], 51)
                if expected == "error":
                    self.assertEqual(result["fields"]["detail"], "domain-mismatch")
                else:
                    self.assertEqual({row["bind"]["?q_owner"] for row in result["fields"]["value"]["rows"]},
                                     set(members))

    def test_model_must_use_known_terms_and_a_valid_schema(self):
        response = '{"formula":"exists(p, places, not closed(p))","bind":{},"given":[]}'
        with patch("awlp.agents.llm_chat", return_value=response) as model:
            draft = self.language.propose("Is there a place still open?", backend="llm")
            self.assertEqual(draft["status"], "ready")
            self.assertIn("public vocabulary", model.call_args.args[0])
        forged_response = '{"formula":"closed(spacestation)","bind":{},"given":[]}'
        with patch("awlp.agents.llm_chat", return_value=forged_response):
            with self.assertRaisesRegex(ValueError, "unknown public entity"):
                self.language.propose("Is the station shut?", backend="llm")
        mismatched_role = '{"formula":"exists(p, actors, closed(p))","bind":{},"given":[]}'
        with patch("awlp.agents.llm_chat", return_value=mismatched_role):
            with self.assertRaisesRegex(ValueError, "closed.place requires"):
                self.language.propose("Is Maya there?", backend="llm")
