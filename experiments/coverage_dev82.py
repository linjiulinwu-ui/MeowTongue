"""Verify scoped requests using an actual observation, same-event effects and local evidence."""

from collections.abc import Callable

from experiments.coverage_dev80 import _exists as witness, _review

CASES = ("05-04", "08-04", "11-04")


def _observed_order(trigger: str, response: str, operator: str) -> list:
    return witness("?trigger_time", ["occurs_at", trigger, "?trigger_time"],
                   witness("?begin", ["starts_at", response, "?begin"], [operator, "?begin", "?trigger_time"]))


def _disk(corpus: dict, receive: Callable) -> dict:
    disk, log, logger = "所指存储卷", "本次所指写入日志", "本次运行的该日志写入流程"
    reading, period, stop = "此轮所指存储卷监测结果", "本轮写入监测时段", "本次停止向所指日志写入"
    remaining, unit = "该卷实际空余数量", "字节"
    def current(formula: list) -> list:
        return witness("?reading", ["describes", "?reading", disk],
                       ["and", ["valid_for", "?reading", period], formula])

    measured_zero = ["measured", "?reading", remaining, 0, unit]
    when = current(measured_zero)
    counter = current(witness("?space", ["measured", "?reading", remaining, "?space", unit], ["gt", "?space", 0]))
    monitored = [["describes", reading, disk], ["valid_for", reading, period]]
    empty = ["measured", reading, remaining, 0, unit]
    full = [*monitored, empty]
    effects = ["changes_state", stop, logger, "正在向所指日志写入", "停止向该日志写入"]
    graph = [["located", log, disk], ["writes_to", logger, log], ["happens", stop],
             ["instance_of", stop, "oewn-00353480-v"], ["agent_of", "本次受话执行方", stop],
             ["patient_of", logger, stop], effects]
    selected = "本次满盘停止的判定所采用的读数"

    def response_order(operator: str) -> list:
        return current(["and", measured_zero, ["identifies", selected, "?reading"],
                        witness("?sample", ["result_of", "?reading", "?sample"],
                                ["and", ["happens", "?sample"], _observed_order("?sample", stop, operator)])])

    goal = ["and", *graph, response_order("ge")]
    early = ["and", *graph, response_order("lt")]
    sample = "取得此轮空余读数的实际采集"
    adopted = ["identifies", selected, reading]
    provenance = [adopted, ["result_of", reading, sample], ["happens", sample], ["occurs_at", sample, 120]]
    base = [*full, *graph, *provenance]
    later = [["describes", "后续记录", disk], ["valid_for", "后续记录", period],
             ["measured", "后续记录", remaining, 0, unit], ["result_of", "后续记录", "后续采样"],
             ["happens", "后续采样"], ["occurs_at", "后续采样", 140]]
    worlds = {
        "same-disk-currently-full-and-same-logging-run-stops": ([*base, ["starts_at", stop, 130]], "true", "true"),
        "stop-before-this-full-observation": ([*base, ["starts_at", stop, 110]], "true", "false"),
        "stop-time-is-in-conflict": ([*base, ["starts_at", stop, 110], ["starts_at", stop, 130]], "true", "both"),
        "only-the-record-write-time-is-known": ([*base[:-1], ["recorded_at", reading, 120], ["starts_at", stop, 130]],
                                                "true", "unknown"),
        "a-later-sample-is-not-a-second-adopted-trigger": ([*base, *later, ["starts_at", stop, 130]], "true", "true"),
        "full-volume-but-adopted-reading-is-unknown": (
            [*[atom for atom in base if atom != adopted], *later, ["starts_at", stop, 130]], "true", "unknown"),
        "other-disk-full": ([["describes", reading, "另一磁盘"], monitored[1], empty], "unknown", "unknown"),
        "same-disk-old-full-record": ([monitored[0], ["not", monitored[1]], empty], "unknown", "unknown"),
        "one-byte-is-still-free": ([*monitored, [*empty[:3], 1, unit]], "false", "unknown"),
        "free-space-conflict": ([*full, [*empty[:3], 1, unit]], "both", "unknown"),
        "independent-current-readings-disagree": ([*full, ["describes", "复验记录", disk],
            ["valid_for", "复验记录", period], ["measured", "复验记录", remaining, 1, unit]], "both", "unknown"),
        "zero-without-current-qualification-for-that-reading": ([
            ["describes", reading, disk], ["valid_for", "另一监测记录", period], empty], "unknown", "unknown"),
        "estimated-zero-space": ([*monitored, ["estimated", *empty[1:]]], "unknown", "unknown"),
        "quota-exhausted-with-space-on-disk": ([*monitored,
            [*empty[:3], 2000, unit], ["measured", reading, "受话执行方的日志配额剩余", 0, unit]], "false", "unknown"),
        "other-process-stops-writing-other-log": ([*full, graph[0], graph[1], graph[2],
            graph[3], graph[4], ["patient_of", "另一个写入流程", stop],
            ["changes_state", stop, "另一个写入流程", "写入其他文件", "结束"]], "true", "unknown"),
        "one-write-failed-but-run-is-not-stopped": ([*full, graph[0], graph[1],
            ["failed_with", logger, "一次写入空间不足"], ["not", effects]], "true", "false"),
        "whole-logger-stop-is-only-scheduled": ([*full, graph[0], graph[1],
            ["scheduled_for", stop, 184]], "true", "unknown"),
    }
    return _review(corpus["05-04"], "如果磁盘占满，就停止写入日志。", when, goal, worlds, {
        "scope": "指定日志在所指存储卷中，同一当前观察和同一写入工作",
        "threshold": "当前实际可用存储空间为零字节，非估算或租户配额；当个别写入大小失败仍有空间时，此读法未触发",
        "goal": "检测到所指卷写满后开始终止对同一日志的写入，并产生实际停止状态",
        "ordering": "按此次停写实际采纳的读数核对采样时间，同轮后续复测或读数入库时间不能替代它",
        "operand": "若部署把可写分区或特定命名卷当作磁盘，由共享存储定义指定",
    }, receive, counter=counter, goal_counter=early)

