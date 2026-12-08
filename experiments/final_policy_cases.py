"""The remaining sufficient, concessive and universal frozen policy readings."""

from collections.abc import Callable
from dataclasses import dataclass

from awlp import policy
from experiments.polarity_cases import trial_case


@dataclass(frozen=True)
class Reading:
    text: str
    rule: policy.Policy
    supporting: tuple[list, ...]
    opposing: tuple[list, ...]
    decoy: tuple[list, ...]
    agreement: str


PAID = ["occurs_at", "本合同买方本期实际付款", 125]
DUE = ["due_by", "本合同买方本期付款义务", 100]
UNPAID = ["owed", "本合同买方", "本合同卖方", 20, "分"]
AFTER = ["occurs_at", "本期未清余额核对", 125]
PAID_LATE = ["exists.open", "?paid", [*PAID[:-1], "?paid"], ["gt", "?paid", "?due"]]
CHECKED_AFTER_DUE = ["exists.open", "?checked", [*AFTER[:-1], "?checked"],
                     ["and", ["gt", "?balance", 0], ["gt", "?checked", "?due"]]]
OWED_AFTER_DUE = ["exists.open", "?balance", [*UNPAID[:3], "?balance", UNPAID[-1]], CHECKED_AFTER_DUE]
LATE = ["exists.open", "?due", [*DUE[:-1], "?due"], ["or", PAID_LATE, OWED_AFTER_DUE]]

POLICIES = {
    "02-19": Reading("只要有一条路能到目的地就行。", policy.Policy("本次出行的路线最低验收条件", "sufficient",
        ["listed_in", "本次出行任务", "双方同意的起终点任务"],
        ["exists.open", "?route", ["connects", "?route", "本次出发点", "本次目的地"],
         ["available", "?route"]], ["satisfies", "本次提交的路线集合", "本次路线验收最低要求"]),
        (["connects", "支路甲", "本次出发点", "本次目的地"], ["available", "支路甲"]), (),
        (["connects", "支路甲", "本次出发点", "本次目的地"], ["available", "另一条路"]),
        "任一可通行路线即达验收门槛；没有查到路线时保留未知。"),
    "03-19": Reading("即使退烧了也应按约复查。", policy.Policy("本病例原预约复查规则", "concessive",
        ["listed_in", "本病例原定复查预约", "当前仍有效的复查预约"],
        ["happens", "本病例发烧已消退"], ["requires_resource", "本病例健康安排", "按本病例原有效预约复查"]),
        (["happens", "本病例发烧已消退"],), (["not", ["happens", "本病例发烧已消退"]],),
        (["happens", "另一病例已退烧"],), "人工构造的语言夹具；原有效预约是范围，退烧与否均不解除所述义务。"),
    "07-19": Reading("只要有能代替牛奶的食材就可以。", policy.Policy("这锅食谱接受牛奶替料的条件", "sufficient",
        ["listed_in", "这锅食谱的用奶步骤", "本次确认允许替料的步骤"],
        ["exists.open", "?food", ["replaces", "?food", "原配方牛奶", "这锅食谱的牛奶用处"],
         ["available", "?food"]], ["satisfies", "本次提交的替料集合", "本次牛奶替代验收要求"]),
        (["replaces", "试样甲", "原配方牛奶", "这锅食谱的牛奶用处"], ["available", "试样甲"]), (),
        (["replaces", "试样甲", "原配方牛奶", "另一份食谱的用处"], ["available", "试样甲"]),
        "替代和可用性必须落在同一种食材；本例不指定仅可用某一品种。"),
    "09-04": Reading("如果买方逾期付款，卖方可以解除合同。", policy.Policy("本虚构合同买方逾期时的卖方权利", "sufficient",
        ["listed_in", "所指买方本期付款义务", "本合同解除权适用的付款义务"],
        LATE, ["authorized", "本合同卖方", "因本付款义务逾期而解除", "本合同"]),
        (PAID, DUE), (),
        (["scheduled_for", "本合同买方本期实际付款", 125], DUE),
        "虚构合同约定已证实的逾期实付或到期后仍有欠付均可触发权限，权限与实际解除分别核对。"),
}


def _check_question(question: dict, evidence: list, expected: str, receive: Callable, tag: str) -> dict:
    facts = [{"id": f"policy:{index}", "literal": value} for index, value in enumerate(evidence)]
    reply = receive(question, facts, {})
    if reply["state"] != expected:
        raise ValueError(f"policy {tag} expected {expected}, got {reply['state']}")
    return {"facts": facts, "expected": expected, "reply": reply}


