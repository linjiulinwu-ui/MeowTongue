"""Check the distinct receipt, guard and goal of frozen conditional requests."""

from collections.abc import Callable

from awlp import logic, time_language

CASES = ("06-04", "10-04", "02-04")


def _exists(variable: str, evidence: list, formula: list) -> list:
    return [logic.OPEN_EXISTS, variable, evidence, formula]


def guard_state(guard: str, counter: str = "unknown") -> str:
    """Combine a condition's evidence with independently supported counterevidence."""
    return {(False, False): "unknown", (True, False): "true",
            (False, True): "false", (True, True): "both"}[
        guard in {"true", "both"}, guard in {"false", "both"} or counter in {"true", "both"}]


def _review(source: dict, text: str, when: list, goal: list, worlds: dict, agreement: dict,
            receive: Callable, *, counter: list | None = None, goal_counter: list | None = None) -> dict:
    if source["text"] != text:
        raise ValueError(f"frozen conditional request changed: {source['id']}")
    body = {"act": "request", "goal": goal, "when": when}
    questions = {"when": {"act": "ask", "ask": when}, "goal": {"act": "ask", "ask": goal}}
    if counter is not None:
        questions["counter"] = {"act": "ask", "ask": counter}
    if goal_counter is not None:
        questions["goal_counter"] = {"act": "ask", "ask": goal_counter}
    trials = {}
    for name, (atoms, expected_guard, expected_goal) in worlds.items():
        facts = [{"id": f"local:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        receipt = receive(body, facts)
        if receipt["state"] != "received" or receipt["value"] != {"act": "request"}:
            raise ValueError(f"conditional request changed its receipt: {source['id']} {name}")
        answers = {key: receive(question, facts) for key, question in questions.items()}
        decision = guard_state(answers["when"]["state"], answers.get("counter", {}).get("state", "unknown"))
        completed = guard_state(answers["goal"]["state"], answers.get("goal_counter", {}).get("state", "unknown"))
        if (decision, completed) != (expected_guard, expected_goal):
            raise ValueError(f"conditional result changed: {source['id']} {name}")
        trials[name] = {"facts": facts, "receipt": receipt, "answers": answers,
                        "guard": decision, "goal": expected_goal}
    return {"id": source["id"], "text": text, "request": body, "questions": questions,
            "agreement": agreement, "trials": trials}


def _temperature(corpus: dict, receive: Callable) -> dict:
    sample, use = "所指样本", "此次试验"
    observation, scale = "该样本本次贮存测温", "百分之一摄氏度"
    sample_role = ["patient_of", sample, observation]
    measured = ["measured", observation, "贮存温度", "?value", scale]
    above = ["and", sample_role, _exists("?value", measured, ["gt", "?value", 400])]
    at_most = ["and", sample_role, _exists("?value", measured, ["le", "?value", 400])]
    goal = ["excluded_from", sample, use]
    warm, equal = ([*measured[:3], value, scale] for value in (401, 400))
    trials = {
        "above-and-excluded": ([sample_role, warm, goal, ["holds", "保管人", sample]], "true", "true"),
        "exactly-four": ([sample_role, equal], "false", "unknown"),
        "contradictory-observations": ([sample_role, warm, equal], "both", "unknown"),
        "measured-another-sample": ([["patient_of", "另一样本", observation], warm], "unknown", "unknown"),
        "different-unit": ([sample_role, [*warm[:-1], "华氏度"]], "unknown", "unknown"),
        "estimate-only": ([sample_role, ["estimated", *warm[1:]]], "unknown", "unknown"),
        "wrong-experiment": ([sample_role, warm, ["excluded_from", sample, "另一次试验"]], "true", "unknown"),
        "guard-known-goal-denied": ([sample_role, warm, ["not", goal]], "true", "false"),
    }
    return _review(corpus["06-04"], "如果温度超过四度，就弃用该样本。", above, goal, trials,
                   {"sample": sample, "experiment": use, "observation": observation, "scale": scale,
                    "threshold": 400, "recipient": "the recipient who can exclude the sample from this experiment"},
                   receive, counter=at_most)


def _frost(corpus: dict, receive: Callable) -> dict:
    anchor = "2026-12-02T22:15:00+08:00"
    day, _ = time_language.day_window(anchor, "明天")
    start, stop = day + 6 * 3600, day + 12 * 3600
    weather, cover, plants, film, bed = "本苗床这次降霜", "此次盖膜", "所指幼苗", "所指薄膜", "所指苗床"
    actual = ["happens", weather]
    type_of = ["instance_of", weather, "实际降霜事件"]
    site = ["located", weather, bed]
    bounded = _exists("?t", ["occurs_at", weather, "?t"], ["and", ["ge", "?t", start], ["lt", "?t", stop]])
    when = ["and", actual, type_of, site, bounded]
    film_coverage = "所指幼苗由所指薄膜覆盖的状态"
    outcome = ["result_of", film_coverage, cover]
    goal = ["and", ["happens", cover], ["instance_of", cover, "oewn-01335412-v"],
            ["agent_of", "受话执行者", cover], ["patient_of", plants, cover],
            ["instrument_of", film, cover], ["covered_by", plants, film], outcome]
    timely = [actual, type_of, site, ["occurs_at", weather, start]]
    trials = {
        "morning-start-and-correct-cover": ([*timely, *goal[1:]], "true", "true"),
        "noon-boundary": ([*timely[:-1], ["occurs_at", weather, stop]], "unknown", "unknown"),
        "wrong-day": ([*timely[:-1], ["occurs_at", weather, start - 86400]], "unknown", "unknown"),
        "forecast-is-not-observation": ([type_of, site, ["scheduled_for", weather, start]], "unknown", "unknown"),
        "another-bed": ([actual, type_of, ["located", weather, "另一苗床"], timely[-1]], "unknown", "unknown"),
        "wrong-cover-material": ([*timely, *goal[1:5], ["instrument_of", "布毯", cover],
                                  ["covered_by", plants, "布毯"]], "true", "unknown"),
        "another-event-produced-covering": ([*timely, *goal[1:-1],
                                             ["result_of", film_coverage, "他人后续盖膜"]], "true", "unknown"),
        "explicit-no-frost": ([["not", actual]], "false", "unknown"),
    }
    return _review(corpus["10-04"], "如果明早降霜，就给幼苗盖膜。", when, goal, trials,
                   {"utterance_time": anchor, "shared_morning_utc": [start, stop], "upper": "exclusive",
                    "bed": bed, "plants": plants, "film": film, "effect": film_coverage}, receive)


def _transit(corpus: dict, receive: Callable) -> dict:
    bus, plan = "此次末班班次", "双方所指行程"
    canceled, ride = "此班次停运", "旅客乘出租车"
    when = ["and", ["happens", canceled], ["instance_of", canceled, "实际停运事件"], ["patient_of", bus, canceled]]
    goal = ["and", ["has_step", plan, ride], ["excluded_from", bus, plan], ["alternative_to", ride, bus],
            ["happens", ride], ["instance_of", ride, "出租车乘坐事件"],
            ["agent_of", "所指乘客", ride], ["instrument_of", "此趟出租车", ride]]
    facts = [*when[1:], *goal[1:]]
    trials = {
        "canceled-and-taxi-replacement": (facts, "true", "true"),
        "missed-operating-bus": ([["not", when[1]], ["happens", "旅客晚到"]], "false", "unknown"),
        "different-service-is-canceled": ([*when[1:3], ["patient_of", "另一个班次", canceled]], "unknown", "unknown"),
        "only-booked-a-taxi": ([*when[1:], *goal[1:4], ["scheduled_for", ride, 60]], "true", "unknown"),
        "replacement-in-another-trip": ([*when[1:], ["has_step", "另一行程", ride], *goal[2:]], "true", "unknown"),
        "old-bus-leg-still-present": ([*when[1:], goal[1], ["not", goal[2]], *goal[3:]], "true", "false"),
    }
    return _review(corpus["02-04"], "如果末班车停运，就改乘出租车。", when, goal, trials,
                   {"bus": bus, "plan": plan, "passenger": "所指乘客",
                    "reading": "conditional directive to replace the bus in the same trip and ride the taxi"}, receive)


def reviewed_conditionals(corpus: dict, receive: Callable) -> list[dict]:
    return [_temperature(corpus, receive), _frost(corpus, receive), _transit(corpus, receive)]
