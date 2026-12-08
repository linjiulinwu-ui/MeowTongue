"""Frozen exact counts and scoped comparisons using the public numeric operators."""

from collections.abc import Callable
from dataclasses import dataclass

from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Count:
    text: str
    quantity: int
    scope: str
    membership: list
    wrong_scope: list


COUNTS = {
    "01-03": Count("今天有三个人值班。", 3, "发话地今天的实际当班名册，按人员身份计数，同一人出现多班仍算一个。",
                   ["listed_in", "?member", "今天实际值班人员名单"], ["listed_in", "?member", "昨天实际值班人员名单"]),
    "03-03": Count("下午还剩四个号。", 4, "锁定查询时刻和当天午后的可预约号池，独立编号，取消后需有重回该池的证据。",
                   ["listed_in", "?member", "本次查询时下午仍可预约号池"], ["listed_in", "?member", "当日上午仍可预约号池"]),
    "05-03": Count("队列里有六条失败消息。", 6, "按本次检查的目标队列和实际失败状态统计消息 ID，而非重传失败次数。",
                   ["listed_in", "?member", "本次检查目标队列的失败消息集合"], ["listed_in", "?member", "另一条队列的失败消息集合"]),
    "06-03": Count("本批次有七份合格样本。", 7, "按双方约定的检验标准和该批次的实物样本计数，重复测量不是额外样本。",
                   ["listed_in", "?member", "本批检验合格样本清单"], ["listed_in", "?member", "上一批检验合格样本清单"]),
    "08-03": Count("班上有九个人缺席。", 9, "按所指班级本节课的正式点名册计数，缺席和迟到分别记。",
                   ["listed_in", "?member", "这节课本班实际缺席名单"], ["listed_in", "?member", "这节课本班迟到名单"]),
    "10-03": Count("地里种了十一棵梨树。", 11, "按核对日期和所指地块清点已经种下的独立梨树，待种苗不计。",
                   ["listed_in", "?member", "本地块已种梨树清单"], ["listed_in", "?member", "本地块待种梨苗清单"]),
    "12-03": Count("小周读完了十三本书。", 13, "在双方指认的阅读统计期内按书计，小周读完才成立，重复读同一本仍计一次。",
                   ["listed_in", "?member", "该期小周读完的书目"], ["listed_in", "?member", "该期小周尚在读的书目"]),
}


@dataclass(frozen=True)
class Comparison:
    text: str
    scope: str
    left: str
    right: str
    property: str
    unit: str
    passing: int
    failing: int
    baseline: int
    test: list


COMPARISONS = {
    "01-18": Comparison("昨天到场的人比今天多。", "同一活动的两份完整点名表按当地日期分别去重，比较实际到场人数。",
                        "昨天点名核对", "今天点名核对", "实际人数", "人", 9, 8, 8, ["gt", "?left", "?right"]),
    "02-18": Comparison("高铁比大巴快半小时。", "按双方约定的同路线和相同起止地点比较总耗时，差额恰好三十分钟。",
                        "所指高铁方案计时", "所指大巴方案计时", "同范围行程耗时", "分钟", 60, 61, 90,
                        ["eq", ["sub", "?right", "?left"], 30]),
    "03-18": Comparison("我昨天的体温比今天高。", "比较发话者昨天和今天按同一方法取得的所指体温，采用摄氏度的十分之一整数。",
                        "发话者昨天的体温测次", "发话者今天的体温测次", "体温", "十分之一摄氏度", 381, 373, 373,
                        ["gt", "?left", "?right"]),
    "05-18": Comparison("新版本比上一版多占两百兆内存。", "在相同负载和观测点比较同一种内存口径，双方在本例把「兆」约定为 MiB。",
                        "新版固定负载内存记录", "前版固定负载内存记录", "常驻内存", "MiB", 600, 599, 400,
                        ["eq", ["sub", "?left", "?right"], 200]),
    "06-18": Comparison("第二组均值比第一组高两倍。", "双方已澄清本句指增量为第一组均值的两倍，最终值为三倍。另验两倍最终值。",
                        "第二组经同法重算的均值", "第一组经同法重算的均值", "该实验读数均值", "统一刻度", 60, 40, 20,
                        ["and", ["gt", "?right", 0], ["eq", ["sub", "?left", "?right"], ["mul", 2, "?right"]]]),
    "07-18": Comparison("今天的面团比昨天软。", "先约定同一按压方法和刻度，数值越高代表越软，然后比较两个实际测次。",
                        "今天这批面团测次", "昨天那批面团测次", "约定按压柔软度", "柔软度级", 6, 4, 4,
                        ["gt", "?left", "?right"]),
    "08-18": Comparison("这题比上一题简单得多。", "本次评审采用同标尺的难度分数，分数越高越难。双方约定「得多」为至少差四级。",
                        "当前题按同表评定", "上一题按同表评定", "联合难度级", "难度级", 4, 5, 8,
                        ["ge", ["sub", "?right", "?left"], 4]),
    "10-18": Comparison("今年亩产比去年低一成。", "同地块、同作物和同亩产口径。去年基数须正，按整数量值做精确交叉相乘。",
                        "今年同地块产量账", "去年同地块产量账", "单位面积产量", "千克每亩", 450, 451, 500,
                        ["and", ["gt", "?right", 0], ["eq", ["mul", 10, "?left"], ["mul", 9, "?right"]]]),
}


