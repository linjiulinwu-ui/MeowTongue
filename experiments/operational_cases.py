"""Frozen instructions and conditional policies with separately checked execution."""

from collections.abc import Callable
from dataclasses import dataclass

from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Instruction:
    text: str
    effect: str
    target: tuple[list, ...]
    wrong_target: list
    scope: str
    trigger: tuple[list, ...] = ()
    lookalike: list | None = None


INSTRUCTIONS = {
    "02-08": Instruction("请在下一站下车。", "该旅客本次下车",
        (["agent_of", "受话旅客", "该旅客本次下车"], ["located", "该旅客本次下车", "本车当前下一停站"]),
        ["located", "该旅客本次下车", "下下停站"], "下一站以该车当前路线进度为准。"),
    "03-08": Instruction("请把预约改到周五。", "本次预约实际改期",
        (["patient_of", "该号码原预约", "本次预约实际改期"], ["scheduled_for", "改期后的同一预约", "双方确认的周五"],
         ["result_of", "改期后的同一预约", "本次预约实际改期"]),
        ["result_of", "另一病案新建预约", "本次预约实际改期"], "改变原预约，星期五按已确认的民用日。"),
    "04-08": Instruction("请把电子回单发给会计。", "本回单实际发送",
        (["patient_of", "本笔账电子回单", "本回单实际发送"],
         ["deliver", "本次受托人", "本笔账电子回单", "本账负责会计"]),
        ["deliver", "本次受托人", "本笔账电子回单", "其他同事"], "以指定回单到达指定会计的可核对交付为执行标准。"),
    "05-08": Instruction("请恢复昨天的备份。", "本工作区实际恢复",
        (["patient_of", "这台设备的工作区", "本工作区实际恢复"],
         ["derived_from", "恢复所得工作区", "本机昨天的已确认备份"],
         ["result_of", "恢复所得工作区", "本工作区实际恢复"]),
        ["derived_from", "恢复所得工作区", "本机今天的备份"], "只恢复已指认的前一当地民用日备份。"),
    "06-08": Instruction("请把原始读数标成只读。", "原始读数只读标记生效",
        (["patient_of", "本次原始读数文件", "原始读数只读标记生效"],
         ["changes_state", "原始读数只读标记生效", "本次原始读数文件", "原访问状态", "只读"]),
        ["changes_state", "原始读数只读标记生效", "汇总副本", "原访问状态", "只读"], "原始件的标记须生效，副本另计。"),
    "08-08": Instruction("请把答案写在第二页。", "本答卷答案实际落笔",
        (["patient_of", "本题所指答案", "本答卷答案实际落笔"], ["located", "本答卷答案实际落笔", "指定答卷第二页"]),
        ["located", "本答卷答案实际落笔", "指定答卷第三页"], "按同一份答卷的第二页核对，不凭屏幕页码猜纸面位置。"),
    "09-08": Instruction("请在本页签字并注明日期。", "本页签署和附署日期完成",
        (["signed_by", "双方指认本页", "受话签署者"], ["located", "本页签署和附署日期完成", "双方指认本页"],
         ["listed_in", "该次签署的实际日期", "双方指认本页"]),
        ["listed_in", "该次签署的实际日期", "另一页"], "两个动作都在本页可见，日期属于这次签署。"),
    "11-08": Instruction("请把湿毛巾挂起来。", "所指湿毛巾实际挂起",
        (["patient_of", "交接时潮湿的毛巾", "所指湿毛巾实际挂起"], ["wet", "交接时潮湿的毛巾"],
         ["result_of", "该毛巾已悬挂", "所指湿毛巾实际挂起"]),
        ["patient_of", "别处干毛巾", "所指湿毛巾实际挂起"], "潮湿以交接时的对象记录为准，不要求晾干后仍湿。"),
    "03-04": Instruction("如果发烧，就改约线上问诊。", "所指问诊实际改为线上",
        (["patient_of", "此人原问诊预约", "所指问诊实际改为线上"],
         ["result_of", "此人新线上预约", "所指问诊实际改为线上"]),
        ["result_of", "其他人线上预约", "所指问诊实际改为线上"], "发烧以本病例实际核验为准，线上预约与原号关联。",
        (["happens", "本病例本轮实际发烧"], ["participant_in", "本病例预约人", "本病例本轮实际发烧"]),
        ["scheduled_for", "本病例发烧复测", "本轮稍后"]),
    "07-04": Instruction("如果酱汁太稠，就加一点热水。", "本锅酱汁实际加水",
        (["patient_of", "本锅酱汁", "本锅酱汁实际加水"], ["consumes", "本锅酱汁实际加水", "温度合格的热水", 15, "毫升"]),
        ["consumes", "本锅酱汁实际加水", "冷水", 15, "毫升"], "黏稠标准由做菜双方确定，本次「一点」约定为十五毫升热水。",
        (["instance_of", "本锅酱汁", "本次核验超过约定稠度"],),
        ["instance_of", "另一锅酱汁", "本次核验超过约定稠度"]),
    "12-04": Instruction("如果下雨，楼下那家店就早点关门。", "指定楼下店今日实际提早关闭",
        (["patient_of", "楼下双方指认的店", "指定楼下店今日实际提早关闭"],
         ["before", "指定楼下店今日实际提早关闭", "该店今日平时闭店时点"]),
        ["patient_of", "同街另一家店", "指定楼下店今日实际提早关闭"], "按双方约定的操作指令读法；提早相对于该店今日平时闭店时点。",
        (["happens", "本店所在地今日降雨"], ["located", "本店所在地今日降雨", "店所在街区"]),
        ["scheduled_for", "本店所在地今日降雨", "今日晚些时候"]),
}


