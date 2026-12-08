"""Checked readings for six existing items in the frozen expression benchmark."""

from collections.abc import Callable

from awlp import logic, observation


def _witness(variable: str, guard: list, formula: list) -> list:
    return [logic.OPEN_EXISTS, variable, guard, formula]


def _item(source: dict, text: str, body: dict, worlds: dict, agreed: dict, receive: Callable, *,
          domains: dict | None = None) -> dict:
    if source["text"] != text:
        raise ValueError(f"reviewed text changed for {source['id']}")
    question = body if body["act"] == "ask" else {"act": "ask", "ask": body["claim"]}
    traces = {}
    for name, (atoms, expected) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        reply = receive(question, facts, domains)
        state = observation.threshold_state(reply) if domains else reply["state"]
        if state != expected:
            raise ValueError(f"{source['id']} {name} produced {state}, expected {expected}")
        trials = {"facts": facts, "expected": expected, "received": reply, "decision": state}
        if body["act"] == "assert":
            receipt = receive(body, facts)
            if receipt["state"] != "received" or receipt["value"] != {"act": "assert"}:
                raise ValueError(f"{source['id']} did not retain its speech act")
            trials["receipt"] = receipt
        traces[name] = trials
    return {"id": source["id"], "text": text, "statement": body, "question": question, "domains": domains or {},
            "agreement": agreed, "trials": traces}


def _batch(corpus: dict, receive: Callable) -> dict:
    remaining, sampled, category = "剩余样本", "昨取样本", "采样批次"
    claim = _witness("?lot", ["member_of", remaining, "?lot"],
                     ["and", ["member_of", sampled, "?lot"], ["instance_of", "?lot", category]])
    actual = [["member_of", member, "采样批次甲"] for member in (remaining, sampled)]
    typed = ["instance_of", "采样批次甲", category]
    worlds = {
        "one-batch": ([*actual, typed], "true"),
        "two-batches": ([actual[0], ["member_of", sampled, "批次乙"], typed,
                         ["instance_of", "批次乙", category]], "unknown"),
        "same-container": ([*actual, ["instance_of", "采样批次甲", "运输箱"]], "unknown"),
        "wrong-sample": ([actual[0], ["member_of", "上周样本", "采样批次甲"], typed], "unknown"),
        "contradictory-records": ([*actual, typed, ["not", actual[1]]], "true"),
    }
    return _item(corpus["06-20"], "剩下那份样本和昨天取的是同一批。", {"act": "assert", "claim": claim},
                 worlds, {"references": [remaining, sampled], "batch_type": category,
                          "selection": "the second reference was collected on the previous local calendar day"}, receive)


def _weight(corpus: dict, receive: Callable) -> dict:
    body = observation.measured_order("大浴巾", "小浴巾", "质量", "毫克")
    right = ["measured", "小浴巾", "质量", 480_000, "毫克"]
    left = ["measured", "大浴巾", "质量", 481_000, "毫克"]
    worlds = {
        "greater-mass": ([left, right], "true"),
        "equal": ([["measured", "大浴巾", "质量", 480_000, "毫克"], right], "unknown"),
        "reverse": ([["measured", "大浴巾", "质量", 479_000, "毫克"], right], "unknown"),
        "wrong-quantity": ([["measured", "大浴巾", "面积", 481_000, "平方毫米"], right], "unknown"),
        "different-unit": ([["measured", "大浴巾", "质量", 481, "克"], right], "unknown"),
        "other-towel": ([["measured", "另一浴巾", "质量", 481_000, "毫克"], right], "unknown"),
        "missing-right-observation": ([left], "unknown"),
    }
    return _item(corpus["11-18"], "大浴巾比小浴巾重。", body, worlds,
                 {"larger_towel": "大浴巾", "smaller_towel": "小浴巾", "unit": "毫克",
                  "attribute": "质量", "condition": "comparable observations in the same context"}, receive)


