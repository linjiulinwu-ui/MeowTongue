"""Frozen term definitions with explicit event, calendar and evidence boundaries."""

from collections.abc import Callable
from dataclasses import dataclass

from experiments.definition_cases import evaluate, witness


@dataclass(frozen=True)
class Word:
    text: str
    name: str
    sample: str
    gloss: str
    category: str
    condition: list
    evidence: tuple[list, ...]
    confusable: tuple[list, ...]
    domains: dict | None = None


def duration(item: str, metric: str, seconds: int, *, lower: int = 0) -> list:
    return witness("?elapsed", ["measured", item, metric, "?elapsed", "秒"],
                   ["and", ["ge", "?elapsed", lower], ["le", "?elapsed", seconds]])


WORDS = {
    "02-15": Word("我们把当天来回的行程叫作折返游。", "折返游", "海滨本次行程",
                  "在双方确认的同一个当地民用日内实际出发、回到起点的同一趟行程。", "实际往返行程",
                  ["and", ["during", "?item", "本次出发地的当地民用日"], ["happens", "?item"],
                   witness("?out", ["has_step", "?item", "?out"], ["and", ["happens", "?out"],
                    ["instance_of", "?out", "由约定起点出发"],
                    witness("?ret", ["has_step", "?item", "?ret"], ["and", ["happens", "?ret"],
                      ["instance_of", "?ret", "实际回到同一起点"], ["before", "?out", "?ret"]])])],
                  (["during", "?item", "本次出发地的当地民用日"], ["happens", "?item"],
                   ["has_step", "?item", "本次出门"], ["happens", "本次出门"], ["instance_of", "本次出门", "由约定起点出发"],
                   ["has_step", "?item", "本次回家"], ["happens", "本次回家"], ["instance_of", "本次回家", "实际回到同一起点"],
                   ["before", "本次出门", "本次回家"]),
                  (["during", "?item", "跨两个当地民用日"],)),
    "03-15": Word("把初诊后七天内的回访叫作短访。", "短访", "预约号甲的本次回访",
                  "同一病案实际初诊结束后七个完整日以内实际完成的回访，计算含第七日界点。", "实际医疗回访",
                  ["and", ["happens", "?item"], ["has_step", "所指病案", "?item"],
                   ["has_step", "所指病案", "本案实际初诊"], ["happens", "本案实际初诊"],
                   duration("?item", "距本案实际初诊结束", 604800, lower=1)],
                  (["happens", "?item"], ["has_step", "所指病案", "?item"],
                   ["has_step", "所指病案", "本案实际初诊"], ["happens", "本案实际初诊"],
                   ["measured", "?item", "距本案实际初诊结束", 604800, "秒"]),
                  (["measured", "?item", "距本案实际初诊结束", 604801, "秒"],)),
    "04-15": Word("把跨月到账的预付款叫作迟入款。", "迟入款", "该合同预付款甲",
                  "所指账本中，预付款实际发出和确认到账分别落在前后不同账月。", "预付款",
                  ["and", ["patient_of", "?item", "所指实际转出"], ["patient_of", "?item", "所指实际到账"],
                   ["happens", "所指实际转出"], ["happens", "所指实际到账"],
                   ["during", "所指实际转出", "约定账本上一个月"], ["during", "所指实际到账", "约定账本之后的月份"],
                   ["before", "所指实际转出", "所指实际到账"]],
                  (["patient_of", "?item", "所指实际转出"], ["patient_of", "?item", "所指实际到账"],
                   ["happens", "所指实际转出"], ["happens", "所指实际到账"],
                   ["during", "所指实际转出", "约定账本上一个月"], ["during", "所指实际到账", "约定账本之后的月份"],
                   ["before", "所指实际转出", "所指实际到账"]),
                  (["scheduled_for", "所指实际到账", "约定账本之后的月份"],)),
    "05-15": Word("把自动恢复的短时告警叫作瞬警。", "瞬警", "温度探针告警甲",
                  "同一告警真实发出并在约定的两分钟内由系统自动恢复。", "实际告警",
                  ["and", ["happens", "?item"],
                   witness("?reset", ["patient_of", "?item", "?reset"], ["and", ["happens", "?reset"],
                     ["instance_of", "?reset", "系统自动恢复事件"], ["before", "?item", "?reset"],
                     duration("?reset", "距该告警实际发出", 120)])],
                  (["happens", "?item"], ["patient_of", "?item", "本次恢复"], ["happens", "本次恢复"],
                   ["instance_of", "本次恢复", "系统自动恢复事件"], ["before", "?item", "本次恢复"],
                   ["measured", "本次恢复", "距该告警实际发出", 120, "秒"]),
                  (["instance_of", "本次恢复", "人员手动复位"],)),
    "06-15": Word("把混合前的第一次读数叫作起始读数。", "起始读数", "实验甲第一测次",
                  "实际属于该实验批次、由完整测序确认排第一且在同一次混合前的读数。", "实际读数",
                  ["and", ["happens", "?item"], ["has_step", "该实验批次", "?item"],
                   ["has_step", "该实验批次", "该批次实际混合"], ["happens", "该批次实际混合"],
                   ["completed", "该批读数顺位已核验"], ["measured", "?item", "该批实际读数顺位", 1, "位"],
                   ["before", "?item", "该批次实际混合"]],
                  (["happens", "?item"], ["has_step", "该实验批次", "?item"],
                   ["has_step", "该实验批次", "该批次实际混合"], ["happens", "该批次实际混合"],
                   ["completed", "该批读数顺位已核验"], ["measured", "?item", "该批实际读数顺位", 1, "位"],
                   ["before", "?item", "该批次实际混合"]),
                  (["measured", "?item", "另一批实际读数顺位", 1, "位"],)),
    "09-15": Word("把未经事先批准的分包称为擅自分包。", "擅自分包", "账册中记录的甲分包",
                  "实际分包且对该组织、该合同和该行动有明确证据证明行动前未获批准。", "实际分包活动",
                  ["and", ["happens", "?item"], ["agent_of", "所指分包方", "?item"],
                   ["part_of", "?item", "所指正式合同"], ["not", ["authorized", "所指分包方", "执行前批准的分包", "?item"]]],
                  (["happens", "?item"], ["agent_of", "所指分包方", "?item"], ["part_of", "?item", "所指正式合同"],
                   ["not", ["authorized", "所指分包方", "执行前批准的分包", "?item"]]),
                  (["authorized", "所指分包方", "完成后补批的分包", "?item"],)),
    "10-15": Word("把雨后次日清晨采的茶叫作雨后头采。", "雨后头采", "东坡茶小批甲",
                  "同一茶地实际降雨后的下一当地民用日，在约定清晨时段实际采出的茶。", "实际采出茶批",
                  ["and", ["happens", "茶地上一当地日降雨"], ["located", "茶地上一当地日降雨", "所指茶地"],
                   witness("?pick", ["result_of", "?item", "?pick"], ["and", ["happens", "?pick"],
                     ["located", "?pick", "所指茶地"], ["during", "?pick", "经核定的雨后次日清晨"],
                     ["before", "茶地上一当地日降雨", "?pick"]])],
                  (["happens", "茶地上一当地日降雨"], ["located", "茶地上一当地日降雨", "所指茶地"],
                   ["result_of", "?item", "本次采摘"], ["happens", "本次采摘"], ["located", "本次采摘", "所指茶地"],
                   ["during", "本次采摘", "经核定的雨后次日清晨"], ["before", "茶地上一当地日降雨", "本次采摘"]),
                  (["during", "本次采摘", "另一当地日清晨"],)),
    "11-15": Word("我们把每周一次的集中整理叫作周清。", "周清", "办公室整理安排甲",
                  "在双方约定的完整观测周名册内，同一集中整理安排每周恰有一次实际完成。", "集中整理安排",
                  ["and", ["completed", "该安排观测周名册核完"],
                   ["forall", {"?week": "weeks"}, ["count.exactly", 1, {"?slot": "slots"},
                     ["and", ["has_step", "?item", "?slot"], ["during", "?slot", "?week"], ["completed", "?slot"]]]]],
                  (["completed", "该安排观测周名册核完"], ["has_step", "?item", "甲周整理"], ["has_step", "?item", "乙周整理"],
                   ["during", "甲周整理", "甲周"], ["during", "乙周整理", "乙周"], ["completed", "甲周整理"], ["completed", "乙周整理"],
                   ["not", ["during", "甲周整理", "乙周"]], ["not", ["during", "乙周整理", "甲周"]]),
                  (["scheduled_for", "乙周整理", "乙周"],), {"weeks": ["甲周", "乙周"], "slots": ["甲周整理", "乙周整理"]}),
    "12-15": Word("我们把只在晚上出现的猫叫作夜猫邻居。", "夜猫邻居", "本窗前识别的甲猫",
                  "就双方约定且已完成核对的观察窗而言，有夜间出现证据，所有日间查点均有实际未出现证据的猫。", "猫",
                  ["and", ["completed", "本窗前昼夜观察已经结束"], ["participant_in", "?item", "本轮窗前夜查"],
                   ["forall", {"?slot": "daytime"}, ["not", ["participant_in", "?item", "?slot"]]]],
                  (["completed", "本窗前昼夜观察已经结束"], ["participant_in", "?item", "本轮窗前夜查"],
                   ["not", ["participant_in", "?item", "本轮窗前日查甲"]],
                   ["not", ["participant_in", "?item", "本轮窗前日查乙"]]),
                  (["participant_in", "本窗前识别的乙猫", "本轮窗前夜查"],),
                  {"daytime": ["本轮窗前日查甲", "本轮窗前日查乙"]}),
}