def _review_count(ident: str, spec: Count, corpus: dict, receive: Callable) -> dict:
    members = [f"{ident}/项{i}" for i in range(1, spec.quantity + 2)]
    facts = [[element if element != "?member" else key for element in spec.membership] for key in members]
    wrong_scope = [[element if element != "?member" else key for element in spec.wrong_scope] for key in members]
    complete = ["completed", f"{spec.membership[-1]}全面核对"]
    last, selected = facts[-1], facts[:-1]
    excluded = ["not", last]
    formula = ["and", complete, ["count.exactly", spec.quantity, {"?member": "count_roster"}, spec.membership]]
    worlds = {
        "exact-with-audited-roster": ([complete, *selected, excluded], "true"),
        "too-many": ([complete, *facts], "false"),
        "too-few": ([complete, *selected[:-1], ["not", selected[-1]], excluded], "false"),
        "conflicting-last-entry": ([complete, *facts, excluded], "both"),
        "missing-last-entry": ([complete, *selected], "unknown"),
        "unchecked-roster": ([*selected, excluded], "unknown"),
        "same-ids-different-roster": ([complete, *wrong_scope], "unknown"),
    }
    return trial_case(corpus[ident], spec.text, {"act": "assert", "claim": formula}, {"act": "ask", "ask": formula},
                      {"count_roster": members}, worlds, spec.scope, receive)


def _review_comparison(ident: str, spec: Comparison, corpus: dict, receive: Callable) -> dict:
    left = ["measured", spec.left, spec.property, "?left", spec.unit]
    right = ["measured", spec.right, spec.property, "?right", spec.unit]
    ledger = ["completed", f"{ident}/双侧测次与量值范围已核对"]
    formula = ["and", ledger, ["exists", {"?left": "left_readings", "?right": "right_readings"},
                               ["and", left, right, spec.test]]]
    good = [*left[:3], spec.passing, spec.unit]
    bad = [*left[:3], spec.failing, spec.unit]
    reference = [*right[:3], spec.baseline, spec.unit]
    rebutted = ["not", good]
    worlds = {
        "agreed-measurements": ([ledger, good, reference], "true"),
        "boundary-or-wrong-difference": ([ledger, bad, reference, rebutted], "false"),
        "conflicting-measurement": ([ledger, good, bad, reference, rebutted], "both"),
        "only-one-side": ([ledger, good], "unknown"),
        "other-unit": ([ledger, [*good[:-1], "另一单位"], reference], "unknown"),
        "unchecked-comparability": ([good, reference], "unknown"),
        "only-an-estimate": ([ledger, ["estimated", *good[1:]], reference], "unknown"),
    }
    return trial_case(corpus[ident], spec.text, {"act": "assert", "claim": formula}, {"act": "ask", "ask": formula},
                      {"left_readings": [spec.passing, spec.failing], "right_readings": [spec.baseline]},
                      worlds, spec.scope, receive)


def reviewed_measurements(corpus: dict, receive: Callable) -> list[dict]:
    return [*(_review_count(key, spec, corpus, receive) for key, spec in COUNTS.items()),
            *(_review_comparison(key, spec, corpus, receive) for key, spec in COMPARISONS.items())]
