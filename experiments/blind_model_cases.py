"""Seeded synthetic topics and evaluator-only truth for model blind trials."""

from itertools import islice
import random
import re
from string import Formatter


# Each topic uses established AWLP relations but a newly named decision rule.
# The labels become unique ground identifiers, which avoids relying on outside knowledge.
_TOPICS = (
    ("天文影像复核", (("calibrated", "camera", "standard"), ("has_format", "frame", "fits"),
                     ("signed_by", "frame", "reviewer"))),
    ("双语术语对照", (("corresponds_to", "local", "external"), ("describes", "note", "concept"),
                     ("same_as", "local", "alias"))),
    ("支流水文调查", (("observed", "gauge", "sample"), ("flows_to", "brook", "river"),
                     ("located", "sample", "station"))),
    ("订单交接核对", (("ordered", "buyer", "item", "order"), ("received", "buyer", "item"),
                     ("in_stock", "item", "depot"))),
    ("渲染制品接收", (("compatible_with", "render", "viewer"), ("has_format", "render", "png"),
                     ("test_passed", "render", "profile"))),
    ("试做配方复核", (("ingredient_of", "grain", "recipe"), ("available", "grain"),
                     ("contains", "mix", "grain"))),
    ("音乐授权复核", (("owns", "label", "track"), ("authorized", "editor", "remix", "track"),
                     ("valid_for", "license", "remix"))),
    ("岩样记录核对", (("material_of", "stone", "sample"), ("contains", "case", "sample"),
                     ("located", "case", "lab"))),
    ("动物群落观察", (("instance_of", "animal", "species"), ("observed", "ranger", "animal"),
                     ("within_region", "animal", "reserve"))),
    ("轨道接驳复核", (("connects", "line", "origin", "arrival"), ("reachable", "origin", "arrival"),
                     ("obstructed", "line", "barrier"))),
    ("棋局候选方案", (("describes", "note", "position"), ("alternative_to", "move", "main"),
                     ("satisfies", "move", "constraint"))),
    ("数学课练习安排", (("has_goal", "exercise", "goal"), ("completed", "exercise"),
                      ("depends_on", "exercise", "lesson"))),
)

_PHRASES = {
    "alternative_to": "「{0}」是「{1}」的备选方案",
    "authorized": "「{0}」获准对「{2}」执行「{1}」",
    "available": "「{0}」当前可用",
    "calibrated": "「{0}」按标准「{1}」完成校准",
    "compatible_with": "「{0}」兼容接口「{1}」",
    "completed": "任务「{0}」已完成",
    "connects": "线路「{0}」从「{1}」连接到「{2}」",
    "contains": "「{0}」内装有「{1}」",
    "corresponds_to": "本地条目「{0}」与外部条目「{1}」有已登记的对应关系",
    "depends_on": "任务「{0}」依赖前置任务「{1}」",
    "describes": "说明「{0}」描述了「{1}」",
    "flows_to": "水流从「{0}」流向「{1}」",
    "has_format": "「{0}」采用「{1}」数据格式",
    "has_goal": "任务「{0}」的目标是「{1}」",
    "in_stock": "「{1}」有「{0}」的库存",
    "ingredient_of": "「{0}」是配方「{1}」的一项配料",
    "instance_of": "「{0}」是「{1}」类型的实例",
    "located": "「{0}」位于地点「{1}」",
    "material_of": "「{0}」是「{1}」的构成材料之一",
    "observed": "「{0}」观察并记录了「{1}」",
    "obstructed": "线路「{0}」被「{1}」挡住",
    "ordered": "「{0}」通过订单「{2}」订购了「{1}」",
    "owns": "「{0}」拥有「{1}」的所有权",
    "reachable": "从「{0}」可到达「{1}」",
    "received": "「{0}」收到了「{1}」",
    "same_as": "「{0}」与「{1}」明确指同一对象",
    "satisfies": "「{0}」满足约束「{1}」",
    "signed_by": "「{0}」由「{1}」签署",
    "test_passed": "「{0}」通过了检查「{1}」",
    "valid_for": "记录「{0}」对用途「{1}」有效",
    "within_region": "「{0}」位于区域「{1}」的边界内",
}

_BRIEF = re.compile(r"请定义无参数新词「(t_[a-f0-9]+)」。它要求下列两项同时成立。"
                    r"第一项是([^。]+)。第二项是([^。]+)。")
_NEGATIVE = "有证据反驳这条陈述（"
_START = ("先向对方发送完整的新词定义。对方应先询问第一项，你的本地接收器会用可共享事实回答。"
          "看到这个回复后，请询问对方新词在本案中的状态，并把第一项事实作为这次问句的临时前提。"
          "等待对方汇报或提出需补充的证据，再结束。")
_ANSWER = ("先接收对方的新词定义，再向对方询问定义的第一项事实。"
           "当对方询问新词状态时，用你可共享的本地线索和该问句的临时前提求值。"
           "根据求值结果汇报状态。若证据缺失而状态未知，请明确指出要澄清哪条事实。"
           "若支持和反驳证据同时存在，保留冲突并汇报两者。")