def _exam(corpus: dict, receive: Callable) -> dict:
    paper, inspected, window = "本次所指原试卷", "本次检查使用的同份试卷状态版本", "此次交卷核对"
    student, reviewer = "这份试卷的原提交学生", "要求交回的受话执行者"
    handback, target_sign = "本次退还原试卷", "由原提交学生在该原试卷补上所缺署名"
    target_sign_outcome = "原提交学生重新收到同一份原试卷"
    lacks = ["not", ["signed_by", inspected, student]]
    when = ["and", ["version_of", inspected, paper], ["valid_for", inspected, window], lacks]
    complete_return = ["result_of", target_sign_outcome, handback]
    sign_purpose = ["has_goal", handback, target_sign]
    handover = [["happens", handback], ["instance_of", handback, "oewn-02315462-v"],
                ["agent_of", reviewer, handback], ["patient_of", paper, handback],
                ["deliver", reviewer, paper, student], ["received", student, paper],
                complete_return, sign_purpose, ["instance_of", target_sign, "oewn-00998530-v"],
                ["assigned_to", target_sign, student], ["patient_of", paper, target_sign]]
    inspection = "实际核对该原试卷签名状态"
    inspected_here = [["happens", inspection], ["result_of", inspected, inspection]]
    qualified = [*handover, *when[1:-1], *inspected_here]
    goal = ["and", *qualified, _observed_order(inspection, handback, "ge")]
    early = ["and", *qualified, _observed_order(inspection, handback, "lt")]
    timing = [*inspected_here, ["occurs_at", inspection, 120], ["starts_at", handback, 120]]
    returned = [*when[1:], *handover, *timing]
    worlds = {
        "current-unfilled-signature-and-return-for-signing": (returned, "true", "true"),
        "return-before-the-check": ([*returned[:-1], ["starts_at", handback, 110]], "true", "false"),
        "return-time-is-in-conflict": ([*returned, ["starts_at", handback, 110]], "true", "both"),
        "time-belongs-to-another-check": ([*returned[:-2], ["occurs_at", "另一试卷签名检查", 120], timing[-1]],
                                          "true", "unknown"),
        "unsigned-is-not-inferred-from-a-missing-record": (when[1:3], "unknown", "unknown"),
        "another-copy-unsigned": ([["version_of", inspected, "另一份试卷"], *when[2:]], "unknown", "unknown"),
        "later-version-signed-by-the-same-student": ([*when[1:], ["version_of", "后来版本", paper],
            ["signed_by", "后来版本", student]], "true", "unknown"),
        "only-the-teacher-has-signed": ([*when[1:], ["signed_by", inspected, "老师"]], "true", "unknown"),
        "student-already-signed-the-current-version": ([*when[1:3], lacks[1]], "false", "unknown"),
        "conflicting-signature-records": ([*when[1:], lacks[1]], "both", "unknown"),
        "student-did-not-sign-yet-after-the-return": ([*returned,
                                                      ["not", ["happens", target_sign]]], "true", "true"),
        "return-is-for-a-different-purpose": ([*when[1:], *handover[:7], ["has_goal", handback, "要求改错"],
                                                *handover[8:], *timing], "true", "unknown"),
        "returns-to-the-wrong-student": ([*when[1:], *handover[:4], ["deliver", reviewer, paper, "另一学生"],
                                          ["received", "另一学生", paper], *handover[6:], *timing], "true", "unknown"),
        "later-unrelated-handover-produces-receipt": ([
            *[atom for atom in returned if atom != complete_return],
            ["result_of", target_sign_outcome, "稍后另一次有人交回"]], "true", "unknown"),
        "same-student-signs-a-different-paper": ([*when[1:], *handover[:-1],
                                                ["patient_of", "别的试卷", target_sign], *timing], "true", "unknown"),
    }
    return _review(corpus["08-04"], "如果试卷未签名，就交回学生补签。", when, goal, worlds, {
        "scope": "按核对要求，以同一试卷的当前签名快照观察原提交学生签名是否缺少",
        "purpose": "把同一原试卷实际交回其原提交学生，以请其在该试卷上补签为行动目的",
        "completion": "学生已实际补签不构成退还动作的完成前提；若还要追踪实际补签，另问目标签署事件",
        "ordering": "交回不得早于取得当前签名快照的检查，时间证据须从同一份快照追到采集事件",
        "not_signed": "要求明确反证；案例选定为原学生的应签项。老师或另一名学生所签不能替换该项",
    }, receive, goal_counter=early)