@dataclass(frozen=True)
class Policy:
    text: str
    condition: list
    result: list
    roster: str
    confusable: list
    scope: str


POLICIES = {
    "04-19": Policy("所有没有凭证的付款都需要复核。",
        ["not", ["listed_in", "?subject", "本轮核过的付款有效凭证清单"]],
        ["requires_resource", "?subject", "经办人的独立复核"], "本轮付款清单",
        ["requires_resource", "?subject", "独立复核以外的普通登记"], "以同批完整付款清单为范围；无凭证需明确核实。"),
    "06-17": Policy("每一种新发现的峰都必须解释。",
        ["listed_in", "?subject", "本次实验新发现峰类型登记"],
        ["requires_resource", "?subject", "可核对的峰成因说明"], "本轮峰类型名册",
        ["requires_resource", "?subject", "额外记录图像"], "按已确认的新峰类型计，要求说明与已经说明分别记录。"),
    "08-19": Policy("能给出另一种合理解法的学生都可加分。",
        ["listed_in", "?subject", "本题已核可给其他合理解法的学生"],
        ["authorized", "本题评分方", "给予本题额外分", "?subject"], "本题审阅名单",
        ["authorized", "本题评分方", "给予其他题额外分", "?subject"], "可加分表示权限，实际加分需要另查。"),
    "11-19": Policy("能回收的东西都放进蓝桶。",
        ["listed_in", "?subject", "本地本轮可回收名册"], ["located", "?subject", "双方指认蓝桶内"],
        "本轮待分拣物品名册", ["located", "?subject", "相邻灰桶内"], "范围是本轮收集对象，回收资格按当地名单核实。"),
}


def _opposite(atom: list) -> list:
    return atom[1] if atom[0] == "not" else ["not", atom]


def _instruction(ident: str, spec: Instruction, corpus: dict, receive: Callable) -> dict:
    actual = ["happens", spec.effect]
    evidence = [actual, *spec.target]
    formula = ["and", *evidence]
    body = {"act": "request", "goal": formula}
    if spec.trigger:
        body["when"] = ["and", *spec.trigger] if len(spec.trigger) > 1 else spec.trigger[0]
    slot = next(index for index, atom in enumerate(spec.target) if atom[0] == spec.wrong_target[0])
    decoy = [actual, *spec.target[:slot], spec.wrong_target, *spec.target[slot + 1:]]
    worlds = {
        "same-target-completed": (evidence, "true"),
        "explicitly-not-done": ([["not", actual], *spec.target], "false"),
        "conflicting-execution": ([*evidence, ["not", actual]], "both"),
        "planned-only": ([["scheduled_for", spec.effect, "稍后计划"], *spec.target], "unknown"),
        "other-target": (decoy, "unknown"),
        "receipt-only": ([], "unknown"),
    }
    if spec.trigger:
        worlds["guard-without-execution"] = (list(spec.trigger), "unknown")
    case = trial_case(corpus[ident], spec.text, body, {"act": "ask", "ask": formula}, {},
                      worlds, spec.scope, receive)
    if spec.trigger:
        question = {"act": "ask", "ask": body["when"]}
        base = list(spec.trigger)
        opposite = _opposite(base[0])
        fixtures = {"trigger-verified": (base, "true"), "trigger-explicitly-refuted": ([opposite, *base[1:]], "false"),
                    "trigger-conflicted": ([*base, opposite], "both"),
                    "lookalike-only": ([spec.lookalike], "unknown"), "executed-without-trigger-proof": (evidence, "unknown")}
        case["trigger_question"] = question
        case["trigger_trials"] = {}
        for name, (literals, expected) in fixtures.items():
            facts = [{"id": f"guard:{i}", "literal": atom} for i, atom in enumerate(literals)]
            reply = receive(question, facts, {})
            if reply["state"] != expected:
                raise ValueError(f"{ident}/{name}: conditional guard changed")
            case["trigger_trials"][name] = {"facts": facts, "reply": reply, "expected": expected}
    return case


def _policy(ident: str, spec: Policy, corpus: dict, receive: Callable) -> dict:
    first, second = f"{ident}/甲", f"{ident}/乙"
    domains = {"roster": [first, second]}

    def bind(form: list, subject: str) -> list:
        return [bind(item, subject) if isinstance(item, list) else subject if item == "?subject" else item for item in form]

    in_scope = bind(spec.condition, first)
    out_scope = _opposite(bind(spec.condition, second))
    observed = bind(spec.result, first)
    complete = ["completed", f"{spec.roster}范围核对"]
    formula = ["and", complete, ["forall", {"?subject": "roster"}, ["implies", spec.condition, spec.result]]]
    worlds = {
        "complete-qualified-compliance": ([complete, in_scope, out_scope, observed], "true"),
        "verified-counterexample": ([complete, in_scope, out_scope, _opposite(observed)], "false"),
        "conflicting-compliance": ([complete, in_scope, out_scope, observed, _opposite(observed)], "both"),
        "unchecked-roster": ([in_scope, out_scope, observed], "unknown"),
        "other-result": ([complete, in_scope, out_scope, bind(spec.confusable, first)], "unknown"),
        "second-member-unchecked": ([complete, in_scope, observed], "unknown"),
    }
    return trial_case(corpus[ident], spec.text, {"act": "request", "goal": formula}, {"act": "ask", "ask": formula},
                      domains, worlds, spec.scope, receive)


def reviewed_operational_cases(corpus: dict, receive: Callable) -> list[dict]:
    return [*(_instruction(ident, spec, corpus, receive) for ident, spec in INSTRUCTIONS.items()),
            *(_policy(ident, spec, corpus, receive) for ident, spec in POLICIES.items())]
