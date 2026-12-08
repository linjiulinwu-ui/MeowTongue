"""Executable readings of the frozen questions about how to do something."""

from collections.abc import Callable
from dataclasses import dataclass

from awlp import procedure_question
from experiments.question_cases import _check


@dataclass(frozen=True)
class Reading:
    text: str
    goal: str
    scope: str
    constraint: str
    plans: tuple[tuple[str, tuple[str, str]], tuple[str, tuple[str, str]]]


CASES = {
    "01-14": Reading("怎么预约会议室？", "为所指会议取得已确认的房间预约", "本楼现行会议室规则",
                     "以所指日期时段查询且有确认回执",
                     (("在会议室系统预约", ("查询目标时段可用房间", "提交申请并获取系统确认")),
                      ("由前台登记预约", ("向前台提供使用时段和人数", "拿到前台登记确认")))),
    "02-14": Reading("怎么从车站走到码头？", "步行由所指车站到所指码头", "当前的站点与码头通行图",
                     "全程步行且可到达当前开放入口",
                     (("经临河步行道前往", ("从车站东侧到临河步行道", "沿步行道抵达码头入口")),
                      ("经广场步行道前往", ("从车站南侧进入公共广场", "由广场连廊走到码头入口")))),
    "03-14": Reading("怎么取消已经缴费的预约？", "取消所指已缴费的预约", "该预约单当前可用的管理入口",
                     "使用已核对的付款预约单号并取得取消确认",
                     (("在预约账户内申请取消", ("在账户内核对该已缴费预约", "提交取消并查收处理状态")),
                      ("由服务台处理取消", ("向服务台出示该预约凭证", "取得服务台的取消结果")))),
    "04-14": Reading("怎么查上个月的退款记录？", "查明上一当地自然月内的退款记录", "这笔账所用账户与账务时区",
                     "读取同一月份范围且只选已记账退款",
                     (("以账本筛选上月退款", ("在流水页选上一自然月", "筛出已记账的退款条目")),
                      ("以正式月结单核查退款", ("调取上一自然月月结单", "在正式小计和分录中定位退款")))),
    "05-14": Reading("怎么回滚到上一版？", "恢复所指服务到紧邻的上一已部署版本", "本服务当前获准的维护手册",
                     "保持目标版本和恢复前核对的人员权限",
                     (("以已保留版本回滚", ("核对可回退的上一版与适用范围", "按获准流程切换到该版本并复核")),
                      ("以配套快照恢复", ("确认快照与上一部署版本相符", "按获准流程恢复并确认运行版本")))),
    "06-14": Reading("怎么计算重复测量的平均值？", "求同一量同一单位的重复测量的算术平均值", "所指批次的有效测量记录",
                     "对每个有效重复读数给相等权重且样本非空",
                     (("把合计除以读数个数", ("对同批同单位的有效读数求和", "用合计除以实际读数个数")),
                      ("递推更新算术平均", ("选第一条有效读数作初始平均", "按已纳入的个数逐条等权更新")))),
    "07-14": Reading("怎么判断蛋糕熟了？", "用所指配方的办法判断这一份蛋糕是否熟", "该配方的指定蛋糕和检验条件",
                     "核查该蛋糕内部并按该配方判据读结果",
                     (("按配方做内部探针检验", ("在配方规定的部位采集探针读数", "将读数对照该配方的熟度判据")),
                      ("按配方做中心断面检查", ("在允许取样的时点查看中心样", "将中心样状态与配方判据比较")))),
    "08-14": Reading("怎么验证一个数是质数？", "判定所指整数在标准定义下是否为质数", "课堂约定的有限整数题",
                     "准确处理小于二以及可能整除的情形",
                     (("试除到平方根边界", ("检查整数是否小于二", "核对二到整数平方根之间有无约数")),
                      ("用筛法标记合数", ("排除小于二并建立到该数的整数表", "依次标记合数并核对该位置")))),
    "09-14": Reading("怎么按约送达书面通知？", "按所指合同送达这份书面通知", "已确认的合同版本与所指接收人",
                     "使用该条款许可渠道并保存送达证据",
                     (("依合同使用许可的邮寄渠道", ("核对条款中的收件人与书面地址", "按条款邮寄并保存签收材料")),
                      ("依合同使用许可的电子书面渠道", ("核对条款载明的电子接收地址", "按条款提交书面件并保留回执")))),
    "10-14": Reading("怎么防止果实晒伤？", "降低这一果园的所指果实日晒伤害风险", "所指果树和当前地块管理方案",
                     "对所指果实减轻直接暴晒且符合该地块条件",
                     (("用适合地块的遮光装置", ("核对果实暴晒位置与遮光许可", "按该地块方案布置遮光并复查")),
                      ("保留对果实有遮挡的冠层", ("标记能对果实形成保护的枝叶", "按管理方案保留遮挡并检查暴晒")))),
    "11-14": Reading("怎么把灯罩拆下来？", "按许可步骤取下所指灯罩", "该型号灯具的使用维护说明",
                     "停用设备并按该型号的灯罩固定结构处理",
                     (("按旋扣式灯罩的说明取下", ("核对设备停用及旋扣型号", "按说明释放旋扣并取下灯罩")),
                      ("按弹扣式灯罩的说明取下", ("核对设备停用及弹扣型号", "按说明释放弹扣并取下灯罩")))),
    "12-14": Reading("怎么认出那只刚搬来的猫？", "与所指刚搬来的猫核对身份", "本会话指认的猫和经同意的观察资料",
                     "按同一只猫的记录比对，保留无法确认的结果",
                     (("比对经确认的外观记录", ("取出经确认且准许使用的外观资料", "核对可辨特征是否指向该猫")),
                      ("请照料人确认个体身份", ("把观察到的个体与照料人的资料相联", "取得照料人的明确身份确认")))),
}


