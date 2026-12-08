"""Ground front-desk state and the first actual fee check in their own scopes."""

from collections.abc import Callable

from experiments.coverage_dev80 import _exists, _review

CASES = ("01-04", "04-04")


def _frontdesk(corpus: dict, receive: Callable) -> dict:
    desk = "此次办理的前台服务"
    window, closing = "此次办理时间窗", "所指前台停止对外服务"
    status = "由所指前台关停形成的状态"
    closure = ["happens", closing]
    stop = ["changes_state", closing, desk, "对外办事", "停止对外办事"]
    produced, current = ["result_of", status, closing], ["valid_for", status, window]
    when = ["and", closure, stop, produced, current]
    listener, gate = "本次受话者", "双方所指西门"
    arrival, wait = "本次去西门抵达", "抵达后准备的等待"
    target = "与本次说话者在西门会合"
    destination = ["changes_state", arrival, listener, "尚未抵达所指西门", "抵达所指西门"]
    waiting_for_speaker = ["has_goal", wait, target]
    timing_guard = ["ends_at", arrival, "?arrival_end"]
    wait_guard = ["starts_at", wait, "?wait_start"]
    on_time = _exists("?arrival_end", timing_guard,
                      _exists("?wait_start", wait_guard, ["ge", "?wait_start", "?arrival_end"]))
    too_early = ["and", ["happens", arrival], ["happens", wait],
                 _exists("?arrival_end", timing_guard,
                         _exists("?wait_start", wait_guard, ["lt", "?wait_start", "?arrival_end"]))]
    waiting_atoms = [
        ["happens", arrival], ["instance_of", arrival, "oewn-02009962-v"], ["agent_of", listener, arrival], destination,
        ["happens", wait], ["instance_of", wait, "oewn-02647547-v"], ["agent_of", listener, wait],
        ["located", wait, gate], waiting_for_speaker,
    ]
    goal = ["and", *waiting_atoms, on_time]
    end = ["ends_at", arrival, 900]
    start = ["starts_at", wait, 900]
    earlier = ["starts_at", wait, 899]
    worlds = {
        "closed-before-window-and-still-current": ([*when[1:], ["during", closing, "办理前"]], "true", "unknown"),
        "closed-earlier-but-reopened": ([closure, stop, produced, ["not", current]], "false", "unknown"),
        "physical-door-shut": ([["closed", "前台实体入口"]], "unknown", "unknown"),
        "only-planned-closure": ([["scheduled_for", closing, 700], produced, current], "unknown", "unknown"),
        "closure-status-from-another-desk": (
            [closure, stop, ["result_of", status, "另一前台的关停"], current], "unknown", "unknown"),
        "closure-records-disagree": ([*when[1:], ["not", current]], "both", "unknown"),
        "waits-for-speaker-even-if-speaker-never-arrives": (
            [*when[1:], *waiting_atoms, end, start, ["not", ["happens", target]]], "true", "true"),
        "west-gate-is-only-nearby": (
            [*when[1:], *waiting_atoms[:3], ["near", arrival, gate], *waiting_atoms[4:], end, start], "true", "unknown"),
        "awaits-another-person": (
            [*when[1:], *waiting_atoms[:-1], ["has_goal", wait, "在西门会合另一人"], end, start], "true", "unknown"),
        "began-waiting-before-arrival": ([*when[1:], *waiting_atoms, end, earlier], "true", "false"),
        "two-contradictory-starts": ([*when[1:], *waiting_atoms, end, start, earlier], "true", "both"),
    }
    return _review(corpus["01-04"], "如果前台关门，就到西门等我。", when, goal, worlds,
                   {"reading": "a service closure with an applicable state during the agreed window",
                    "scope": window, "listener": listener, "speaker": "本次说话者",
                    "meeting_goal": target, "gate": gate, "timing": "integer seconds on the agreed time base"},
                   receive, goal_counter=too_early)


