"""Review frozen new-word definitions separately from the evidence about their referents."""

from collections.abc import Callable

from awlp import logic, open_language


def witness(var: str, bind: list, body: list) -> list:
    return [logic.OPEN_EXISTS, var, bind, body]


def evaluate(corpus: dict, key: str, expected: str, word: str, referent: str, example: str,
             body: list, worlds: dict, *, receive: Callable, domains: dict | None = None) -> dict:
    if corpus[key]["text"] != expected:
        raise ValueError(f"frozen definition changed: {key}")
    domains = domains or {}
    definitions = [{"name": word, "params": ["?item"], "body": body}]
    statement = {"act": "define", "define": definitions, "gloss": {word: example}}
    receipt = receive(statement, [], domains)
    if (receipt["state"] != "definition-checked" or receipt["value"] != {
            "act": "define", "definition_digest": open_language._fingerprint(statement)}):
        raise ValueError(f"the definition was not acknowledged: {key}")
    trials = {}
    question = {"act": "ask", "ask": [word, referent], "define": definitions}
    for name, (atoms, wanted) in {**worlds, "definition-alone-is-not-evidence": ([], "unknown")}.items():
        facts = [{"id": f"loc:{index}", "literal": atom} for index, atom in enumerate(atoms)]
        answer = receive(question, facts, domains)
        if answer["state"] != wanted:
            raise ValueError(f"{key} {name}: expected {wanted}, found {answer['state']}")
        trials[name] = {"facts": facts, "expected": wanted, "reply": answer}
    return {"id": key, "text": expected, "statement": statement, "receipt": receipt,
            "question": question, "shared_question": {"act": "ask", "ask": [word, referent]},
            "domains": domains, "trials": trials}


def _guest_desk(corpus: dict, receive: Callable) -> dict:
    person, event, desk = "访客甲", "这一次借用事件", "B-6工位"
    body = ["and", ["instance_of", "?item", "人员"],
            witness("?loan", ["agent_of", "?item", "?loan"], ["and",
                    ["happens", "?loan"], ["instance_of", "?loan", "oewn-02329022-v"],
                    witness("?desk", ["patient_of", "?desk", "?loan"],
                            ["instance_of", "?desk", "提供办公席位的工位"])])]
    base = [["instance_of", person, "人员"], ["agent_of", person, event], ["happens", event],
            ["instance_of", event, "oewn-02329022-v"], ["patient_of", desk, event],
            ["instance_of", desk, "提供办公席位的工位"]]
    return evaluate(corpus, "01-15", "我们把临时借用工位的人叫作游席。", "游席", person,
                    "有实际临时借用工位的人", body, {
                        "qualifying-loan": (base, "true"),
                        "confirmed-not-a-person": ([["not", base[0]]], "false"),
                        "same-referent-is-both-classified-and-denied": ([*base, ["not", base[0]]], "both"),
                        "workspace-owner": ([*base[:1], ["owns", person, desk]], "unknown"),
                        "booking-only": ([*base[:2], ["scheduled_for", event, 10], *base[3:]], "unknown"),
                        "lent-instead-of-borrowed": ([*base[:3], ["instance_of", event, "oewn-02329178-v"],
                                                     *base[4:]], "unknown"),
                        "borrowed-a-laptop": ([*base[:4], ["patient_of", "笔记本电脑", event], base[-1]], "unknown"),
                    }, receive=receive)