def _refund(corpus: dict, receive: Callable) -> dict:
    transaction, unit = "这笔交易", "人民币分"
    paid = ["measured", transaction, "原付款总额", "?paid", unit]
    back = ["measured", transaction, "实际退款总额", "?back", unit]
    positive_amounts = ["and", ["ge", "?paid", 0], ["ge", "?back", 0],
                        ["lt", "?back", ["sub", "?paid", "?back"]]]
    body = {"act": "assert", "claim": _witness("?paid", paid, _witness("?back", back, positive_amounts))}
    amount = ["measured", transaction, "实际退款总额", 49, unit]
    worlds = {
        "odd-total-below-half": ([["measured", transaction, "原付款总额", 99, unit], amount], "true"),
        "exact-half": ([["measured", transaction, "原付款总额", 98, unit], amount], "unknown"),
        "above-half": ([["measured", transaction, "原付款总额", 97, unit], amount], "unknown"),
        "different-transaction": ([["measured", "其他交易", "原付款总额", 99, unit], amount], "unknown"),
        "different-currency": ([["measured", transaction, "原付款总额", 99, "美元分"], amount], "unknown"),
        "integer-limit": ([["measured", transaction, "原付款总额", 2**63 - 1, unit],
                           ["measured", transaction, "实际退款总额", 2**62, unit]], "unknown"),
        "invalid-negative-refund": ([["measured", transaction, "原付款总额", 99, unit],
                                    ["measured", transaction, "实际退款总额", -1, unit]], "unknown"),
        "installment-is-not-the-total": ([["measured", transaction, "原付款总额", 100, unit],
                                          ["measured", transaction, "实际退款总额", 60, unit],
                                          ["refunded", transaction, 20, unit]], "unknown"),
    }
    return _item(corpus["04-18"], "退款金额少于原付款的一半。", body, worlds,
                 {"transaction": transaction, "unit": unit,
                  "amount_basis": "nonnegative original payment and actual refund totals, using separate ledger properties"},
                 receive)


def _delivery(corpus: dict, receive: Callable) -> dict:
    courier, form, recipient = "上述交付者", "那张表", "上述接收者"
    atom = ["deliver", courier, form, recipient]
    worlds = {
        "delivered": ([atom], "true"),
        "other-recipient": ([["deliver", courier, form, "另一人"]], "unknown"),
        "different-item": ([["deliver", courier, "另一张表", recipient]], "unknown"),
        "received-without-courier": ([["received", recipient, form]], "unknown"),
        "reverse": ([["deliver", recipient, form, courier]], "unknown"),
        "explicit-refutation": ([["not", atom]], "false"),
        "conflicting-observations": ([atom, ["not", atom]], "both"),
    }
    return _item(corpus["01-20"], "他把那张表交给她了。", {"act": "assert", "claim": atom}, worlds,
                 {"courier": courier, "item": form, "recipient": recipient}, receive)


def _departures(corpus: dict, receive: Callable) -> dict:
    earlier, later = "她先前离开", "他实际离开"
    leave = "oewn-02013448-v"
    happened = [["happens", earlier], ["happens", later]]
    types = [["instance_of", earlier, leave], ["instance_of", later, leave]]
    people = [["agent_of", "她", earlier], ["agent_of", "他", later]]
    order = ["before", earlier, later]
    actual = [*happened, *types, *people]
    worlds = {
        "two-actual-departures": ([*actual, order], "true"),
        "reversed": ([*actual, ["before", later, earlier]], "unknown"),
        "planned": ([*types, *people, ["scheduled_for", earlier, 10], ["scheduled_for", later, 20]], "unknown"),
        "wrong-later-kind": ([*happened, *people, types[0], ["instance_of", later, "留在原地"], order], "unknown"),
        "wrong-later-actor": ([*happened, *types, people[0], ["agent_of", "旁人", later], order], "unknown"),
        "explicit-denial-of-order": ([*actual, ["not", order]], "false"),
    }
    return _item(corpus["12-20"], "他在她离开后也走了。", {"act": "assert", "claim": ["and", *actual, order]},
                 worlds, {"earlier": earlier, "later": later, "action_sense": leave}, receive)


