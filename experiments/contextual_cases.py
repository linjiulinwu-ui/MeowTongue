"""Reviewed contextual readings for the next 24 entries of the frozen corpus."""

from collections.abc import Callable

from awlp import attitude
from experiments.contextual_time_cases import reviewed_contextual_times
from experiments.polarity_cases import trial_case
from experiments.question_cases import _check
from experiments.time_questions import _readings


PEOPLE = {"candidates": ["甲", "乙", "丙"]}
WHO = {
    "02-11": ("谁订了返程机票？", ["agent_of", "?who", "本次返程机票预订"],
              [["happens", "本次返程机票预订"], ["patient_of", "这张返程机票", "本次返程机票预订"]],
              ["patient_of", "?who", "本次返程机票预订"]),
    "03-11": ("谁是今天的值班医生？", ["listed_in", "?who", "今日本门诊医生值班表"],
              [["listed_in", "今日本门诊医生值班表", "本门诊今日生效名单"]],
              ["listed_in", "?who", "昨日本门诊医生值班表"]),
    "04-11": ("谁批准了这笔支出？", ["agent_of", "?who", "本笔支出的正式批准事件"],
              [["happens", "本笔支出的正式批准事件"], ["patient_of", "这笔支出", "本笔支出的正式批准事件"]],
              ["agent_of", "?who", "本笔支出录入事件"]),
    "05-11": ("谁触发了发布任务？", ["agent_of", "?who", "本发布任务的触发事件"],
              [["happens", "本发布任务的触发事件"], ["causes", "本发布任务的触发事件", "所问发布任务的启动"]],
              ["agent_of", "?who", "所问发布任务的后续执行"]),
    "06-11": ("谁校准了天平？", ["agent_of", "?who", "这台天平的本轮校准"],
              [["happens", "这台天平的本轮校准"], ["patient_of", "所指天平", "这台天平的本轮校准"]],
              ["agent_of", "?who", "这台天平的读数登记"]),
    "07-11": ("谁把盐放进了糖罐？", ["agent_of", "?who", "本次入罐事件"],
              [["happens", "本次入罐事件"], ["patient_of", "这份盐", "本次入罐事件"],
               ["changes_state", "本次入罐事件", "这份盐", "罐外", "所指糖罐内"]],
              ["agent_of", "?who", "之前装糖入同一罐的事件"]),
    "08-11": ("谁还没交学费？", ["not", ["listed_in", "?who", "本批本期学费实缴表"]],
              [["listed_in", "?who", "本批本期应交学费学生"]],
              ["listed_in", "?who", "另一期欠费记录"]),
    "09-11": ("谁有权代表出租方签约？", ["authorized", "?who", "代出租方签约", "双方所指的合同"],
              [["listed_in", "代出租方签约", "本合同可核验的代理事项"]],
              ["signed_by", "这份合同", "?who"]),
    "10-11": ("谁负责修排水沟？", ["responsible_for", "?who", "所指排水沟维修任务"],
              [["patient_of", "所指排水沟", "所指排水沟维修任务"]],
              ["agent_of", "?who", "所指排水沟维修任务"]),
}


def _ground(value: list, name: str, variable: str = "?who") -> list:
    return [_ground(part, name, variable) if isinstance(part, list) else name if part == variable else part
            for part in value]


def _opposite(atom: list) -> list:
    return atom[1] if atom[0] == "not" else ["not", atom]


def _who(source: dict, spec: tuple, receive: Callable) -> dict:
    text, role, context, decoy = spec
    def facts(name: str) -> list:
        return [_ground(atom, name) for atom in context]
    actor, other = _ground(role, "甲"), _ground(role, "乙")
    base = facts("甲")
    query = {"act": "ask", "bind": {"?who": "candidates"}, "ask": ["and", *context, role]}
    return _check(source, text, query, PEOPLE, {
        "supported-role": ([*base, actor], {"甲": "true"}),
        "two-supported-roles": ([*base, *facts("乙"), actor, other], {"甲": "true", "乙": "true"}),
        "evidence-in-conflict": ([*base, actor, _opposite(actor)], {"甲": "both"}),
        "explicit-role-refutation": ([*base, _opposite(actor)], {"甲": "false"}),
        "lookalike-not-the-role": ([*base, _ground(decoy, "甲")], {}),
        "unverified-scope": ([actor, *base[:-1]], {}),
        "only-outside-the-agreement": ([*facts("丁"), _ground(role, "丁")], {}),
        "no-evidence": ([], {}),
    }, receive)


STANCE = {
    "02-07": ("我觉得换乘时间太短。", "belief", ["instance_of", "所指两段行程的换乘余量", "低于说话者可接受水平"]),
    "03-07": ("我担心赶不上复诊。", "concern", ["not", ["instance_of", "本病例的复诊抵达",
                                                      "在含最迟报到时刻的有效报到区间内"]]),
    "07-07": ("我觉得这锅汤有点咸。", "belief", ["instance_of", "这锅汤的咸味", "超过说话者目标咸度少许"]),
    "10-07": ("我觉得今年的风比去年强。", "belief", ["instance_of", "同一地点今去年风况对照", "今年风势强于去年"]),
    "11-07": ("我觉得洗衣液的味道太浓。", "belief", ["instance_of", "所指洗衣液的气味", "超过说话者可接受浓度"]),
    "12-07": ("我一直以为鲸是鱼。", "continued", ["subclass_of", "交谈中鲸的类别", "交谈中鱼的类别"]),
}


