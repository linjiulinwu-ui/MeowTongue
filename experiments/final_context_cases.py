"""Ground the final frozen contextual assertions, requests and comparisons."""

from collections.abc import Callable
from dataclasses import dataclass

from awlp.attitude import quote
from experiments.measured_readings import Comparison, _review_comparison
from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Context:
    text: str
    act: str
    evidence: tuple[list, ...]
    decoy: list
    agreement: str


LEFT_REPORT = "同一批两份材料的前一份"
RIGHT_REPORT = "同一批两份材料的后一份"
FIRST_CLAIM = ["located", "本批有标签的包裹", "样例西门交付区"]
SECOND_CLAIM = ["located", "本批有标签的包裹", "样例北门交付区"]
FIRST_PART = "语境里先指定的汤份"
SECOND_PART = "语境里再次指到的汤份"

CONTEXTS = {
    "02-01": Context("列车停在三号站台。", "assert", (
        ["happens", "所指列车这次实际停靠"], ["agent_of", "所指列车", "所指列车这次实际停靠"],
        ["located", "所指列车这次实际停靠", "该站三号站台"]),
        ["located", "其他列车的实际停靠", "该站三号站台"], "核对实际停靠、指定列车和该站台。"),
    "02-20": Context("这班车也停那一站。", "assert", (
        ["has_step", "前句指认的列车现行时刻表", "前一班车所指停站记录"],
        ["has_step", "这班车当前生效时刻表", "这班车的对应停站记录"],
        ["located", "前一班车所指停站记录", "前文所指站点"],
        ["located", "这班车的对应停站记录", "前文所指站点"]),
        ["located", "这班车旧时刻表同类停站记录", "前文所指站点"],
        "此处按现行时刻表的经停读解；‘也’链接前一班车和同一站点。"),
    "04-20": Context("这两份里只有后者是真的。", "assert", (
        ["measured", LEFT_REPORT, "本次交接列表顺位", 1, "项"],
        ["measured", RIGHT_REPORT, "本次交接列表顺位", 2, "项"],
        ["reports", LEFT_REPORT, quote(FIRST_CLAIM)], ["reports", RIGHT_REPORT, quote(SECOND_CLAIM)],
        ["not", FIRST_CLAIM], SECOND_CLAIM),
        ["located", "另一包裹", "样例北门交付区"], "虚构前文中两份材料各有一条闭合命题；前项要有反证，后项要有支持。"),
    "08-20": Context("她把前面那一步省掉了。", "assert", (
        ["has_step", "双方指认原计划版本", "前文指的步骤"],
        ["agent_of", "上文她的指认对象", "实际跳过指定步骤的此次执行"],
        ["happens", "实际跳过指定步骤的此次执行"],
        ["excluded_from", "前文指的步骤", "此次执行的已执行步骤"],
        ["before", "前文指的步骤在原计划的位置", "讨论中的后续步骤在原计划的位置"]),
        ["before", "其他步骤在原计划的位置", "讨论中的后续步骤在原计划的位置"],
        "省略须有此次执行的确证，不能从步骤日志空白推出。‘前面’相对同一计划的后续步骤。"),
    "10-08": Context("请在降雨前收好晒着的谷物。", "request", (
        ["happens", "所指晒粮的收拢和入库"], ["patient_of", "交接时正在晾晒的这批谷物", "所指晒粮的收拢和入库"],
        ["result_of", "这批谷物妥善放在有遮蔽的储处", "所指晒粮的收拢和入库"],
        ["before", "所指晒粮的收拢和入库", "本晒场当地这次降雨"]),
        ["before", "所指晒粮的收拢和入库", "另一场降雨"], "收好包含指定批次入储。完成核验使用当地这次降雨的时点或直接次序证据。"),
    "10-20": Context("把同样的措施用在那块地上。", "request", (
        ["happens", "受话者在所指地块的本次作业"], ["patient_of", "上文指着的那块地", "受话者在所指地块的本次作业"],
        ["instance_of", "前文已采用的作业", "前文确认的措施方案"],
        ["instance_of", "受话者在所指地块的本次作业", "前文确认的措施方案"]),
        ["instance_of", "受话者在所指地块的本次作业", "类似但不同的措施方案"],
        "复用前文措施的方案身份，本次执行事件和此前执行事件各有身份。"),
    "11-05": Context("晾衣服前先擦干晾衣杆。", "request", (
        ["happens", "本轮擦拭晾衣杆"], ["patient_of", "本轮准备使用的晾衣杆", "本轮擦拭晾衣杆"],
        ["result_of", "本轮晾衣杆表面擦拭后已干", "本轮擦拭晾衣杆"],
        ["before", "本轮擦拭晾衣杆", "本轮衣物上杆开始晾晒"]),
        ["before", "本轮擦拭晾衣杆", "下一轮晾晒"], "核对同一根晾衣杆实际擦干后的顺序。"),
    "12-08": Context("请替我向小周问好。", "request", (
        ["source_of", "本请求的原说话者", "本次获托转达的问好内容"],
        ["instance_of", "本次获托转达的问好内容", "向收件人致问候"],
        ["deliver", "本请求的受话转达人", "本次获托转达的问好内容", "小周"]),
        ["deliver", "本请求的受话转达人", "本次获托转达的问好内容", "另一个收件人"],
        "小周是终点，受话者是转达人，原说话者仍是问候来源。"),
}


