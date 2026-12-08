"""Frozen cause readings that distinguish linked evidence from timing and different events."""

from collections.abc import Callable
from dataclasses import dataclass

from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Cause:
    text: str
    cause: str
    effect: str
    other_cause: str
    anchors: tuple[list, ...]
    scope: str


CAUSES = {
    "01-06": Cause("会议取消了，因为主持人发烧了。", "本场主持人实际发烧", "本场会议实际取消", "另一场会议的主持人发烧",
                  (["participant_in", "本场指定主持人", "本场主持人实际发烧"],
                   ["patient_of", "这场指定会议", "本场会议实际取消"]),
                  "主持人和取消记录指向同一场会议。发烧时间在先仍需要独立的致因证据。"),
    "04-06": Cause("余额少了十元，因为扣了服务费。", "该账户实际扣缴本期服务费", "该账户本次余额减少", "别的账户扣缴服务费",
                  (["patient_of", "所指账户", "该账户实际扣缴本期服务费"],
                   ["measured", "该账户本次余额减少", "余额减少量", 10, "元"]),
                  "对同一账户、同一段账变核对实际扣费与正向记载的十元减少额。"),
    "06-06": Cause("记录缺了一段，因为仪器断电了。", "记录仪在指定测试段实际断电", "本次实验指定序列出现缺段", "另一台未参与实验的仪器断电",
                  (["patient_of", "这次负责记录的仪器", "记录仪在指定测试段实际断电"],
                   ["patient_of", "与该仪器对应的记录序列", "本次实验指定序列出现缺段"]),
                  "断电的是负责该段记录的设备，缺段须是真的遗漏。计划关机与临近缺段的时间只供待查。"),
    "07-06": Cause("面包塌了，因为我提前打开了烤箱。", "发话者实际提前开烤箱", "本炉面包实际塌陷", "同一人提前打开另一台烤箱",
                  (["agent_of", "本句发话者", "发话者实际提前开烤箱"],
                   ["before", "发话者实际提前开烤箱", "本炉既定可开门时点"],
                   ["patient_of", "本炉面包", "本炉面包实际塌陷"]),
                  "提前的参照是该炉既定时间。测到塌陷与开门先后仍不能代替致因。"),
    "08-06": Cause("考试延期了，因为考场被临时征用。", "该场考试场地本段被临时征用", "该场考试实际延期", "备用场地临时征用",
                  (["patient_of", "该场已定考场", "该场考试场地本段被临时征用"],
                   ["patient_of", "所指同一场考试", "该场考试实际延期"]),
                  "征用与延期都已实际发生。考场须是这场考试原定场地。"),
    "09-06": Cause("协议失效了，因为双方未按时签署。", "该协议在签署截止时双方合签义务未履行", "该版协议实际失效", "另一版协议未按时签",
                  (["patient_of", "同一正式协议版本", "该协议在签署截止时双方合签义务未履行"],
                   ["completed", "该版协议截止时双方签署记录已核对"],
                   ["patient_of", "同一正式协议版本", "该版协议实际失效"]),
                  "独立截止核验明确合签义务未履行。一方未签的记录并不自动推定双方都未签，协议后果须有证据。"),
    "10-06": Cause("两块地积了水，因为排水沟被堵住了。", "两块地共用排水沟发生堵塞", "指定两块地发生积水", "不向该两块地排水的另一条沟堵塞",
                  (["patient_of", "已核对的共用排水沟", "两块地共用排水沟发生堵塞"],
                   ["located", "指定两块地发生积水", "地块甲"], ["located", "指定两块地发生积水", "地块乙"]),
                  "甲乙为两块不同地，两个地点都有给定事件的证据；单块积水不足以建立联合结论。"),
    "11-06": Cause("地板发霉了，因为水管漏了一个星期。", "拖延整周的本屋水管渗漏", "该屋地板长霉", "楼上另一户水管渗漏了一周",
                  (["measured", "拖延整周的本屋水管渗漏", "持续时长", 7, "日"],
                   ["patient_of", "所指地板", "该屋地板长霉"]),
                  "双方以连续七日读一星期，漏水与霉变须属于同屋对象；渗漏的时长单独核验。"),
    "12-06": Cause("猫躲起来了，因为外面有人放鞭炮。", "外面确有人放鞭炮", "这只猫实际躲起来", "别处同期放鞭炮",
                  (["located", "外面确有人放鞭炮", "这只猫所在屋子外面"],
                   ["agent_of", "双方指认的这只猫", "这只猫实际躲起来"]),
                  "同一只猫、实际躲避和相对这间屋的外部来源；单独听到响声未能确定为鞭炮或致因。"),
}


def reviewed_anchored_causes(corpus: dict, receive: Callable) -> list[dict]:
    result = []
    for ident, spec in CAUSES.items():
        events = [["happens", spec.cause], ["happens", spec.effect]]
        link = ["causes", spec.cause, spec.effect]
        positive = [*events, *spec.anchors]
        formula = ["and", *positive, link]
        worlds = {
            "confirmed-causal-link": ([*positive, link], "true"),
            "link-explicitly-refuted": ([*positive, ["not", link]], "false"),
            "conflicting-link-reports": ([*positive, link, ["not", link]], "both"),
            "temporal-order-only": ([*positive, ["before", spec.cause, spec.effect]], "unknown"),
            "another-event-causes-effect": ([*positive, ["causes", spec.other_cause, spec.effect]], "unknown"),
            "proposed-cause-scheduled-not-actual": ([*positive[1:], ["scheduled_for", spec.cause, 100], link], "unknown"),
            "missing-anchor": ([*positive[:-1], link], "unknown"),
        }
        result.append(trial_case(corpus[ident], spec.text, {"act": "assert", "claim": formula},
                                 {"act": "ask", "ask": formula}, {}, worlds, spec.scope, receive))
    return result