DECOY_SLOT = {"02-15": 0, "03-15": 4, "04-15": 3, "05-15": 3, "06-15": 5,
              "09-15": 3, "10-15": 5, "11-15": 6, "12-15": 1}


def reviewed_scoped_words(corpus: dict, receive: Callable) -> list[dict]:
    result = []
    for ident, spec in WORDS.items():
        def ground(form: list) -> list:
            return [ground(term) if isinstance(term, list) else spec.sample if term == "?item" else term for term in form]

        category = ["instance_of", spec.sample, spec.category]
        facts = [category, *(ground(row) for row in spec.evidence)]
        denied = ["not", category]
        worlds = {"fits-agreed-definition": (facts, "true"), "category-refuted": ([denied], "false"),
                  "conflicting-category": ([*facts, denied], "both"), "category-alone": ([category], "unknown")}
        worlds["last-required-evidence-missing"] = (facts[:-1], "unknown")
        slot = DECOY_SLOT[ident] + 1
        decoy = [*facts[:slot], *(ground(atom) for atom in spec.confusable), *facts[slot + 1:]]
        worlds["different-context-only"] = (decoy, "unknown")
        body = ["and", ["instance_of", "?item", spec.category], spec.condition]
        result.append(evaluate(corpus, ident, spec.text, spec.name, spec.sample, spec.gloss,
                               body, worlds, receive=receive, domains=spec.domains))
    return result
