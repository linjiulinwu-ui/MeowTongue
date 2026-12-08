"""Check actual, scheduled, forecast and expiry times in the frozen corpus."""

from collections.abc import Callable

from experiments.question_cases import _check, _when

IDS = ("04-12", "05-12", "08-12", "10-12", "11-12", "12-12")
TIMES = {"times": [100, 200, 300]}


def _readings(source: dict, text: str, fixed: list, time: list, confusable: dict, receive: Callable) -> dict:
    positive = [*time[:-1], 100]
    query = {"act": "ask", "bind": {"?when": "times"}, "ask": ["and", *fixed, time]}
    worlds = {
        "recorded-answer": ([*fixed, positive], {100: "true"}),
        "two-unreconciled-times": ([*fixed, positive, [*time[:-1], 200]], {100: "true", 200: "true"}),
        "time-disputed": ([*fixed, positive, ["not", positive]], {100: "both"}),
        "time-explicitly-excluded": ([*fixed, ["not", positive]], {100: "false"}),
        "evidence-absent": ([], {}),
        **{name: (atoms, {}) for name, atoms in confusable.items()},
    }
    return _check(source, text, query, TIMES, worlds, receive)


def _posted(source: dict, receive: Callable) -> dict:
    posting, fee, ledger = "该手续费实际入账事件", "所指这笔手续费", "双方约定的实际入账账本"
    fixed = [["happens", posting], ["instance_of", posting, "已执行入账"],
             ["patient_of", fee, posting], ["listed_in", posting, ledger]]
    return _readings(source, "手续费什么时候入账？", fixed, ["occurs_at", posting, "?when"], {
        "planned-only": [*fixed[1:], ["scheduled_for", posting, 100]],
        "transaction-day-not-posting-time": [*fixed, ["occurs_at", "发生手续费的交易", 100]],
        "report-write-time": [*fixed, ["recorded_at", "入账报告", 100]],
        "other-fee": [*fixed[:2], ["patient_of", "另一笔手续费", posting], fixed[-1], ["occurs_at", posting, 100]],
        "wrong-ledger": [*fixed[:-1], ["listed_in", posting, "另一本账"], ["occurs_at", posting, 100]],
    }, receive)


def _expires(source: dict, receive: Callable) -> dict:
    certificate, revision = "所指证书", "该证书当前选中的正式版本"
    fixed = [["version_of", revision, certificate], ["listed_in", revision, "已核验的证书档案"]]
    return _readings(source, "证书什么时候过期？", fixed, ["expires_at", revision, "?when"], {
        "old-revision": [*fixed, ["version_of", "旧证书版本", certificate], ["expires_at", "旧证书版本", 100]],
        "issue-time": [*fixed, ["recorded_at", revision, 100]],
        "renewal-plan": [*fixed, ["scheduled_for", "更新证书的计划", 100]],
        "revocation-only": [*fixed, ["occurs_at", "撤销这张证书的事件", 100]],
    }, receive)


def _forecast(source: dict, receive: Callable) -> dict:
    rain, revision = "所指这场雨", "当前采用的降雨预报记录"
    fixed = [["describes", revision, rain], ["listed_in", revision, "已核验的当前预报单"]]
    # Bind the time to the estimate itself, not to the publication of the bulletin.
    estimate = ["estimated", revision, "停止降雨的时点", "?when", "秒"]
    query = {"act": "ask", "bind": {"?when": "times"}, "ask": ["and", *fixed, estimate]}
    positive = ["estimated", revision, "停止降雨的时点", 100, "秒"]
    return _check(source, "这场雨什么时候停？", query, TIMES, {
        "current-estimate": ([*fixed, positive], {100: "true"}),
        "alternative-estimates": ([*fixed, positive, [*positive[:3], 200, "秒"]], {100: "true", 200: "true"}),
        "disputed-estimate": ([*fixed, positive, ["not", positive]], {100: "both"}),
        "withdrawn-estimate": ([*fixed, ["not", positive]], {100: "false"}),
        "earlier-forecast": ([*fixed, ["estimated", "过去的预报", "停止降雨的时点", 100, "秒"]], {}),
        "bulletin-issue-time": ([*fixed, ["recorded_at", revision, 100]], {}),
        "actual-rain-end": ([*fixed, ["ends_at", rain, 100]], {}),
        "unrelated-estimate": ([*fixed, ["estimated", revision, "开始降雨的时点", 100, "秒"]], {}),
        "no-estimate": ([], {}),
    }, receive)


def _keeping_cat(source: dict, receive: Callable) -> dict:
    caretaker, onset = "当前问话的受话人", "所查的开始养猫事件"
    history = "受话人的养猫经历"
    first = ["measured", onset, "该照料者养猫起点的顺位", 1, "次"]
    fixed = [["happens", onset], ["instance_of", onset, "开始饲养猫"],
             ["agent_of", caretaker, onset], ["has_step", history, onset], first]
    return _readings(source, "你什么时候开始养猫的？", fixed, ["occurs_at", onset, "?when"], {
        "future-adoption-plan": [*fixed[1:], ["scheduled_for", onset, 100]],
        "ownership-without-onset": [["owns", caretaker, "其照料的猫"]],
        "meeting-without-keeping": [*fixed[:1], ["instance_of", onset, "第一次见猫"], *fixed[2:],
                                    ["occurs_at", onset, 100]],
        "different-caregiver": [*fixed[:2], ["agent_of", "另一位照料人", onset], *fixed[3:],
                                ["occurs_at", onset, 100]],
        "later-start-with-another-cat": [*fixed[:-1], [*first[:3], 2, "次"], ["occurs_at", onset, 100]],
    }, receive)


def reviewed_time_questions(corpus: dict, receive: Callable) -> list[dict]:
    return [
        _posted(corpus["04-12"], receive),
        _expires(corpus["05-12"], receive),
        _when(corpus["08-12"], "补课什么时候开始？", "所指补课场次", "当前有效的补课通知", receive, tomorrow=False),
        _forecast(corpus["10-12"], receive),
        _when(corpus["11-12"], "冰箱什么时候除霜？", "这台冰箱的下一次除霜", "当前有效的除霜计划", receive,
              tomorrow=False),
        _keeping_cat(corpus["12-12"], receive),
    ]