def _fees(corpus: dict, receive: Callable) -> dict:
    record, unit = "该轮同一对账快照", "人民币分"
    expected = ["measured", record, "当前应核对的账载额", "?book", unit]
    recorded = ["measured", record, "当前应核对的凭证额", "?voucher", unit]
    equal = ["eq", "?book", "?voucher"]
    when = _exists("?book", expected, _exists("?voucher", recorded, ["not", equal]))
    counter = _exists("?book", expected, _exists("?voucher", recorded, equal))
    phase, check = "本次差额后的下一轮排查", "此次手续费核对"
    rank, rank_unit = f"{phase}的实际开始顺位", "顺位"
    fee_rank = ["measured", check, rank, 1, rank_unit]
    pieces = [
        ["happens", check], ["instance_of", check, "oewn-00654571-v"],
        ["agent_of", "本次受话执行者", check], ["patient_of", "该快照的双方手续费明细", check],
        ["has_goal", check, "确认该快照手续费明细是否相符"], ["has_step", phase, check],
    ]
    goal = ["and", *pieces, fee_rank]
    later = ["and", ["happens", check], ["has_step", phase, check],
             _exists("?position", ["measured", check, rank, "?position", rank_unit], ["gt", "?position", 1])]
    another_first = _exists("?action", ["has_step", phase, "?action"],
                            ["and", ["not", ["eq", "?action", check]], ["happens", "?action"],
                             ["measured", "?action", rank, 1, rank_unit]])
    book, difference, same = ([*atom[:3], value, unit] for atom, value in
                              ((expected, 140), (recorded, 139), (recorded, 140)))
    second = [*fee_rank[:3], 2, rank_unit]
    other = [["has_step", phase, "另一项检查"], ["happens", "另一项检查"],
             ["measured", "另一项检查", rank, 1, rank_unit]]
    earlier_phase = ["has_step", "上一轮排查", check]
    old_rank = "上一轮排查的实际开始顺位"
    worlds = {
        "same-snapshot-fee-first": ([book, difference, *pieces, fee_rank], "true", "true"),
        "equal-amounts": ([book, same], "false", "unknown"),
        "conflicting-voucher-records": ([book, same, difference], "both", "unknown"),
        "only-one-reading": ([book], "unknown", "unknown"),
        "different-currency": ([book, [*difference[:-1], "美元分"]], "unknown", "unknown"),
        "different-snapshot": ([book, [difference[0], "另一快照", *difference[2:]]], "unknown", "unknown"),
        "planned-first-no-observed-action": (
            [book, difference, *pieces[1:], ["scheduled_for", check, 500], ["estimated", *fee_rank[1:]]],
            "true", "unknown"),
        "actual-fee-check-is-second": ([book, difference, *pieces, second], "true", "false"),
        "same-check-has-both-ranks": ([book, difference, *pieces, fee_rank, second], "true", "both"),
        "two-actual-steps-claim-first": ([book, difference, *pieces, fee_rank, *other], "true", "both"),
        "later-rank-without-current-step-binding": ([book, difference, *pieces[:-1], second], "true", "unknown"),
        "unrelated-phase-has-first-step": (
            [book, difference, *pieces, fee_rank, ["has_step", "另一次排查", other[0][-1]], *other[1:]], "true", "true"),
        "same-action-first-only-in-another-phase": (
            [book, difference, *pieces, earlier_phase, ["measured", check, old_rank, 1, rank_unit]], "true", "unknown"),
        "same-action-second-in-another-phase": (
            [book, difference, *pieces, fee_rank, earlier_phase, ["measured", check, old_rank, 2, rank_unit]], "true", "true"),
    }
    return _review(corpus["04-04"], "如果金额对不上，就先核对手续费。", when, goal, worlds,
                   {"snapshot": record, "currency": unit, "phase": phase, "check": check,
                    "order": "the one actual first position in the specified investigation, not planning rank",
                    "rank_property": rank},
                   receive, counter=counter, goal_counter=["or", later, another_first])


def reviewed_scoped_conditions(corpus: dict, receive: Callable) -> list[dict]:
    return [_frontdesk(corpus, receive), _fees(corpus, receive)]
