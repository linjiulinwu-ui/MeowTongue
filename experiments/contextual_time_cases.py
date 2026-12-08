"""Explicit contextual and temporal readings separated from plans and permissions."""

from collections.abc import Callable

from awlp.attitude import quote
from experiments.polarity_cases import trial_case


def _review(source: dict, text: str, atoms: list, confusable: list, scope: str, receive: Callable) -> dict:
    claim = ["and", *atoms]
    return trial_case(source, text, {"act": "assert", "claim": claim}, {"act": "ask", "ask": claim}, {}, {
        "same-context": (atoms, "true"), "explicit-refutation": ([*atoms[:-1], ["not", atoms[-1]]], "false"),
        "conflicting-records": ([*atoms, ["not", atoms[-1]]], "both"),
        "wrong-context": ([*atoms[:-1], confusable], "unknown"), "required-link-missing": (atoms[:-1], "unknown"),
    }, scope, receive)


def _arrival(source: dict, receive: Callable) -> dict:
    arrival = "小林本次到会议室的抵达"
    return _review(source, "小林已经到了会议室。", [
        ["agent_of", "小林", arrival], ["located", arrival, "双方指认的会议室"],
        ["happens", arrival], ["before", arrival, "本句发话"],
    ], ["before", "小林在会后进隔壁室的另一次抵达", "本句发话"], "以本次发话时刻为‘已经’的参照。", receive)


def _offset(source: dict, text: str, first: list, second: list, start: int, seconds: int,
            scope: str, receive: Callable) -> dict:
    then = start + seconds
    domain = {"first": [start, start + 60], "second": [then]}
    offsets = ["exists", {"?start": "first", "?end": "second"}, ["and",
               [*first, "?start"], [*second, "?end"], ["eq", ["add", "?start", seconds], "?end"]]]
    early, late, other = [*first, start], [*second, then], [*first, start + 60]
    observed = [["happens", first[1]], ["happens", second[1]]]
    goal = ["and", *observed, offsets]
    return trial_case(source, text, {"act": "request", "goal": goal}, {"act": "ask", "ask": goal}, domain, {
        "exact-offset-observed": ([*observed, early, late], "true"),
        "wrong-offset-with-exclusion": ([*observed, other, ["not", early], late], "false"),
        "wrong-offset-without-exclusion": ([*observed, other, late], "unknown"),
        "timing-conflicted": ([*observed, early, ["not", early], late], "both"),
        "only-a-planned-second-step": ([observed[0], early, ["scheduled_for", second[1], then]], "unknown"),
        "second-clock-from-a-different-event": ([*observed, early, [second[0], "其他事件", then]], "unknown"),
    }, scope, receive)


def _report(source: dict, receive: Callable) -> dict:
    speaker, utterance = "上句指认的她", "她就这项检查的本次发话"
    permission = ["authorized", "所指受检人", "免去", "上句指认的本次检查"]
    attributed = ["describes", utterance, quote(permission)]
    claim = ["and", ["agent_of", speaker, utterance], ["happens", utterance], attributed]
    context = claim[1:-1]
    case = trial_case(source, "她说那项检查可以免做。", {"act": "report", "source": speaker, "claim": permission},
                      {"act": "ask", "ask": claim}, {}, {
        "source-reported-permission": ([*context, attributed], "true"),
        "source-did-not-say-it": ([*context, ["not", attributed]], "false"),
        "source-quotation-disputed": ([*context, attributed, ["not", attributed]], "both"),
        "valid-permission-with-no-report": ([permission], "unknown"),
        "report-about-another-test": ([*context, ["describes", utterance, quote([*permission[:-1], "另一项检查"])]], "unknown"),
        "report-even-though-permission-is-denied": ([*context, attributed, ["not", permission]], "true"),
    }, "报道的是有特定出处的说法；发话、实际豁免授权和实际未做分别留证。", receive)
    query = {"act": "ask", "ask": permission}
    facts = [{"id": f"quote:{index}", "literal": atom} for index, atom in enumerate([*context, attributed])]
    reply = receive(query, facts, {})
    if reply["state"] != "unknown":
        raise ValueError("the attributed quotation became authority to omit the test")
    return {**case, "quoted_question": query, "quote_trial": {"facts": facts, "expected": "unknown", "reply": reply}}


def _retry(source: dict, receive: Callable) -> dict:
    process, first, second = "所指任务这轮重试", "第一轮重试实例", "第二轮重试实例"
    atoms = [["has_step", process, first], ["has_step", process, second], ["measured", first, "重试顺位", 1, "次"],
             ["measured", second, "重试顺位", 2, "次"], ["instance_of", first, "已经结束的失败尝试"],
             ["instance_of", second, "已经结束的失败尝试"]]
    return _review(source, "第二次重试也失败了。", atoms, ["instance_of", "不同任务的第二次重试", "已经结束的失败尝试"],
                   "‘也’承接同一轮的第一次失败；尚未结束的重试不作为失败。", receive)


def _delivery_window(source: dict, receive: Callable) -> dict:
    delivery, last = 1000, 1000 + 3 * 86400
    domains = {"instants": [delivery, delivery + 1, last, last + 1]}
    anchor = ["occurs_at", "本轮通知的实际送达", delivery]
    permit = ["authorized", "本通知收件人", "对本通知提出异议的有效时点", "?t"]
    interval = ["and", ["gt", "?t", delivery], ["le", "?t", last]]
    claim = ["and", anchor, ["forall", {"?t": "instants"}, ["iff", interval, permit]]]
    values = [[*permit[:-1], value] for value in domains["instants"]]
    expected = [["not", values[0]], values[1], values[2], ["not", values[3]]]
    return trial_case(source, "通知送达后三日内可以提出异议。", {"act": "assert", "claim": claim},
                      {"act": "ask", "ask": claim}, domains, {
        "right-without-actually-objecting": ([anchor, *expected], "true"),
        "boundary-permission-explicitly-denied": ([anchor, *expected[:2], ["not", values[2]], expected[3]], "false"),
        "conflicting-last-slot": ([anchor, *expected, ["not", values[2]]], "both"),
        "last-slot-not-checked": ([anchor, *expected[:2], expected[3]], "unknown"),
        "notice-only-sent": ([["occurs_at", "通知发出", delivery], *expected], "unknown"),
        "objection-exercised-without-proof-of-right": ([anchor, ["occurs_at", "实际提出异议", last]], "unknown"),
    }, "协议教学夹具采用从已核实送达时刻起计的 72 小时窗，末端包含，具体日历规则须另约。", receive)


def reviewed_contextual_times(corpus: dict, receive: Callable) -> list[dict]:
    return [
        _arrival(corpus["01-01"], receive),
        _offset(corpus["03-05"], "抽血前八小时开始禁食。", ["starts_at", "本计划禁食"], ["occurs_at", "所指抽血"],
                1000, 8 * 3600, "冻结句作指示解读，用虚构时点测试两端耦合。", receive),
        _report(corpus["03-20"], receive),
        _retry(corpus["05-20"], receive),
        _delivery_window(corpus["09-05"], receive),
        _offset(corpus["10-05"], "施肥两天后再浇水。", ["ends_at", "本地块这轮施肥"], ["starts_at", "本地块这轮浇水"],
                1000, 2 * 86400, "冻结句作指示解读，约定施肥实际结束到浇水实际开始相隔 48 小时。", receive),
    ]