def _leak(corpus: dict, receive: Callable) -> dict:
    inner, seam, water = "题中原垃圾袋", "该原垃圾袋的失密袋壁或封口", "这次漏出的那一部分水"
    leakage, sleeve, actor = "本次原垃圾袋向外漏水", "本次给原垃圾袋套外袋", "所指受话执行方"
    when = ["and", ["happens", leakage], ["instance_of", leakage, "真实漏水事件"],
            ["part_of", seam, inner], ["located", leakage, seam], ["patient_of", water, leakage],
            ["changes_state", leakage, water, "位于该原袋内部", "经此失密处流到该原袋外侧"]]
    amt = ["measured", sleeve, "此次对原袋增加的外袋数", 1, "个"]
    result_type = "原垃圾袋被指定新增外袋套住的状态"
    nesting = ["contains", "?outer", inner]

    def same_result(formula: list) -> list:
        return witness("?result", ["result_of", "?result", sleeve],
                       ["and", ["instance_of", "?result", result_type], ["describes", "?result", inner],
                        witness("?outer", ["instrument_of", "?outer", sleeve],
                                ["and", ["instance_of", "?outer", "oewn-02776042-n"],
                                 ["not", ["eq", "?outer", inner]], ["describes", "?result", "?outer"], formula])])

    core = [["happens", sleeve], ["instance_of", sleeve, "对原袋套外袋动作"], ["agent_of", actor, sleeve],
            ["patient_of", inner, sleeve]]
    qualifying_action = [*core, amt, same_result(nesting)]
    goal = ["and", *qualifying_action, ["happens", leakage], _observed_order(leakage, sleeve, "ge")]
    early = ["and", *qualifying_action, ["happens", leakage], _observed_order(leakage, sleeve, "lt")]
    nesting_counter = ["and", *core, amt, same_result(["not", nesting])]
    count_conflict = ["and", core[0], core[-1],
        witness("?number", [*amt[:3], "?number", amt[-1]], ["not", ["eq", "?number", 1]])]
    outer, result = "选中的实物外袋", "本次原袋与所选外袋实际套叠状态"
    outcome = [["result_of", result, sleeve], ["instance_of", result, result_type],
               ["describes", result, inner], ["instrument_of", outer, sleeve],
               ["instance_of", outer, "oewn-02776042-n"], ["describes", result, outer],
               ["contains", outer, inner]]
    ordered = [["occurs_at", leakage, 120], ["starts_at", sleeve, 130]]
    actual = [*when[1:], *core, amt, *outcome, *ordered]
    worlds = {
        "real-leak-and-one-new-outer-bag": (actual, "true", "true"),
        "outer-bag-was-added-before-the-leak": ([*actual[:-1], ["starts_at", sleeve, 110]], "true", "false"),
        "start-time-is-in-conflict": ([*actual, ["starts_at", sleeve, 110]], "true", "both"),
        "time-of-adjacent-bag-leak": ([*actual[:-2], ["occurs_at", "邻袋的实际漏水", 120], ordered[-1]],
                                      "true", "unknown"),
        "already-leaked-out-and-bag-is-now-empty": ([*when[1:], ["not", ["contains", inner, water]]],
                                                  "true", "unknown"),
        "oil-leaks-but-the-water-has-not-crossed": ([*when[1:-1],
            ["changes_state", leakage, "原袋里的油", "位于该原袋内部", "经此失密处流到该原袋外侧"]],
            "unknown", "unknown"),
        "outer-surface-only-wet": ([["wet", inner], ["contains", inner, water]], "unknown", "unknown"),
        "another-bag-leaks": ([*when[1:3], ["part_of", seam, "另一垃圾袋"], *when[4:]], "unknown", "unknown"),
        "water-intentionally-poured-out": ([when[1], ["instance_of", leakage, "主动倾倒事件"], *when[3:]], "unknown", "unknown"),
        "planned-bag-fix-only": ([*when[1:], ["scheduled_for", sleeve, 42]], "true", "unknown"),
        "discards-original-and-rebags-the-contents": ([*when[1:], *core, amt, *outcome[:-1], *ordered,
            ["contains", outer, "移出的原有垃圾"], ["not", outcome[-1]]], "true", "false"),
        "same-outer-bag-nesting-is-reported-and-denied": ([*actual, ["not", outcome[-1]]], "true", "both"),
        "only-another-outer-bags-nesting-is-denied": ([*actual, ["not", ["contains", "邻袋", inner]]],
                                                     "true", "true"),
        "extra-bag-placed-nearby": ([*when[1:], *core, amt, *outcome[:-1], *ordered, ["near", outer, inner]], "true", "unknown"),
        "another-event-produces-nesting": ([*when[1:], *core, amt, *outcome[1:], *ordered,
            ["result_of", result, "他人后来套袋"]], "true", "unknown"),
        "this-operation-uses-two-outer-bags": ([*when[1:], *core, [*amt[:3], 2, amt[-1]], *outcome, *ordered],
                                               "true", "false"),
        "reports-of-added-bag-count-conflict": ([*actual, [*amt[:3], 2, amt[-1]]], "true", "both"),
    }
    return _review(corpus["11-04"], "如果垃圾袋漏水，就再套一个袋子。", when, goal, worlds, {
        "scope": "原袋的袋壁或封口向外失密，水须为原袋内装水；其它袋漏水、外表湿、主动倒出不是这条规则的条件",
        "goal": "保留原垃圾袋作为里层，给它新增恰好一个外袋；新增外袋不是预指，按本次实际套袋事件找见证",
        "count": "数量按本次新增外袋计，来源要给实际新增层数。只看到一个外袋见证不足以排除同时新增两层",
        "ordering": "同一套袋动作的实际开始不能早于所指漏水事件，预先存在的外袋不证明履约",
    }, receive, goal_counter=["or", early, count_conflict, nesting_counter])


def reviewed_event_conditions(corpus: dict, receive: Callable) -> list[dict]:
    return [_disk(corpus, receive), _exam(corpus, receive), _leak(corpus, receive)]
