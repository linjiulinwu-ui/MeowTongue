"""Verify scoped candidate answers to frozen who and when questions."""

from collections.abc import Callable

from awlp.time_language import day_window

WHO = ("01-11", "11-11", "12-11")
WHEN = ("01-12", "02-12", "06-12")
IDS = WHO + WHEN


def _check(source: dict, text: str, question: dict, domains: dict, worlds: dict, receive: Callable) -> dict:
    if source["text"] != text:
        raise ValueError(f"frozen question changed: {source['id']}")
    (variable, domain), = question["bind"].items()
    trials = {}
    for label, (atoms, states) in worlds.items():
        facts = [{"id": f"local-{n}", "literal": atom} for n, atom in enumerate(atoms, 1)]
        reply = receive(question, facts, domains)
        actual = {row["bind"][variable]: row["state"] for row in reply["value"]["rows"]}
        expected = {member: states.get(member, "unknown") for member in domains[domain]}
        if len(actual) != len(reply["value"]["rows"]) or actual != expected:
            raise ValueError(f"{source['id']} {label} changed candidate answers")
        trials[label] = {"facts": facts, "expected": [[item, state] for item, state in expected.items()], "reply": reply}
    return {"id": source["id"], "text": text, "question": question, "domains": domains, "trials": trials}


def _who(source: dict, text: str, item: str, action: str, old: str, destination: str, receive: Callable) -> dict:
    event = "本次登记的移动事件"
    domains = {"people": ["甲", "乙", "丙"], "events": [event]}
    roles = [["agent_of", "?who", "?event"], ["happens", "?event"], ["instance_of", "?event", action],
             ["patient_of", item, "?event"], ["changes_state", "?event", item, old, destination]]
    formula = ["exists", {"?event": "events"}, ["and", *roles]]
    query = {"act": "ask", "ask": formula, "bind": {"?who": "people"}}
    base = [[event if term == "?event" else "甲" if term == "?who" else term for term in atom] for atom in roles]
    actor = base[0]
    variants = {
        "one-verified-actor": (base, {"甲": "true"}),
        "two-verified-actors": ([*base, ["agent_of", "乙", event]], {"甲": "true", "乙": "true"}),
        "contradictory-actor": ([*base, ["not", actor], ["agent_of", "乙", event]], {"甲": "both", "乙": "true"}),
        "actor-explicitly-excluded": ([*base[1:], ["not", actor]], {"甲": "false"}),
        "only-scheduled": ([actor, ["scheduled_for", event, 400], *base[2:]], {}),
        "patient-is-not-the-actor": ([["patient_of", "甲", event], *base[1:]], {}),
        "person-moved-a-different-item": ([*base[:3], ["patient_of", "近似物件", event], base[4]], {}),
        "movement-result-belongs-to-different-event": (
            [*base[:4], ["changes_state", "另一次移动", item, old, destination]], {}),
        "different-destination": ([*base[:4], [*base[4][:-1], "其他地方"]], {}),
        "actor-outside-agreed-roster": ([["agent_of", "丁", event], *base[1:]], {}),
        "no-recorded-evidence": ([], {}),
    }
    return _check(source, text, query, domains, variants, receive)


def _when(source: dict, text: str, event: str, plan: str, receive: Callable, *, tomorrow: bool) -> dict:
    first, end = day_window("2026-12-02T17:00:00+08:00", "明天")
    early, later, after = first + 8 * 3600, first + 9 * 3600, end
    times = [early, later, after]
    # A schedule time belongs to one published revision of the specific event.
    revision = f"{plan}中的{event}排期"
    scheduled = ["scheduled_for", revision, "?when"]
    scoped = [["version_of", revision, event], ["listed_in", revision, plan]]
    body = ["and", *scoped, scheduled]
    if tomorrow:
        body.extend([["ge", "?when", first], ["lt", "?when", end]])
    query = {"act": "ask", "ask": body, "bind": {"?when": "times"}}
    booking = [*scheduled[:2], early]
    alternative = [*scheduled[:2], later]
    crossed = {after: "false"} if tomorrow else {}
    variants = {
        "one-scheduled-time": ([*scoped, booking], {**crossed, early: "true"}),
        "two-unreconciled-scheduled-options": (
            [*scoped, booking, alternative], {**crossed, early: "true", later: "true"}),
        "one-time-disputed": ([*scoped, booking, ["not", booking]], {**crossed, early: "both"}),
        "only-time-revoked": ([*scoped, ["not", booking]], {**crossed, early: "false"}),
        "actual-start-without-schedule": ([*scoped, ["starts_at", event, early]], crossed),
        "next-midnight": ([*scoped, [*scheduled[:2], after]], crossed if tomorrow else {after: "true"}),
        "previous-timetable-with-active-row": (
            [*scoped, ["version_of", "旧版排期", event], ["scheduled_for", "旧版排期", early]], crossed),
        "other-trip-same-time": ([*scoped, ["scheduled_for", "不同班次", early]], crossed),
        "no-recorded-evidence": ([], crossed),
    }
    return _check(source, text, query, {"times": times}, variants, receive)