def _error(corpus: dict, receive: Callable) -> dict:
    measurement, attribute = "所指测量", "相对测量误差幅值"
    body, domains = observation.threshold(measurement, attribute, "ppm", 10_000, minimum=0)
    small, high = [["measured", measurement, attribute, value, "ppm"] for value in (9999, 10001)]
    worlds = {
        "below": ([small], "true"),
        "equal": ([["measured", measurement, attribute, 10_000, "ppm"]], "false"),
        "above": ([high], "false"),
        "conflicting-measurements": ([small, high], "both"),
        "missing": ([], "unknown"),
        "another-measurement": ([["measured", "另一测量", attribute, 9999, "ppm"]], "unknown"),
        "wrong-unit": ([["measured", measurement, attribute, 9999, "千分点"]], "unknown"),
        "estimate-only": ([["estimated", *small[1:]]], "unknown"),
        "rejected-small-record-alone": ([["not", small]], "unknown"),
        "invalid-negative-magnitude": ([["measured", measurement, attribute, -20_000, "ppm"]], "unknown"),
        "signed-deviation-is-a-different-property": ([["measured", measurement, "带符号相对偏差", -20_000, "ppm"]],
                                                    "unknown"),
    }
    return _item(corpus["06-10"], "测量误差低于百分之一吗？", body, worlds,
                 {"measurement": measurement, "attribute": attribute, "unit": "ppm", "bound": 10_000,
                  "minimum": 0, "representation": "error magnitude expressed exactly on a shared integer ppm scale"},
                 receive, domains=domains)


def reviewed_cases(corpus: dict, receive: Callable) -> list[dict]:
    """Evaluate the interpreted claims against positive and counterexample records."""
    return [check(corpus, receive) for check in (_batch, _weight, _refund, _delivery, _departures, _error)]


def repaired_baseline(corpus: dict, archived: dict, receive: Callable) -> list[dict]:
    """Replace loose archived location and class forms after executable counterexamples."""
    forms = (
        ("08-01", "作业本在讲台上。", "讲台上表面"),
        ("11-17", "杯子在桌子上。", "桌面"),
        ("12-01", "那只猫在沙发上。", "沙发上表面"),
        ("09-17", "租赁物在仓库里。", None),
        ("10-01", "种子在仓库里。", None),
        ("07-16", "土豆是蔬菜。", ("食用土豆类", "蔬菜类")),
        ("10-16", "梨树是植物。", ("梨树类", "植物类")),
        ("12-16", "鲸是哺乳动物。", ("鲸类", "哺乳动物类")),
    )
    rows = []
    for ident, text, scope in forms:
        old = archived[ident]["formula"]
        relation, thing, group = old
        if isinstance(scope, tuple):
            if relation != "instance_of":
                raise ValueError(f"{ident} changed its archived instance relation")
            clause = ["subclass_of", *scope]
            counterexample, counter_state = [old], "unknown"
            positive = [clause]
            agreed = {"narrow_class": scope[0], "broad_class": scope[1]}
        elif scope is None:
            if relation != "located":
                raise ValueError(f"{ident} changed its archived location relation")
            clause = ["contains", group, thing]
            counterexample, counter_state = [old, ["not", clause]], "false"
            positive = [clause]
            agreed = {"inside": group, "object": thing}
        else:
            if relation != "located":
                raise ValueError(f"{ident} changed its archived location relation")
            surface, position = ["part_of", scope, group], ["located", thing, scope]
            clause = ["and", surface, position]
            counterexample, counter_state = [old, surface, ["not", position]], "false"
            positive = [surface, position]
            agreed = {"object": thing, "whole": group, "upper_surface": scope}
        worlds = {"specific-positive": (positive, "true"),
                  "archived-overreach": (counterexample, counter_state),
                  "missing": ([], "unknown")}
        proof = _item(corpus[ident], text, {"act": "assert", "claim": clause}, worlds, agreed, receive)
        prior = receive({"act": "ask", "ask": old}, proof["trials"]["archived-overreach"]["facts"])
        if prior["state"] != "true":
            raise ValueError(f"{ident} did not reproduce the archived overreach")
        proof["archived_formula"] = old
        proof["archived_overreach"] = prior
        rows.append(proof)
    return rows