def _filtered_oil(corpus: dict, receive: Callable) -> dict:
    oil, event, batch, rounds = "这一盘滤后油", "此滤油工序", "本次约定的油批", "本批实际滤油遍次"
    body = ["and", ["instance_of", "?item", "食用油"],
            ["exists", {"?pass": "passes"}, ["and", ["result_of", "?item", "?pass"], ["happens", "?pass"],
                    ["instance_of", "?pass", "实际滤油工序"], ["has_step", batch, "?pass"],
                    ["measured", "?pass", rounds, 1, "遍"]]]]
    base = [["instance_of", oil, "食用油"], ["result_of", oil, event], ["happens", event],
            ["instance_of", event, "实际滤油工序"], ["has_step", batch, event],
            ["measured", event, rounds, 1, "遍"]]
    return evaluate(corpus, "07-15", "把第一遍滤出来的油叫作头滤油。", "头滤油", oil,
                    "同一约定油批第一遍实际过滤所得的食用油", body, {
                        "first-pass-produced-this-oil": (base, "true"),
                        "second-pass": ([*base[:-1], ["measured", event, rounds, 2, "遍"], ["not", base[-1]]], "false"),
                        "same-pass-has-conflicting-ranks": ([*base, ["measured", event, rounds, 2, "遍"],
                                                            ["not", base[-1]]], "both"),
                        "first-pass-rank-from-another-oil-batch": ([*base[:-1],
                            ["measured", event, "另一油批实际滤油遍次", 1, "遍"]], "unknown"),
                        "oil-produced-by-another-action": ([base[0], ["result_of", oil, "另一工序"], *base[2:]], "unknown"),
                        "planned-first-pass": ([*base[:2], ["scheduled_for", event, 20], *base[3:]], "unknown"),
                    }, receive=receive, domains={"passes": [event]})


def _lesson_quiz(corpus: dict, receive: Callable) -> dict:
    quiz, lesson = "这场测验", "本节课"
    inside = ["and", ["ge", "?start", "?lesson_start"], ["ge", "?start", ["sub", "?end", 180]], ["le", "?stop", "?end"],
              ["le", "?start", "?stop"]]
    body = ["and", ["instance_of", "?item", "实际测验"], ["happens", "?item"],
            witness("?lesson", ["part_of", "?item", "?lesson"], ["and", ["instance_of", "?lesson", "实际课次"],
                    ["happens", "?lesson"], witness("?lesson_start", ["starts_at", "?lesson", "?lesson_start"],
                            witness("?end", ["ends_at", "?lesson", "?end"],
                                    witness("?start", ["starts_at", "?item", "?start"],
                                            witness("?stop", ["ends_at", "?item", "?stop"], inside))))])]
    base = [["instance_of", quiz, "实际测验"], ["happens", quiz], ["part_of", quiz, lesson],
            ["instance_of", lesson, "实际课次"], ["happens", lesson], ["ends_at", lesson, 600], ["starts_at", lesson, 300]]
    return evaluate(corpus, "08-15", "我们把每节课最后三分钟的测验叫作离堂测。", "离堂测", quiz,
                    "全程位于同一课次结束前最后三分钟的实际测验", body, {
                        "exact-opening-boundary": ([*base, ["starts_at", quiz, 420], ["ends_at", quiz, 600]], "true"),
                        "cancelled-quiz": ([["not", base[1]]], "false"),
                        "did-and-did-not-happen": ([*base, ["starts_at", quiz, 420], ["ends_at", quiz, 600],
                                                    ["not", base[1]]], "both"),
                        "starts-before-window": ([*base, ["starts_at", quiz, 419], ["ends_at", quiz, 600]], "unknown"),
                        "runs-past-end-of-lesson": ([*base, ["starts_at", quiz, 590], ["ends_at", quiz, 601]], "unknown"),
                        "starts-before-a-short-lesson": ([*base[:-1], ["starts_at", lesson, 500],
                            ["starts_at", quiz, 420], ["ends_at", quiz, 600]], "unknown"),
                        "belongs-to-a-different-lesson": ([*base[:2], ["part_of", quiz, "另一课次"], *base[3:],
                                                           ["starts_at", quiz, 420], ["ends_at", quiz, 600]], "unknown"),
                        "time-is-only-in-the-plan": ([*base, ["scheduled_for", quiz, "最后三分钟"]], "unknown"),
                    }, receive=receive)


def reviewed_definitions(corpus: dict, receive: Callable) -> list[dict]:
    return [_guest_desk(corpus, receive), _filtered_oil(corpus, receive), _lesson_quiz(corpus, receive)]
