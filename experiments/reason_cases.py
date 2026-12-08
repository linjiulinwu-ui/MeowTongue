"""Evidence trials for the frozen why questions and their agreed contexts."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from awlp import reason_question
from experiments.question_cases import _check


@dataclass(frozen=True)
class Reading:
    text: str
    mode: Literal["cause", "basis"]
    target: str
    candidates: tuple[str, str, str]
    scope: str
    facts: tuple[list, ...]


CASES = {
    "01-13": Reading("为什么改到西门集合？", "basis", "这次更改集合点的决定",
                     ("原门口不再开放", "西门有足够等候空间", "缩短全组步行距离"),
                     "问已作出的决定及其所用理由，集合地点与决议版本由会话指认。",
                     (["happens", "这次更改集合点的决定"], ["listed_in", "这次更改集合点的决定", "当前有效集合通知"],
                      ["changes_state", "这次更改集合点的决定", "集合地点", "双方已指认的旧地点", "西门"])),
    "02-13": Reading("为什么这一段要换车？", "basis", "该段需要换车的判断",
                     ("前后区间由不同班次承运", "原车辆临时退出服务", "另一车型才获准进入后段线路"),
                     "按所指路线当前行车方案问换车依据，实际已经换车是另一项证据。",
                     (["listed_in", "该段需要换车的判断", "当前行车方案"],
                      ["valid_for", "当前行车方案", "双方指认的行程区段"],
                      ["describes", "该段需要换车的判断", "该区段的换车要求"])),
    "03-13": Reading("为什么要先挂全科？", "basis", "本次先挂全科的流程判断",
                     ("需要先完成本次初诊分流", "本次专科登记需要全科转介", "原约的门诊调整到后续时段"),
                     "问本次登记流程的先后依据，依当前已指认的就诊方案。",
                     (["listed_in", "本次先挂全科的流程判断", "当前就诊登记方案"],
                      ["valid_for", "当前就诊登记方案", "本次就诊"],
                      ["before", "该方案中的挂全科步骤", "该方案中的后续挂号步骤"])),
    "04-13": Reading("为什么两份对账单差了一分钱？", "cause", "这两份对账单的一分钱差额",
                     ("金额在不同环节舍入", "两份凭证采用不同小数精度", "一项分摊记录补入一分钱"),
                     "按同一币种和最小币值核对已指认的两份正式账单的实际差额。",
                     (["instance_of", "这两份对账单的一分钱差额", "所指两份正式对账单的核对结果"],
                      ["measured", "这两份对账单的一分钱差额", "按所指币种计的差额绝对值", 1, "分"])),
    "05-13": Reading("为什么日志里出现重复请求？", "cause", "这份日志中的重复请求记录",
                     ("发送方超时后重发", "队列重复交付", "记录程序重复写入"),
                     "重复按稳定请求身份识别，监测到重复记录未必表示实际执行两次。",
                     (["listed_in", "这份日志中的重复请求记录", "当前指认的实际日志"],
                      ["instance_of", "这份日志中的重复请求记录", "同一请求标识的多条记录"])),
    "06-13": Reading("为什么第三组排除了两个数据点？", "basis", "第三组剔除两点的复核结论",
                     ("两点数值超出传感器量程", "测量标记来自校准失败的时段", "原记录存在重复采样标识"),
                     "按锁定的第三组数据和筛选记录查询所给理由，数据点按编号排重。",
                     (["listed_in", "第三组剔除两点的复核结论", "第三组正式筛选记录"],
                      ["describes", "第三组剔除两点的复核结论", "第三组当前数据批次"])),
    "07-13": Reading("为什么要先把锅烧热？", "basis", "这份做法先预热锅的要求",
                     ("下料需要达到指定锅温", "需要使锅中原有脂料先融化", "需要先去除锅里残留水分"),
                     "问所指菜谱的先后要求与所列依据，避免把它应用到所有烹饪方法。",
                     (["listed_in", "这份做法先预热锅的要求", "双方指认的现行菜谱"],
                      ["before", "该菜谱的热锅步骤", "该菜谱的下料步骤"])),
    "08-13": Reading("为什么这个答案只得一半分？", "basis", "这份答案的半分评分结论",
                     ("两个并列子问只完成一个", "结论正确但未给所需过程", "引用了题目明确排除的数据"),
                     "问当前答案和评分表的实际评分依据，一半以本题满分为基准。",
                     (["listed_in", "这份答案的半分评分结论", "当前正式评分记录"],
                      ["describes", "这份答案的半分评分结论", "双方指认的答案版本"],
                      ["measured", "这份答案的半分评分结论", "实得分占本题满分", 50, "百分比"])),
    "09-13": Reading("为什么这项责任不能免除？", "basis", "这项责任不得免除的适用结论",
                     ("适用条款列该责任为不可豁免类别", "本事项缺少规则要求的先决批准", "责任处理方不具备获准的权限"),
                     "问针对所指责任和事项生效的规定依据，暂未作出豁免不是禁止豁免。",
                     (["listed_in", "这项责任不得免除的适用结论", "本事项当前适用规定"],
                      ["valid_for", "本事项当前适用规定", "这项责任"],
                      ["forbidden", "当前事项的责任处理方", "免除责任", "这项责任"])),
    "10-13": Reading("为什么幼苗只在低洼处倒伏？", "cause", "本次观察中的低洼幼苗倒伏",
                     ("低洼地表积水导致植株失去支撑", "低洼幼苗根部土壤更松散", "低洼地块遭受集中水流冲刷"),
                     "只在已确认的这一组观察地块内比较。非低洼地需要有明确未倒伏记录。",
                     (["located", "本次观察中的低洼幼苗倒伏", "这次观察的低洼样区"],
                      ["listed_in", "本次观察中的低洼幼苗倒伏", "同批幼苗巡视报告"])),
    "11-13": Reading("为什么洗过的杯子还有油？", "cause", "该杯洗后仍然有油的现象",
                     ("油层清洗时未完全脱离", "清洗用具转回油脂", "清洗完成后发生油污接触"),
                     "按同一只杯子及已发生的清洗批次核查，区别未清除和洗后再沾油。",
                     (["happens", "这次清洗"], ["patient_of", "所指杯子", "这次清洗"],
                      ["before", "这次清洗", "该杯洗后仍然有油的现象"], ["covered_by", "所指杯子", "洗后观察到的油迹"])),
    "12-13": Reading("为什么你家的猫只在夜里叫？", "cause", "受话人家猫的夜间叫声",
                     ("夜间窗外出现活动", "夜间固定喂食提醒", "作息改变使夜间活动增多"),
                     "猫的身份、夜间时段和白天观察窗来自会话约定，只对此范围询问。",
                     (["agent_of", "受话人家的所指猫", "受话人家猫的夜间叫声"],
                      ["during", "受话人家猫的夜间叫声", "观察日程中的夜间"],
                      ["instance_of", "受话人家猫的夜间叫声", "实际猫叫事件"])),
}


def _constraint(ident: str) -> tuple[dict, list, list]:
    if ident == "06-13":
        points = [f"第三组数据点{index}" for index in (1, 2, 3)]
        literal = ["excluded_from", "?point", "第三组当前数据批次"]
        query = ["count.exactly", 2, {"?point": "points"}, literal]
        left, right, extra = [[literal[0], point, literal[2]] for point in points]
        return {"points": points}, [query], [left, right, ["not", extra]]
    if ident == "10-13":
        domain, variable = "high_sites", "?site"
        members = ["本次高处样区甲", "本次高处样区乙"]
        literal = ["contains", variable, "本次观察确认的倒伏幼苗"]
    elif ident == "12-13":
        domain, variable = "daytime_calls", "?call"
        members = ["该猫在上午观察窗的候选发声", "该猫在下午观察窗的候选发声"]
        literal = ["happens", variable]
    else:
        return {}, [], []
    condition = ["forall", {variable: domain}, ["not", literal]]
    facts = [["not", [member if term == variable else term for term in literal]] for member in members]
    return {domain: members}, [condition], facts


def reviewed_reasons(corpus: dict, receive: Callable) -> list[dict]:
    reviewed = []
    for ident, case in CASES.items():
        first, other, _ = case.candidates
        domains, guards, local = _constraint(ident)
        domains["reasons"] = list(case.candidates)
        formula = reason_question.question(case.target, mode=case.mode, conditions=(*case.facts, *guards))
        if case.mode == "cause":
            occurrences = [["happens", case.target], ["happens", first], ["happens", other]]
            edge, another = ["causes", first, case.target], ["causes", other, case.target]
            different = ["derived_from", case.target, first]
        else:
            occurrences = []
            edge, another = ["derived_from", case.target, first], ["derived_from", case.target, other]
            different = ["causes", first, case.target]
        anchored = [*case.facts, *local, *occurrences]
        worlds = {
            "one-reason": ([*anchored, edge], {first: "true"}),
            "multiple-reasons": ([*anchored, edge, another], {first: "true", other: "true"}),
            "contested-reason": ([*anchored, edge, ["not", edge]], {first: "both"}),
            "explicitly-ruled-out": ([*anchored, ["not", edge]], {first: "false"}),
            "mere-sequence-or-association": ([*anchored, ["before", first, case.target]], {}),
            "wrong-relation": ([*anchored, different], {}),
            "wrong-target": ([*anchored, [*edge[:-1], "另一个结果"] if case.mode == "cause"
                              else [edge[0], "另一条结论", first]], {}),
            "missing-qualifier": ([*case.facts[:-1], *local, *occurrences, edge], {}),
            "evidence-absent": ([], {}),
        }
        if case.mode == "cause":
            worlds["cause-only-planned"] = ([*case.facts, *local, occurrences[0], occurrences[2],
                                            ["scheduled_for", first, 100], edge], {})
        if local:
            worlds["incomplete-roster-evidence"] = ([*case.facts, *local[:-1], *occurrences, edge], {})
        row = _check(corpus[ident], case.text, formula, domains, worlds, receive)
        reviewed.append({**row, "agreement": {"mode": case.mode, "target": case.target, "scope": case.scope}})
    return reviewed