def _opposite(atom: list) -> list:
    return atom[1] if atom[0] == "not" else ["not", atom]


def _context(ident: str, source: dict, spec: Context, receive: Callable) -> dict:
    inputs = list(spec.evidence)
    fixed, last = inputs[:-1], inputs[-1]
    opposite = _opposite(last)
    clause = ["and", *inputs]
    speech = {"act": spec.act, "goal" if spec.act == "request" else "claim": clause}
    worlds = {
        "exact-context-and-role": (inputs, "true"),
        "explicitly-refuted-final-link": ([*fixed, opposite], "false"),
        "conflicting-final-link": ([*inputs, opposite], "both"),
        "missing-final-link": (fixed, "unknown"),
        "plausible-but-different-reference": ([*fixed, spec.decoy], "unknown"),
        "no-evidence": ([], "unknown"),
    }
    if ident == "02-01":
        worlds["timetable-without-actual-stop"] = ([*inputs[1:], ["scheduled_for", inputs[0][1], 100]], "unknown")
    if ident == "04-20":
        worlds["first-report-unverified"] = ([*inputs[:4], last], "unknown")
        worlds["both-reports-supported"] = ([*inputs[:4], FIRST_CLAIM, last], "false")
        worlds["quotes-without-world-evidence"] = (inputs[:4], "unknown")
    if ident == "08-20":
        worlds["absence-of-step-evidence-is-not-omission"] = ([*inputs[:3], last], "unknown")
    return trial_case(source, spec.text, speech, {"act": "ask", "ask": clause}, {}, worlds, spec.agreement, receive)


def _salt(source: dict, receive: Callable) -> dict:
    prior = ["requires_resource", FIRST_PART, "相对于普通配方的少盐要求"]
    target = ["patient_of", SECOND_PART, "本次调第二份汤的盐"]
    used = ["measured", "本次调第二份汤的盐", "实际加入食盐量", "?grams", "克"]
    base = ["measured", "两份共用的普通配方", "普通加盐量", 5, "克"]
    formula = ["and", prior, target, base, ["exists", {"?grams": "salt"}, ["and", used, ["lt", "?grams", 5]]]]
    good, wrong = [[*used[:3], value, used[-1]] for value in (3, 5)]
    fixed = [prior, target, base]
    return trial_case(source, "那一份也要少放盐。", {"act": "request", "goal": formula}, {"act": "ask", "ask": formula},
                      {"salt": [3, 5]}, {
        "correct-portion-reduced": ([*fixed, good], "true"),
        "only-ordinary-amount": ([*fixed, wrong, ["not", good]], "false"),
        "inconsistent-reading": ([*fixed, good, wrong, ["not", good]], "both"),
        "first-portion-only": ([*fixed, [good[0], "本次调第一份汤的盐", *good[2:]]], "unknown"),
        "no-baseline": ([prior, target, good], "unknown"),
        "same-number-different-unit": ([*fixed, [*good[:-1], "茶匙"]], "unknown"),
    }, "前一份的少盐要求延伸到指定第二份。数值仅为双方本例的普通配方和读数。", receive)