def _stance(source: dict, spec: tuple, receive: Callable) -> dict:
    text, kind, content = spec
    holder = "本句说话者"
    record, utterance = "本句所报告的心理状态", "本轮话语"
    if kind == "belief":
        atoms = [attitude.assertion(holder, content)["claim"]]
    elif kind == "concern":
        atoms = [["instance_of", record, "针对所引命题的忧虑"], ["agent_of", holder, record],
                 ["happens", record], ["describes", record, attitude.quote(content)]]
    else:
        prior = attitude.assertion(holder, content, "prior-belief", record=record, utterance=utterance)["claim"]
        atoms = [*prior[1:], ["starts_at", record, "此前持续信念时段的起点"],
                 ["ends_at", record, "此前持续信念时段的终点"]]
    head, last = atoms[:-1], atoms[-1]
    claim = ["and", *atoms] if head else last
    wrong = [["另一个人" if part == holder else part for part in atom] for atom in atoms]
    result = trial_case(source, text, {"act": "assert", "claim": claim}, {"act": "ask", "ask": claim}, {}, {
        "scoped-attitude": (atoms, "true"), "explicitly-denied": ([*head, _opposite(last)], "false"),
        "conflicting-stance": ([*atoms, _opposite(last)], "both"),
        "another-holder": (wrong, "unknown"), "only-content": ([content], "unknown"),
        "attitude-despite-contrary-world-evidence": ([*atoms, _opposite(content)], "true"),
        "one-required-link-missing": (head, "unknown"),
    }, "心理状态归属于本句说话者；所引命题的真假由独立证据决定。", receive)
    check = {"act": "ask", "ask": content}
    facts = [{"id": f"stance:{index}", "literal": atom} for index, atom in enumerate(atoms)]
    reply = receive(check, facts, {})
    if reply["state"] != "unknown":
        raise ValueError(f"{source['id']}: a stance leaked into facts about its content")
    return {**result, "quoted_question": check, "quote_trial": {"facts": facts, "expected": "unknown", "reply": reply}}


def _earliest(source: dict, receive: Callable) -> dict:
    schedule = "本病案复诊当前已核实可预约表"
    available = ["listed_in", "?when", schedule]
    earlier = ["listed_in", "?earlier", schedule]
    form = ["and", available, ["forall", {"?earlier": "times"},
                              ["or", ["ge", "?earlier", "?when"], ["not", earlier]]]]
    domains = {"times": [100, 200, 300]}
    first, second, third = [["listed_in", time, schedule] for time in domains["times"]]
    return _check(source, "最早什么时候能复诊？", {"act": "ask", "ask": form, "bind": {"?when": "times"}}, domains, {
        "earliest-offered": ([first, second], {100: "true", 200: "false", 300: "false"}),
        "earlier-slot-unchecked": ([second], {300: "false"}),
        "earlier-slot-explicitly-unavailable": ([second, ["not", first]], {100: "false", 200: "true", 300: "false"}),
        "last-is-earliest-after-exclusions": ([third, ["not", first], ["not", second]],
                                             {100: "false", 200: "false", 300: "true"}),
        "contested-earlier-slot": ([first, ["not", first], second], {100: "both", 200: "both", 300: "false"}),
        "other-patient-window": ([["listed_in", 100, "另一病例复诊可预约表"]], {}),
    }, receive)


def _remaining(source: dict, receive: Callable) -> dict:
    times = {"minutes": [5, 10, 15]}
    estimate = ["estimated", "这锅汤当前炉况", "从发话起的剩余烹煮时长", "?duration", "分钟"]
    goal = ["describes", "这锅汤当前炉况", "本锅达到交谈双方确认的熟度"]
    now = [*estimate[:3], 10, "分钟"]
    return _check(source, "汤还要煮多久？", {"act": "ask", "bind": {"?duration": "minutes"}, "ask": ["and", goal, estimate]},
                  times, {
        "remaining-from-now": ([goal, now], {10: "true"}),
        "competing-estimates": ([goal, now, [*estimate[:3], 15, "分钟"]], {10: "true", 15: "true"}),
        "conflicting-reading": ([goal, now, ["not", now]], {10: "both"}),
        "estimated-duration-rejected": ([goal, ["not", now]], {10: "false"}),
        "elapsed-rather-than-remaining": ([goal, [*now[:2], "到发话时已煮时长", 10, "分钟"]], {}),
        "different-pot": ([goal, [now[0], "另一锅汤当前炉况", *now[2:]]], {}),
        "duration-without-target-doneness": ([now], {}),
    }, receive)


def _lease(source: dict, receive: Callable) -> dict:
    fixed = [["version_of", "本租约生效版本", "双方所指租赁合同"],
             ["listed_in", "本租约生效版本", "已核验生效租赁文件表"]]
    return _readings(source, "租期什么时候届满？", fixed, ["expires_at", "本租约生效版本", "?when"], {
        "original-version-expiry": [*fixed, ["expires_at", "本租约旧版本", 100]],
        "signature-date": [*fixed, ["recorded_at", "本租约生效版本", 100]],
        "early-termination-only": [*fixed, ["occurs_at", "当事人提前解除合同事件", 100]],
    }, receive)


SIX = {"01-01", "03-05", "03-20", "05-20", "09-05", "10-05"}
IDS = WHO.keys() | STANCE.keys() | SIX | {"03-12", "07-12", "09-12"}


def reviewed_contexts(corpus: dict, receive: Callable) -> list[dict]:
    rows = [_who(corpus[key], value, receive) for key, value in WHO.items()]
    rows.extend(_stance(corpus[key], value, receive) for key, value in STANCE.items())
    rows.extend((_earliest(corpus["03-12"], receive), _remaining(corpus["07-12"], receive), _lease(corpus["09-12"], receive)))
    rows.extend(reviewed_contextual_times(corpus, receive))
    if {case["id"] for case in rows} != IDS or len(rows) != len(IDS):
        raise ValueError("contextual cohort differs from its review manifest")
    return rows