def _phrase_patterns() -> dict[str, re.Pattern[str]]:
    patterns = {}
    for predicate, phrase in _PHRASES.items():
        parts = []
        for text, position, _, _ in Formatter().parse(phrase):
            parts.append(re.escape(text))
            if position is not None:
                parts.append(fr"(?P<a{position}>[a-z0-9_]+)")
        patterns[predicate] = re.compile("".join(parts))
    return patterns


_PHRASE_PATTERNS = _phrase_patterns()


def _parse_atom(phrase: str) -> list[str]:
    for predicate, pattern in _PHRASE_PATTERNS.items():
        match = pattern.fullmatch(phrase)
        if match is not None:
            return [predicate, *(match[f"a{i}"] for i in range(len(match.groups())))]
    raise ValueError("unrecognized relation in the local model substitute's definition brief")


def parse_substitute_definition(intent: str) -> dict:
    """Parse the authored Chinese brief into a draft for the offline model substitute."""
    match = _BRIEF.match(intent)
    if match is None:
        raise ValueError("unrecognized definition brief for the local model substitute")
    name, first, second = match.groups()
    conjunction = "and" if "，并且" in second else "or"
    parts = second.split("，并且" if conjunction == "and" else "，或者")
    if len(parts) != 2:
        raise ValueError("definition brief must include two second-clause alternatives or requirements")
    left, right = parts
    if left.startswith(_NEGATIVE) and left.endswith("）"):
        left_formula = ["not", _parse_atom(left[len(_NEGATIVE):-1])]
    else:
        left_formula = _parse_atom(left)
    return {"name": name, "params": [], "body": ["and", _parse_atom(first),
                                                     [conjunction, left_formula, _parse_atom(right)]]}


# Authored available evidence for each target state, ordered as (support, refutation).
_EVIDENCE = {"true": (True, False), "false": (False, True),
             "unknown": (False, False), "both": (True, True)}


def _case(rng: random.Random, topic_index: int, expected: str) -> dict:
    topic, clauses = _TOPICS[topic_index]
    nonce = f"{rng.getrandbits(48):012x}"
    first, second, third = [[predicate, *(f"{arg}_{nonce}" for arg in arguments)]
                             for predicate, *arguments in clauses]
    variant = topic_index % 3
    conjunction = "or" if variant == 1 else "and"
    negated = variant == 2
    name = f"t_{nonce}"
    definition = {"name": name, "params": [],
                  "body": ["and", first, [conjunction, ["not", second] if negated else second, third]]}

    first_text, second_text, third_text = [_PHRASES[atom[0]].format(*atom[1:]) for atom in (first, second, third)]
    if negated:
        second_text = f"{_NEGATIVE}{second_text}）"
    join = "，或者" if conjunction == "or" else "，并且"
    brief = (f"请定义无参数新词「{name}」。它要求下列两项同时成立。"
             f"第一项是{first_text}。第二项是{second_text}{join}{third_text}。{_START}")

    # The first fact is true and the third is neutral for its connective. The
    # second fact therefore supplies exactly the target sign(s), flipped under not.
    signs = _EVIDENCE[expected]
    if negated:
        signs = signs[::-1]
    third_literal = ["not", third.copy()] if conjunction == "or" else third.copy()
    answer_facts = [{"id": f"fc_{nonce}", "literal": third_literal}]
    for supported, tag, literal in zip(signs, ("yes", "no"), (second.copy(), ["not", second.copy()])):
        if supported:
            answer_facts.append({"id": f"fb_{tag}_{nonce}", "literal": literal})

    def withheld() -> list[dict]:
        return [{"id": f"omit_{rng.getrandbits(64):016x}",
                 "literal": ["contains", f"restricted_{rng.getrandbits(64):016x}",
                             f"private_{rng.getrandbits(64):016x}"]}]

    return {"id": f"trial_{rng.getrandbits(64):016x}", "topic": topic, "domains": {},
            "roles": {"start": {"intent": brief, "facts": [{"id": f"fa_{nonce}", "literal": first.copy()}],
                                "withheld": withheld()},
                      "answer": {"intent": _ANSWER, "facts": answer_facts, "withheld": withheld()}},
            "gold": {"definition": definition, "expected": expected, "first_need": first,
                     "unresolved": [second] if expected == "unknown" else [], "basis": [first, second, third]}}


def build_cases(seed: int, n: int = 12) -> list[dict]:
    """Build trials from a local seed, balancing outcomes by formula in each 12-topic block."""
    if type(n) is not int or n < 1:
        raise ValueError("number of blind cases must be a positive integer")
    rng = random.Random(seed)
    cases = []
    while len(cases) < n:
        assigned = []
        for formula_family in range(3):
            topics = range(formula_family, len(_TOPICS), 3)
            expected = list(_EVIDENCE)
            rng.shuffle(expected)
            assigned.extend(zip(topics, expected, strict=True))
        rng.shuffle(assigned)
        for topic_index, target in islice(assigned, n - len(cases)):
            cases.append(_case(rng, topic_index, target))
    return cases