def _separate(source: dict, receive: Callable) -> dict:
    containers = "这些物品的落位容器", "那些物品的落位容器"
    domains = {"these": ["这些甲", "这些乙"], "those": ["那些甲", "那些乙"]}
    actual = [["agent_of", "前文明确的她", "同一批物品的分置"], ["happens", "同一批物品的分置"],
              ["differs_from", *containers]]
    query = ["and", *actual,
             *[["forall", {"?item": group}, ["located", "?item", location]]
               for group, location in zip(domains, containers, strict=True)]]
    facts = [["located", item, location] for items, location in zip(domains.values(), containers, strict=True) for item in items]
    latest = facts[-1]
    return trial_case(source, "她把这些和那些分开了。", {"act": "assert", "claim": query}, {"act": "ask", "ask": query}, domains, {
        "two-groups-separately-located": ([*actual, *facts], "true"),
        "last-item-explicitly-mixed": ([*actual, *facts[:-1], ["not", latest], [*latest[:-1], containers[0]]], "false"),
        "last-item-disputed": ([*actual, *facts, ["not", latest]], "both"),
        "one-item-missing": ([*actual, *facts[:-1]], "unknown"),
        "only-another-operator": ([*[a for a in actual if a[0] != "agent_of"], *facts,
                                   ["agent_of", "另一个人", "同一批物品的分置"]], "unknown"),
        "container-identity-unchecked": ([*actual[:-1], *facts], "unknown"),
    }, "两组已指认物品各核对完整有限清单，容器不同，且分置行动属于同一执行者。", receive)


def _fee_cap(source: dict, receive: Callable) -> dict:
    limit = ["threshold", "本虚构条款未付金额基数的违约金上限", 5, "百分比"]
    principal = ["owed", "本条所指买方", "本条所指卖方", "?principal", "分"]
    fee = ["measured", "本条同一笔未付金额对应的违约金", "已核对金额", "?fee", "分"]
    formula = ["and", limit, ["forall", {"?principal": "principals", "?fee": "fees"},
                ["implies", ["and", principal, fee], ["le", ["mul", 100, "?fee"], ["mul", 5, "?principal"]]]]]
    owed = [*principal[:3], 100, principal[-1]]
    equal, excessive = [[*fee[:3], value, fee[-1]] for value in (5, 6)]
    return trial_case(source, "违约金不得高于未付金额的百分之五。", {"act": "assert", "claim": formula},
                      {"act": "ask", "ask": formula}, {"principals": [100], "fees": [5, 6]}, {
        "equality-allowed": ([limit, owed, equal, ["not", excessive]], "true"),
        "known-excess": ([limit, owed, excessive], "false"),
        "conflicting-excess-reading": ([limit, owed, equal, excessive, ["not", excessive]], "both"),
        "fee-not-measured": ([limit, owed], "unknown"),
        "other-currency": ([limit, [*owed[:-1], "元"], excessive], "unknown"),
        "wrong-debt": ([limit, [owed[0], "另一个买方", *owed[2:]], excessive], "unknown"),
    }, "人工构造的条款样例。未付金额和违约金使用同一笔款项和同一单位；交叉乘法允许等于上限。", receive)


CAT = Comparison("这只猫比那只亲人得多。",
                 "仅用双方约定的同场实测亲近行为分数。‘得多’在该样例指至少相差三级。",
                 "当前指认猫的同场核对", "对照猫的同场核对", "约定同场亲近程度", "行为级",
                 7, 6, 4, ["ge", ["sub", "?left", "?right"], 3])


def reviewed_final_contexts(corpus: dict, receive: Callable) -> list[dict]:
    return [*(_context(key, corpus[key], spec, receive) for key, spec in CONTEXTS.items()),
            _salt(corpus["07-20"], receive), _separate(corpus["11-20"], receive), _fee_cap(corpus["09-18"], receive),
            _review_comparison("12-18", CAT, corpus, receive)]
