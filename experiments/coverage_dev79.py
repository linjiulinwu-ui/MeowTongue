"""Recover scoped causal explanations from the frozen Chinese corpus."""

from collections.abc import Callable

from experiments.coverage_dev77 import _item

CASES = {
    "02-06": {
        "text": "因为道路结冰，公交改道了。", "cause": "此次道路结冰", "effect": "此次公交改道",
        "cause_class": "道路结冰过程", "effect_class": "实际改道事件",
        "cause_role": ("patient_of", "所指道路"), "effect_role": ("patient_of", "所指公交线路"),
        "scope": "所指道路的路面实际结冰。仅记录附近路段的位置，不足以确定路面对象。公交按实际运行线路理解。",
    },
    "03-06": {
        "text": "门诊停诊了，因为医生临时出差。", "cause": "该医生本次临时出差", "effect": "本次门诊停诊",
        "cause_class": "临时安排的公务出差", "effect_class": "停诊事件",
        "cause_role": ("agent_of", "所指医生"), "effect_role": ("patient_of", "所指门诊"),
        "scope": "医生和门诊由上下文指认。临时修饰安排，出差依实际发生读法。私假、惯常旅行与未成行计划另行核对。",
    },
}


def _roles(row: dict, role: str) -> list:
    event = row[role]
    relation, referent = row[f"{role}_role"]
    return [["happens", event], ["instance_of", event, row[f"{role}_class"]], [relation, referent, event]]


def reviewed_causes(corpus: dict, receive: Callable) -> list[dict]:
    reviewed = []
    for key, reading in CASES.items():
        cause, effect = (_roles(reading, side) for side in ("cause", "effect"))
        link = ["causes", reading["cause"], reading["effect"]]
        facts = [*cause, *effect]
        wrong_role = list(effect[-1])
        wrong_role[1] = "另一个受影响对象"
        substitute = list(cause[-1])
        substitute[1] = "另一条道路" if key == "02-06" else "另一名医生"
        neighboring = ["located", link[1], cause[-1][1]] if key == "02-06" else cause[-1]
        trials = {
            "both-actual-with-causal-evidence": ([*facts, link], "true"),
            "sequence-alone": ([*facts, ["before", link[1], link[2]]], "unknown"),
            "different-cause": ([*facts, ["causes", "另一实际事件", link[2]]], "unknown"),
            "reversed-link": ([*facts, ["causes", link[2], link[1]]], "unknown"),
            "cause-planned-only": ([*facts[1:], ["scheduled_for", link[1], 60], link], "unknown"),
            "wrong-cause-participant": ([*cause[:-1], substitute, *effect, link], "unknown"),
            "only-nearby-ice-or-short-private-trip": (
                ([*cause[:-1], neighboring, *effect, link] if key == "02-06" else
                 [cause[0], ["instance_of", link[1], "短暂私人出行"], neighboring, *effect, link]), "unknown"),
            "effect-applies-to-something-else": ([*facts[:-1], wrong_role, link], "unknown"),
            "denied-causality": ([*facts, ["not", link]], "false"),
            "two-sources-disagree": ([*facts, link, ["not", link]], "both"),
        }
        statement = {"act": "assert", "claim": ["and", *facts, link]}
        reviewed.append(_item(corpus[key], reading["text"], statement, trials, reading, receive))
    return reviewed
