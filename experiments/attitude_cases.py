"""Review scoped readings of six frozen sentences about what someone thought."""

from collections.abc import Callable

from awlp import attitude, logic
from experiments.coverage_dev77 import _item


HOLDER = "本句说话者"
UTTERANCE = "本次发话"
HOME = ["happens", "所指回家事件"]
REIMBURSEMENT = ["measured", "这笔报销", "截至发话的提交总次数", 2, "次"]
ALARM = ["instance_of", "昨晚的这次告警", "误报"]
LEARNERS = ("参与者甲", "参与者乙")
CLASS = [["learned", person, "分数约分的理解与操作"] for person in LEARNERS]
RULE = ["valid_for", "这条规定", "在当前事项中适用于实习生"]
CASES = {
    "01-07": ("我以为小林已经回家了。", "prior-belief", ["and", HOME,
               ["agent_of", "小林", HOME[1]], ["instance_of", HOME[1], "回家"],
               ["before", HOME[1], "当时的回家判断"]], "当时的回家判断", "回家已发生在当时的判断之前。"),
    "04-07": ("我怀疑这笔报销提交了两次。", "suspicion", REIMBURSEMENT, "这笔报销的怀疑记录",
               "已提交的总次数恰为二，谈的是同一笔报销。"),
    "05-07": ("我怀疑昨晚的告警是误报。", "suspicion", ["and", ALARM,
               ["during", ALARM[1], "相对于本次发话的昨晚"]], "昨晚告警的怀疑记录", "昨晚依双方发话时区确定。"),
    "06-07": ("我认为这两个峰来自同一种物质。", "belief", [logic.OPEN_EXISTS, "?substance",
               ["instance_of", "?substance", "物质类别"], ["and", ["source_of", "?substance", "所指峰甲"],
               ["source_of", "?substance", "所指峰乙"]]], None, "两峰指这次采样中指定的两条峰记录。"),
    "08-07": ("我以为大家都理解了分数约分。", "prior-belief", ["and", *CLASS], "当时的约分判断",
               "双方已确认大家是甲、乙两人，理解按约定的约分掌握标准判断。"),
    "09-07": ("我认为这条规定也适用于实习生。", "belief", RULE, None,
               "前文已有适用群体，这句把实习生加入所认为适用的范围。"),
}


def _observed(content: list) -> list:
    if content[0] == "and":
        return content[1:]
    if content[0] == logic.OPEN_EXISTS:
        _, _, category, sources = content
        return [[atom[0], "示例物质的类别", *atom[2:]] for atom in (category, *sources[1:])]
    return [content]


def reviewed_attitudes(corpus: dict, receive: Callable) -> list[dict]:
    reviewed = []
    for ident, (text, stance, content, record, scope) in CASES.items():
        anchor = UTTERANCE if stance == "prior-belief" else None
        options = {"record": record, "utterance": anchor}
        body = attitude.assertion(HOLDER, content, stance, **options)
        form = body["claim"]
        positive = form[1:] if form[0] == "and" else [form]
        negated = ["not", positive[-1]]
        quote = attitude.quote(content)
        changed = attitude.assertion(HOLDER, ["not", content], stance, **options)["claim"]
        wrong_quote = changed[1:] if changed[0] == "and" else [changed]
        wrong_speaker = [["另一个人" if term == HOLDER else term for term in atom] for atom in positive]
        observations = _observed(content)
        worlds = {
            "explicit-attitude": (positive, "true"),
            "attitude-disputed": ([*positive, negated], "both"),
            "explicitly-denied": ([*positive[:-1], negated], "false"),
            "no-record": ([], "unknown"),
            "different-holder": (wrong_speaker, "unknown"),
            "different-proposition": (wrong_quote, "unknown"),
            "only-content-confirmed": (observations, "unknown"),
            "attitude-with-contrary-world-evidence": ([*positive, ["not", observations[0]]], "true"),
        }
        if stance != "belief":
            worlds["unqualified-current-belief"] = ([["believes", HOLDER, quote]], "unknown")
        if stance == "suspicion":
            worlds["generic-uncertainty"] = ([["uncertain_about", HOLDER, quote]], "unknown")
        if stance == "prior-belief":
            worlds["different-reference-utterance"] = ([*positive[:-1], ["before", record, "另一次发话"]], "unknown")
        entry = _item(corpus[ident], text, body, worlds, {"scope": scope, "holder": HOLDER, "stance": stance,
                                                         "content": content, **options}, receive)
        query = {"act": "ask", "ask": content}
        traces = {}
        for name, atoms, expected in (("only-attitude", positive, "unknown"),
                                      ("content-confirmed", observations, "true")):
            facts = [{"id": f"content:{i}", "literal": atom} for i, atom in enumerate(atoms)]
            result = receive(query, facts)
            if result["state"] != expected:
                raise ValueError(f"quoted content departed from its scope: {ident}/{name}")
            traces[name] = {"facts": facts, "expected": expected, "received": result}
        reviewed.append({**entry, "quoted_content_trials": traces})
    return reviewed