def _scoped(ident: str, source: dict, spec: Reading, receive: Callable) -> dict:
    rule = spec.rule
    terms = rule.declaration()[1:]
    false_result = ["not", terms[-1]]
    query = {"act": "ask", "ask": rule.declaration()}
    case = trial_case(source, spec.text, rule.assertion(), query, {}, {
        "matched-policy": (terms, "true"),
        "policy-effect-explicitly-rejected": ([*terms[:-1], false_result], "false"),
        "policy-record-in-conflict": ([*terms, false_result], "both"),
        "only-context-facts": ([rule.scope, *spec.supporting], "unknown"),
        "only-quoted-effect": ([terms[-1]], "unknown"),
        "unrelated-policy": ([[*term[:1], "另一规则", term[-1]] for term in terms], "unknown"),
    }, spec.agreement, receive)
    apply = rule.applicability()
    ready = [*terms, rule.scope]
    variants = {
        "verified-trigger": ([*ready, *spec.supporting], "true"),
        "scope-explicitly-excluded": ([*terms, ["not", rule.scope], *spec.supporting], "false"),
        "policy-terms-without-context": ([*terms, *spec.supporting], "unknown"),
        "lookalike-event": ([*ready, *spec.decoy], "true" if rule.kind == "concessive" else "unknown"),
        "condition-missing": (ready, "true" if rule.kind == "concessive" else "unknown"),
    }
    if spec.opposing:
        variants["condition-explicitly-refuted"] = ([*ready, *spec.opposing], "true" if rule.kind == "concessive" else "false")
        variants["condition-disputed"] = ([*ready, *spec.supporting, *spec.opposing],
                                           "true" if rule.kind == "concessive" else "both")
    if ident == "09-04":
        variants["overdue-unpaid"] = ([*ready, UNPAID, DUE, AFTER], "true")
        variants["different-effective-times"] = ([*ready, [*PAID[:-1], 501], [*DUE[:-1], 500]], "true")
        variants["payment-on-deadline-with-no-other-evidence"] = ([*ready, DUE, [*PAID[:-1], DUE[-1]]], "unknown")
    examples = {name: _check_question(apply, atoms, state, receive, f"{ident}/{name}")
                for name, (atoms, state) in variants.items()}
    effect = {"act": "ask", "ask": rule.consequence}
    isolated = _check_question(effect, [*ready, *spec.supporting], "unknown", receive, f"{ident}/consequence")
    return {**case, "checks": {"applicability": {"question": apply, "trials": examples},
                               "consequence": {"question": effect, "trials": {"quoted-only": isolated}}}}


UNIVERSALS = {
    "05-19": ("任何能读到凭据的进程都必须审计。", ["instance_of", "?member", "具备读取这批凭据能力的列管进程"],
              ["requires_resource", "?member", "该进程本轮凭据能力专项审计"],
              ["reads_from", "?member", "该批凭据的演练副本"], ["completed", "常规进程登记"],
              "对约定名册内有能力的进程提出审计义务。一次读取演练副本和完成登记均为独立事件。"),
    "09-19": ("任何实际控制数据处理方式的人均受此条约束。", ["instance_of", "?member", "实际决定本数据如何处理的人"],
              ["valid_for", "双方指认的数据处理条款", "?member"],
              ["instance_of", "?member", "名义上审阅数据的职位"], ["valid_for", "另一条数据条款", "?member"],
              "按本处理活动的实际控制能力定范围。职位、其他条款及实际是否履行分别核对。"),
    "09-20": ("本条同样适用于上述情形。", ["listed_in", "?member", "上文明确指到的情形清单"],
              ["valid_for", "本处引用的同一条款", "?member"],
              ["listed_in", "?member", "下个段落列举的不同情形"], ["valid_for", "另一条文", "?member"],
              "本条由上下文明示，前述情形以已复核的范围表确定。"),
}


def _universal(ident: str, source: dict, spec: tuple, receive: Callable) -> dict:
    text, covered, effect, unrelated, other_effect, agreement = spec
    roster = [f"{ident}/语境甲", f"{ident}/语境乙"]
    full = ["completed", f"{ident}/双方确认的名册范围核对"]

    def ground(atom: list, member: str) -> list:
        return [member if part == "?member" else part for part in atom]

    member, excluded = ground(covered, roster[0]), ["not", ground(covered, roster[1])]
    applied = ground(effect, roster[0])
    statement = ["and", full, ["forall", {"?member": "members"}, ["implies", covered, effect]]]
    return trial_case(source, text, {"act": "assert", "claim": statement}, {"act": "ask", "ask": statement},
                      {"members": roster}, {
        "full-scope-checked": ([full, member, excluded, applied], "true"),
        "known-counterexample": ([full, member, excluded, ["not", applied]], "false"),
        "disputed-result": ([full, member, excluded, applied, ["not", applied]], "both"),
        "outside-record-is-not-cover": ([full, ground(unrelated, roster[0]), excluded, applied], "true"),
        "outside-record-is-not-refutation": ([full, ground(unrelated, roster[0]), excluded, ["not", applied]], "unknown"),
        "similar-but-different-effect": ([full, member, excluded, ground(other_effect, roster[0])], "unknown"),
        "unchecked-roster": ([member, excluded, applied], "unknown"),
    }, agreement, receive)


def reviewed_final_policies(corpus: dict, receive: Callable) -> list[dict]:
    return [*(_scoped(key, corpus[key], value, receive) for key, value in POLICIES.items()),
            *(_universal(key, corpus[key], value, receive) for key, value in UNIVERSALS.items())]