def _artist(source: dict, receive: Callable) -> dict:
    event, artifact = "这张画的创作事件", "所指这张画"
    domains = {"people": ["甲", "乙", "丙"], "events": [event]}
    query = {"act": "ask", "bind": {"?who": "people"}, "ask": ["exists", {"?creation": "events"}, ["and",
             ["agent_of", "?who", "?creation"], ["happens", "?creation"],
             ["instance_of", "?creation", "oewn-01688794-v"], ["result_of", artifact, "?creation"]]]}
    actor = ["agent_of", "甲", event]
    base = [actor, ["happens", event], ["instance_of", event, "oewn-01688794-v"], ["result_of", artifact, event]]
    return _check(source, "谁画了这张画？", query, domains, {
        "one-artist": (base, {"甲": "true"}),
        "two-artists": ([*base, ["agent_of", "乙", event]], {"甲": "true", "乙": "true"}),
        "artist-disputed": ([*base, ["not", actor]], {"甲": "both"}),
        "artist-excluded": ([*base[1:], ["not", actor]], {"甲": "false"}),
        "owner-not-artist": ([*base[1:], ["owns", "甲", artifact]], {}),
        "painted-another-picture": ([*base[:-1], ["result_of", "另一张画", event]], {}),
        "planned-painting": ([actor, ["scheduled_for", event, 400], *base[2:]], {}),
        "restoration-instead-of-creation": ([*base[:2], ["instance_of", event, "修复成品"], base[-1]], {}),
        "no-recorded-evidence": ([], {}),
    }, receive)


def _collected(source: dict, receive: Callable) -> dict:
    sample, event = "所指样本", "这份样本的实际采集事件"
    early, late, other = 100, 220, 320
    domains = {"times": [early, late, other], "events": [event]}
    query = {"act": "ask", "bind": {"?when": "times"}, "ask": ["exists", {"?collection": "events"}, ["and",
             ["happens", "?collection"], ["instance_of", "?collection", "实际采集样本"],
             ["result_of", sample, "?collection"], ["occurs_at", "?collection", "?when"]]]}
    base = [["happens", event], ["instance_of", event, "实际采集样本"], ["result_of", sample, event]]
    taken = ["occurs_at", event, early]
    return _check(source, "样本什么时候采集的？", query, domains, {
        "actual-time": ([*base, taken], {early: "true"}),
        "unreconciled-records": ([*base, taken, ["occurs_at", event, late]], {early: "true", late: "true"}),
        "time-disputed": ([*base, taken, ["not", taken]], {early: "both"}),
        "time-excluded": ([*base, ["not", taken]], {early: "false"}),
        "logging-time": ([*base, ["recorded_at", "采集记录", early]], {}),
        "plan-only": ([*base[1:], ["scheduled_for", event, early]], {}),
        "other-sample": ([*base[:2], ["result_of", "另一份样本", event], taken], {}),
        "storage-event-time": ([*base, ["occurs_at", "本样本存放事件", early]], {}),
        "no-recorded-evidence": ([], {}),
    }, receive)


def reviewed_questions(corpus: dict, receive: Callable) -> list[dict]:
    return [
        _who(corpus["01-11"], "谁拿走了备用钥匙？", "所指备用钥匙", "从保管位置取出并带走",
             "备用钥匙保管位置", "实际带离保管位置", receive),
        _who(corpus["11-11"], "谁把地毯搬到了客厅？", "所指地毯", "oewn-01957669-v",
             "此前摆放位置", "所指客厅", receive),
        _when(corpus["01-12"], "明天几点集合？", "本次集合", "这组人当前的集合通知", receive, tomorrow=True),
        _when(corpus["02-12"], "轮渡什么时候开？", "所指轮渡班次", "当前有效的轮渡班次表", receive, tomorrow=False),
        _artist(corpus["12-11"], receive),
        _collected(corpus["06-12"], receive),
    ]
