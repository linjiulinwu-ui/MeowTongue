"""Review all twelve frozen promises against scoped receiver evidence."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from awlp import commitment
from experiments.question_cases import _check

SPEAKER = "本句说话者"
RECIPIENT = "本句受话方"
PROMISE = "有承诺记录"
ACTION = "行动满足所承诺内容"
TRIGGER = "条件已发生"


@dataclass(frozen=True)
class Reading:
    text: str
    scope: str
    outcome: list[list]
    trigger: tuple[list, ...] = ()


def action(event: str, category: str, *details: list) -> list[list]:
    return [["happens", event], ["agent_of", SPEAKER, event], ["instance_of", event, category], *details]


APPOINTMENT = int(datetime.fromisoformat("2026-12-07T09:00:00+08:00").timestamp())
CASES = {
    "01-09": Reading("我保证今晚把钥匙还给小林。", "今晚使用说话所在地已确认的晚间区间。小林是钥匙收件人。",
                     action("本次还钥匙", "归还", ["patient_of", "双方所指钥匙", "本次还钥匙"],
                            ["result_of", "小林接收指定钥匙的确认", "本次还钥匙"], ["during", "本次还钥匙", "这次发话所在地的晚上"])),
    "02-09": Reading("我答应到酒店就打电话。", "到达酒店指本人实到所指酒店，电话须在约定的抵达紧接时间窗内拨出。",
                     action("本次电话", "拨出电话", ["before", "所指人的本次抵达", "本次电话"],
                            ["during", "本次电话", "本次抵达后的约定紧接时间窗"]),
                     (["happens", "所指人的本次抵达"], ["agent_of", SPEAKER, "所指人的本次抵达"],
                      ["located", "所指人的本次抵达", "本次行程的酒店"])),
    "03-09": Reading("我保证提前十分钟到诊室。", "参照已确定的就诊排期，按同一时区提前恰好六百秒。",
                     action("本人本次到诊室", "抵达", ["located", "本人本次到诊室", "此次排期所指诊室"],
                            ["scheduled_for", "双方确认的此次就诊", APPOINTMENT],
                            ["occurs_at", "本人本次到诊室", APPOINTMENT - 600])),
    "04-09": Reading("我承诺月底前结清欠款。", "以发话地点的本月结束为截止，要求所指债项全额结清。",
                     action("所指债项结清", "清偿全部欠款", ["patient_of", "双方指认的未结债项", "所指债项结清"],
                            ["before", "所指债项结清", "双方所指月份的结束边界"])),
    "05-09": Reading("我保证修完后通知值班同事。", "修完指所指任务已经完成，通知对象是所指班次的值班同事。",
                     action("本次故障修复通知", "通知值班人", ["before", "这次故障修复任务", "本次故障修复通知"],
                            ["participant_in", "该班次现任同事", "本次故障修复通知"],
                            ["result_of", "值班同事取得本次修复信息", "本次故障修复通知"]),
                     (["happens", "这次故障修复任务"], ["completed", "这次故障修复任务"])),
    "06-09": Reading("我承诺公开此次实验的原始记录。", "此次实验的原始记录为固定版本，要求该版本已发布且公众可读。",
                     action("本次公开发布", "公开发布资料", ["patient_of", "此次实验的原始记录版本", "本次公开发布"],
                            ["writes_to", "本次公开发布", "此次实验的公开档案"], ["public_to", "此次实验的公开档案", "公众"])),
    "07-09": Reading("我答应晚饭前烤好面包。", "以会话指认的晚饭开始为界，要求所指面包完成烘烤。",
                     action("本次烤成面包", "完成烘烤", ["result_of", "该次约定的面包", "本次烤成面包"],
                            ["before", "本次烤成面包", "双方所指晚饭开始"])),
    "08-09": Reading("我承诺周五前批完试卷。", "本场选择当地周五开始为截止点，并按受指认的试卷集合验收。",
                     action("此批试卷全部批完", "完成批阅", ["patient_of", "双方指认的全批试卷", "此批试卷全部批完"],
                            ["before", "此批试卷全部批完", "确认的当地周五开始"])),
    "09-09": Reading("我承诺不向第三方披露报价。", "报价为指认版本，第三方及审查期间以已确认的范围为准。核实履行要有完整审查与明确反证。",
                     [["completed", "本人对此报价的约定披露范围审查"],
                      ["not", ["happens", "本人在约定范围向第三方披露该报价版本"]]]),
    "10-09": Reading("我保证霜冻过后检查苗床。", "条件是本地所指霜冻已实际经历并结束，检查的是同一处苗床。",
                     action("本次苗床检查", "检查苗床", ["patient_of", "约定的苗床", "本次苗床检查"],
                            ["before", "所指地块本次霜冻", "本次苗床检查"]),
                     (["happens", "所指地块本次霜冻"], ["ends_at", "所指地块本次霜冻", "本次霜冻记录的终止时点"])),
    "11-09": Reading("我保证今晚洗完碗。", "全部碗具集合和发话地今晚区间已约定，要求确认清洗完成。",
                     action("本次洗完碗", "完成清洗", ["patient_of", "这场指认的全部碗具", "本次洗完碗"],
                            ["during", "本次洗完碗", "这次发话所在地的晚上"])),
    "12-09": Reading("我答应借给你那本书。", "你指本句受话方，借用以临时交付理解，书为上下文指认对象。",
                     action("本次把指定书借出", "临时出借", ["patient_of", "上下文指认的那本书", "本次把指定书借出"],
                            ["result_of", "受话方以借用身份收到指定书", "本次把指定书借出"])),
}


def _opposite(literal: list) -> list:
    return literal[1] if literal[0] == "not" else ["not", literal]


def reviewed_commitments(corpus: dict, receive: Callable) -> list[dict]:
    rows = []
    for ident, reading in CASES.items():
        trigger = list(reading.trigger)
        outcome = reading.outcome
        body = commitment.assertion(SPEAKER, RECIPIENT, ["and", *outcome], when=["and", *trigger] if trigger else None)
        claim = body["claim"]
        assessment, scope = commitment.assessment(body)
        recorded = {PROMISE: "true"}
        qualified = {**recorded, **({TRIGGER: "true"} if trigger else {})}
        worlds = {
            "promise-only": ([claim], recorded),
            "action-without-promise-record": (outcome, {ACTION: "true"}),
            "matching-party-and-action": ([claim, *outcome, *trigger], {**qualified, ACTION: "true"}),
            "different-recipient": ([[claim[0], claim[1], "另一位受话方", claim[3]]], {}),
            "promise-denied": ([["not", claim]], {PROMISE: "false"}),
            "promise-disputed": ([claim, ["not", claim]], {PROMISE: "both"}),
            "missing-action-scope": ([claim, *outcome[:-1]], recorded),
            "action-explicitly-ruled-out": ([claim, *outcome[:-1], _opposite(outcome[-1])], {**recorded, ACTION: "false"}),
            "action-disputed": ([claim, *outcome, _opposite(outcome[-1])], {**recorded, ACTION: "both"}),
            "evidence-absent": ([], {}),
        }
        if trigger:
            worlds["trigger-without-action"] = ([claim, *trigger], qualified)
            worlds["trigger-ruled-out"] = ([claim, *trigger[:-1], _opposite(trigger[-1])], {**recorded, TRIGGER: "false"})
            worlds["unanchored-trigger"] = ([claim, *trigger[:-1]], recorded)
        row = _check(corpus[ident], reading.text, assessment, scope, worlds, receive)
        rows.append({**row, "statement": body, "agreement": {"scope": reading.scope, "checks": scope["commitment_checks"]}})
    return rows
