"""Frozen counterfactual and possibility readings with independent world models."""

from collections.abc import Callable
from dataclasses import dataclass

from awlp.scenario import Scenario
from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Reading:
    text: str
    scenario: Scenario
    support: list
    obstacle: list
    agreement: str


READINGS = {
    "01-19": Reading("要是我昨天带了伞，就不会淋湿。", Scenario("说话者昨日带伞的替代行程", "counterfactual", "all",
        ["happens", "说话者昨日出门带伞"], ["not", ["wet", "说话者昨日行程末的衣物"]]),
        ["intact", "同行程使用的雨伞"], ["faulted", "同行程使用的雨伞", "该伞漏水"],
        "保持同一说话者、路径和天气的约定背景，假设只改变带伞条件。"),
    "06-19": Reading("要是没有断电，实验本可以提前完成。", Scenario("本实验无断电的替代经历", "counterfactual", "some",
        ["not", ["happens", "这次实验当轮断电"]],
        ["and", ["happens", "这次实验完成"], ["before", "这次实验完成", "原约定完成时点"]]),
        ["available", "该次实验仍可用的其他材料"], ["faulted", "本实验另需装置", "无关故障令其无法提前完成"],
        "以约定原完成时点衡量提前；允许无断电条件下仍有其他失败原因。"),
    "12-19": Reading("要是我早一点认识她，我们可能会成为同事。", Scenario("与所指她较早相识的替代历程", "counterfactual", "some",
        ["before", "说话者与所指她初次相识", "相关岗位窗口关闭"],
        ["instance_of", "这两人的假设工作关系", "同事关系"]),
        ["available", "两人同在的岗位机会"], ["closed", "双方所在单位的岗位招聘"],
        "她指前文已识别的人，较早是相对于共同就业窗口；可能只需一个可行假设。"),
    "05-17": Reading("外部服务可能拒绝这次请求。", Scenario("本外部服务处理这次请求的候选情景", "possibility", "some",
        ["patient_of", "这次请求", "该外部服务本次处置"],
        ["instance_of", "该外部服务本次响应", "拒绝该请求的响应"]),
        ["faulted", "这次请求的校验", "规定字段不合格"], ["available", "按服务规则受理本请求"],
        "讨论同一请求在所约定模型中的可能拒绝，实际响应另查。"),
    "10-19": Reading("哪怕今天不下雨，沟里也可能有积水。", Scenario("沟所在街区本日无雨的备选情景", "possibility", "some",
        ["not", ["happens", "这条沟所在街区今天降雨"]], ["contains", "所指排水沟", "积水"]),
        ["happens", "昨夜的积水仍由上游进入该沟"], ["completed", "所指排水沟清空且与外来水隔绝"],
        "今日无雨是探讨的条件，保留昨日来水与今日积水的区分。"),
}
IDS = READINGS.keys()


def opposite(atom: list) -> list:
    return atom[1] if atom[0] == "not" else ["not", atom]


def _consequences(outcome: list) -> tuple[list[list], list[list]]:
    if outcome[0] == "and":
        return outcome[1:], [opposite(outcome[-1])]
    return [outcome], [opposite(outcome)]


def _program(facts: list[list], rules: list[dict] | None = None) -> dict:
    return {"facts": [{"id": f"world:{index}", "literal": literal} for index, literal in enumerate(facts)],
            "rules": [] if rules is None else rules}


def _worlds(spec: Reading) -> dict:
    scenario = spec.scenario
    assumed = scenario.assumption
    good, bad = _consequences(scenario.outcome)
    inference = [{"id": f"branch:{index}", "vars": {}, "if": ["and", assumed, condition], "then": result}
                 for index, (condition, result) in enumerate([(spec.support, atom) for atom in good]
                                                             + [(spec.obstacle, atom) for atom in bad])]
    positive = _program([assumed, spec.support], inference)
    negative = _program([assumed, spec.obstacle], inference)
    uncertain = _program([assumed], inference)
    disputed = _program([assumed, spec.support, spec.obstacle], inference)
    wrong = _program([opposite(assumed), *good])
    split = _program([spec.support], inference)
    existential = scenario.strength == "some"
    companion = negative if existential else positive
    return {
        "all-models-support": (positive, positive, [], "true"),
        "one-real-model-counterexample": (positive, negative, [], "true" if existential else "false"),
        "all-models-refute": (negative, negative, [], "false"),
        "one-model-lacks-result": (companion, uncertain, [], "unknown"),
        "contested-model-outcome": (companion, disputed, [], "both"),
        "support-under-the-wrong-assumption": (companion, wrong, [], "unknown"),
        "assumption-and-mechanism-in-different-worlds": (uncertain, split, [], "unknown"),
        "actual-outcome-alone": (_program([]), _program([]), good, "unknown"),
    }


def reviewed_scenarios(corpus: dict, receive: Callable) -> list[dict]:
    cases = []
    for ident, spec in READINGS.items():
        scenario = spec.scenario
        domains = scenario.domains(["甲方案", "乙方案"])
        worlds, model_runs = {}, {}
        for label, (first, second, actual, expected) in _worlds(spec).items():
            inputs = {"甲方案": first, "乙方案": second}
            model, trace = scenario.evaluate_worlds(inputs)
            worlds[label] = ([*(row["literal"] for row in model["facts"]), *actual], expected)
            model_runs[label] = {"inputs": inputs, "world_trace": trace, "actual_facts": actual}
        record = trial_case(corpus[ident], spec.text, scenario.assertion(), scenario.question(), domains,
                            worlds, spec.agreement, receive)
        evidence = record["trials"]["all-models-support"]["facts"]
        isolation = {}
        for name, formula in (("assumption", scenario.assumption), ("outcome", scenario.outcome)):
            question = {"act": "ask", "ask": formula}
            reply = receive(question, evidence, {})
            if reply["state"] != "unknown":
                raise ValueError(f"{ident}: a hypothetical {name} became an actual fact")
            isolation[name] = {"question": question, "facts": evidence, "expected": "unknown", "reply": reply}
        cases.append({**record, "world_models": model_runs, "isolation": isolation})
    return cases
