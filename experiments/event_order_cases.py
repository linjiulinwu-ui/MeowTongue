"""Frozen temporal clauses with actual-event and instruction readings."""

from collections.abc import Callable
from dataclasses import dataclass

from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Reading:
    text: str
    scope: str
    anchors: tuple[list, ...]
    earlier: str
    later: str
    confusable: list
    request: bool = False
    starts_when: tuple[list, ...] = ()


ORDERS = {
    "02-05": Reading("我在列车开走后才到车站。", "核对发话人这次抵达与该班列车离开同一车站的实际先后。",
                     (["happens", "所指列车实际离开本车站"], ["happens", "发话人的本次抵达"],
                      ["agent_of", "本句说话者", "发话人的本次抵达"], ["located", "发话人的本次抵达", "所指车站"]),
                     "所指列车实际离开本车站", "发话人的本次抵达",
                     ["before", "所指列车实际离开本车站", "另一乘客到达所指车站"]),
    "07-05": Reading("水开以后再放面条。", "这是该锅水达到沸腾后的指令，单独加热和预设开锅时刻都不算水开。",
                     (["happens", "这锅水达到沸腾"], ["happens", "本次向该锅投放面条"],
                      ["patient_of", "所指面条", "本次向该锅投放面条"]),
                     "这锅水达到沸腾", "本次向该锅投放面条",
                     ["before", "另一锅水达到沸腾", "本次向该锅投放面条"], True,
                     (["happens", "这锅水达到沸腾"], ["patient_of", "这锅中的水", "这锅水达到沸腾"])),
    "08-05": Reading("下课之前交作业。", "提交的是所指作业，截止点是双方已指认的这节课结束。",
                     (["happens", "本次交作业"], ["patient_of", "这份指定作业", "本次交作业"],
                      ["happens", "所指课程实际结束"]),
                     "本次交作业", "所指课程实际结束", ["before", "本次交作业", "下一堂课结束"], True),
    "12-05": Reading("去年搬家后，我才认识阿明。", "去年按发话地日历解释，比较说话者搬家与第一次认识所指阿明。",
                     (["happens", "说话者所指的搬家事件"], ["happens", "发话者首次认识阿明"],
                      ["during", "说话者所指的搬家事件", "发话地日历中的去年"],
                      ["agent_of", "本句说话者", "说话者所指的搬家事件"],
                      ["agent_of", "本句说话者", "发话者首次认识阿明"],
                      ["participant_in", "双方指认的阿明", "发话者首次认识阿明"]),
                     "说话者所指的搬家事件", "发话者首次认识阿明",
                     ["before", "说话者所指的搬家事件", "后来与阿明再次会面"]),
}


def reviewed_event_order(corpus: dict, receive: Callable) -> list[dict]:
    rows = []
    for ident, reading in ORDERS.items():
        order = ["before", reading.earlier, reading.later]
        atoms = list(reading.anchors)
        formula = ["and", *atoms, order]
        if reading.request:
            body = {"act": "request", "goal": formula}
            if reading.starts_when:
                body["when"] = ["and", *reading.starts_when]
        else:
            body = {"act": "assert", "claim": formula}
        question = {"act": "ask", "ask": formula}
        planned = [atom for atom in atoms if atom != ["happens", reading.earlier]]
        worlds = {"confirmed-order": ([*atoms, order], "true"), "explicitly-ruled-out": ([*atoms, ["not", order]], "false"),
                  "conflicting-order": ([*atoms, order, ["not", order]], "both"),
                  "no-order-record": (atoms, "unknown"), "other-event-order": ([*atoms, reading.confusable], "unknown"),
                  "scheduled-but-not-actual": ([*planned, ["scheduled_for", reading.earlier, 100], order], "unknown"),
                  "no-record": ([], "unknown")}
        row = trial_case(corpus[ident], reading.text, body, question, {}, worlds, reading.scope, receive)
        if reading.starts_when:
            readiness = {"act": "ask", "ask": body["when"]}
            for name, conditions, wanted in (("boiling-confirmed", reading.starts_when, "true"),
                    ("only-heating", (["happens", "正在加热这锅水"],), "unknown")):
                facts = [{"id": f"trigger:{i}", "literal": atom} for i, atom in enumerate(conditions)]
                reply = receive(readiness, facts)
                if reply["state"] != wanted:
                    raise ValueError(f"{ident}/{name}: instruction trigger changed")
                row.setdefault("trigger_trials", {})[name] = {"facts": facts, "reply": reply, "expected": wanted}
            row["trigger_question"] = readiness
        rows.append(row)
    return rows