def _order_trials(plan: str, steps: tuple[str, str], receive: Callable) -> dict:
    scope = {"steps": list(steps), "positions": [1, 2]}
    body = procedure_question.step_order(plan)
    first, second = steps
    association = [["has_step", plan, first], ["has_step", plan, second]]
    ordinal = [["measured", step, f"在{plan}中的顺位", index, "位"] for index, step in enumerate(steps, 1)]
    scenarios = {
        "ordered": ([*association, *ordinal], steps),
        "changed-order": ([*association, [*ordinal[0][:3], 2, "位"], [*ordinal[1][:3], 1, "位"]], steps[::-1]),
        "missing-position": ([*association, ordinal[0]], None),
        "another-plan-ordinal": ([*association, ordinal[0], [*ordinal[1][:2], "在旧方案中的顺位", 2, "位"]], None),
        "two-steps-in-one-position": ([*association, *ordinal, [*ordinal[1][:3], 1, "位"]], None),
        "same-step-at-two-positions": ([*association, ordinal[0], [*ordinal[0][:3], 2, "位"]], None),
        "conflicted-order": ([*association, *ordinal, ["not", ordinal[1]]], None),
        "step-not-linked-to-plan": ([association[0], *ordinal], None),
    }
    trials = {}
    for label, (atoms, expected) in scenarios.items():
        facts = [{"id": f"step-{index}", "literal": literal} for index, literal in enumerate(atoms, 1)]
        reply = receive(body, facts, scope)
        resolved = procedure_question.confirmed_order({"kind": "ack", "fields": reply}, reply["context"], scope["positions"])
        if resolved != expected:
            raise ValueError(f"{plan}/{label}: changed step reading")
        trials[label] = {"facts": facts, "expected": list(expected) if expected else None, "reply": reply}
    return {"question": body, "domains": scope, "trials": trials}


def reviewed_procedures(corpus: dict, receive: Callable) -> list[dict]:
    result = []
    for ident, entry in CASES.items():
        (first, _), (other, _) = entry.plans
        scope = {"plans": [first, other]}
        body = procedure_question.question(entry.goal, entry.scope, constraints=(entry.constraint,))
        originals = [[literal[0], first, literal[2]] for literal in body["ask"][1:]]
        alternatives = [[literal[0], other, literal[2]] for literal in body["ask"][1:]]
        worlds = {
            "first-has-evidence": (originals, {first: "true"}),
            "alternative-has-evidence": (alternatives, {other: "true"}),
            "both-applicable": ([*originals, *alternatives], {first: "true", other: "true"}),
            "sources-disagree": ([*originals, ["not", originals[1]]], {first: "both"}),
            "applicability-refuted": ([originals[0], ["not", originals[1]], originals[2]], {first: "false"}),
            "old-context-only": ([originals[0], ["valid_for", first, "以前的同名使用范围"], originals[2]], {}),
            "wrong-goal": ([["has_goal", first, "另一个近似目标"], *originals[1:]], {}),
            "no-matching-constraint": (originals[:-1], {}),
            "no-evidence": ([], {}),
        }
        checked = _check(corpus[ident], entry.text, body, scope, worlds, receive)
        for label, selected in (("first-has-evidence", first), ("alternative-has-evidence", other),
                                ("both-applicable", None), ("sources-disagree", None), ("no-evidence", None)):
            reply = checked["trials"][label]["reply"]
            if procedure_question.supported_plan({"kind": "ack", "fields": reply}, reply["context"]) != selected:
                raise ValueError(f"{ident}/{label}: incorrect follow-up selection")
        result.append({**checked, "agreement": {"goal": entry.goal, "scope": entry.scope, "constraint": entry.constraint},
                       "step_followups": {plan: _order_trials(plan, steps, receive) for plan, steps in entry.plans}})
    return result
