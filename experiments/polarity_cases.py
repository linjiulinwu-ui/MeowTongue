"""Scoped negative statements and polar questions from the frozen benchmark."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    text: str
    scope: str
    anchors: tuple[list, ...]
    target: list
    confusable: list
    negative: bool = False


READINGS = {
    "02-02": Reading("这趟车不停南站。", "按指定班次、日期和当前有效停站表。",
                     (["valid_for", "该班次正式停站表", "这个日期的所指班次"],),
                     ["has_step", "该班次正式停站表", "在南站实际安排停靠"],
                     ["has_step", "旧班次停站表", "在南站实际安排停靠"], True),
    "03-02": Reading("我没有药物过敏史。", "查说话者已核验的用药过敏既往史。范围相同且有明确否定记录时才能支持。",
                     (["describes", "当前核实的既往史", "发话者的用药过敏历史"],),
                     ["listed_in", "已核定的任一药物过敏经历", "当前核实的既往史"],
                     ["listed_in", "已核定的食品过敏经历", "当前核实的既往史"], True),
    "04-02": Reading("这笔款没有到账。", "款项编号和指定实收账户均已确定。",
                     (["describes", "本次对账任务", "这笔款向该指定收款账户的实际入账"],),
                     ["received", "指定收款账户", "所指转账款项"],
                     ["received", "另一收款账户", "所指转账款项"], True),
    "06-02": Reading("空白对照没有变色。", "在指定对照、同一测量时段与初始颜色基准上，核对是否有任何颜色变化。",
                     (["describes", "本次比色监测", "该空白对照相对初始颜色的变化"],),
                     ["happens", "所指对照在本次监测中的颜色改变"],
                     ["happens", "同批处理组在本次监测中的颜色改变"], True),
    "07-02": Reading("锅里没有水。", "定位到所指锅具和当前时段，核对可作为内容物的液态水。",
                     (["describes", "当前锅内检查记录", "本次所指锅的液态水内容物"],),
                     ["contains", "这口锅", "作为内容物的液态水"],
                     ["contains", "测量水的另一口锅", "作为内容物的液态水"], True),
    "08-02": Reading("今天没有布置作业。", "本地日期、班级和发话前核对时段已确认。",
                     (["describes", "班级本地今日的登记核对", "今日截至发话的作业布置"],),
                     ["happens", "该班本地今日截至发话布置作业"],
                     ["scheduled_for", "该班预定的下次作业布置", "另一个日期"], True),
    "10-02": Reading("昨天没有下雨。", "该地点的昨日从当地零点到午夜，依据实际天气观测。",
                     (["describes", "昨日同地点的已核实天气记录", "指定地点昨日实况"],),
                     ["weather_at", "约定地点在当地昨日发生降雨", "双方所指地点"],
                     ["estimated", "昨日预测公告", "昨日降水量", 0, "毫米"], True),
    "12-02": Reading("阿明没有养狗。", "查阿明当前实际饲养的状态，所有权和昔日饲养另查。",
                     (["describes", "当前饲养核对", "阿明实际持续饲养犬只的情况"],),
                     ["instance_of", "阿明当前实际饲养状态", "存在实际饲养犬只的关系"],
                     ["owns", "阿明", "某只由别人饲养的狗"], True),
    "01-10": Reading("门锁了吗？", "核对指定的门及同一次检查，锁舌闭锁和门扇合上分开。",
                     (["describes", "当次门锁实测", "双方所指门锁的状态"],),
                     ["instance_of", "所指门的当次状态", "已经闭锁"],
                     ["closed", "双方所指门"],),
    "02-10": Reading("这班车直达机场吗？", "当前该班次从约定站点到机场无需换乘，途中可以停站。",
                     (["valid_for", "当前行驶方案", "这个日期的所指班次"],),
                     ["satisfies", "当前行驶方案", "从约定登车点到机场无需换车"],
                     ["reachable", "约定登车点", "机场"]),
    "03-10": Reading("这次需要空腹吗？", "只核对所指预约对应的已确认流程。",
                     (["valid_for", "本次正式准备事项", "双方所指预约"],),
                     ["depends_on", "本次正式准备事项", "遵照流程要求保持空腹"],
                     ["depends_on", "上一次的准备事项", "遵照流程要求保持空腹"]),
    "04-10": Reading("这笔付款含税吗？", "核对指定付款的正式金额构成。",
                     (["describes", "这笔付款的金额分解", "已指认的付款"],),
                     ["listed_in", "所指交易的税额列入已付款项", "这笔付款的金额分解"],
                     ["listed_in", "相关货品有适用税率", "所指货品的税务说明"]),
    "05-10": Reading("缓存服务在线吗？", "指定实例、当前检查时点，按能对本次检查给出有效响应判断。",
                     (["describes", "当前缓存健康检查", "所指缓存实例的运行状态"],),
                     ["test_passed", "所指缓存实例", "当前时点响应检查"],
                     ["powered", "缓存主机"]),
    "07-10": Reading("米饭煮熟了吗？", "指定一锅米饭和本次烹煮，按约定熟度检查。",
                     (["describes", "当前米饭熟度检查", "所指这锅米饭"],),
                     ["test_passed", "所指这锅米饭", "当前米饭熟度检查"],
                     ["completed", "这台电饭锅的加热计时"]),
    "09-10": Reading("这项授权可以转让吗？", "只核对所指授权和当前适用规则下所指授权人的转让资格。",
                     (["valid_for", "本事项的现行授权规则", "所指授权"],),
                     ["authorized", "原获授权的人", "转让", "所指授权"],
                     ["authorized", "原获授权的人", "使用", "所指授权"]),
    "10-10": Reading("今天夜里会下雨吗？", "依当前采用的指定地点夜间预报回答，保留预测的不确定性。",
                     (["valid_for", "当前采用的夜间预报", "所指地点本地今夜"],),
                     ["describes", "当前采用的夜间预报", "指定地点本地今夜预计出现降雨"],
                     ["weather_at", "发话时实际降雨", "指定地点"]),
    "11-10": Reading("窗户关好了吗？", "所指窗扇已正确回到窗框闭合位置，查同一窗的最新检查。",
                     (["describes", "本次关窗检查", "所指窗扇与其窗框"],),
                     ["test_passed", "该窗扇", "本次已正确闭合检查"],
                     ["happens", "有人曾做出关窗动作"]),
    "12-10": Reading("那家咖啡店换老板了吗？", "同一店铺和登记期，核对所指所有权更替是否实际发生。",
                     (["describes", "该店本期正式所有权记录", "这家咖啡店"],),
                     ["listed_in", "确认发生该咖啡店所有权转移", "该店本期正式所有权记录"],
                     ["listed_in", "更换值班店长", "该店本期人事记录"]),
}


def trial_case(source: dict, text: str, body: dict, question: dict, domains: dict,
               worlds: dict, evidence: str, receive: Callable) -> dict:
    if source["text"] != text:
        raise ValueError(f"frozen reading changed: {source['id']}")
    trials = {}
    for name, (literals, expected) in worlds.items():
        facts = [{"id": f"evidence:{index}", "literal": atom} for index, atom in enumerate(literals, 1)]
        reply = receive(question, facts, domains)
        if reply["state"] != expected or reply["value"]["state"] != expected:
            raise ValueError(f"{source['id']}/{name}: expected {expected}, received {reply['state']}")
        trials[name] = {"facts": facts, "expected": expected, "reply": reply}
    return {"id": source["id"], "text": text, "statement": body, "question": question, "domains": domains,
            "agreement": evidence, "trials": trials}


def _closed_absence(source: dict, text: str, scope: str, members: list[str], record: str, atom: list,
                    other_scope: list, receive: Callable) -> dict:
    complete = ["completed", record]
    no_item = ["forall", {"?item": "closed_roster"}, ["not", atom]]
    formula = ["and", complete, no_item]
    left, right = [[part if part != "?item" else member for part in atom] for member in members]
    absent = [["not", left], ["not", right]]
    worlds = {"all-reviewed-absent": ([complete, *absent], "true"),
              "verified-witness": ([complete, left, absent[1]], "false"),
              "conflicting-entry": ([complete, *absent, left], "both"),
              "roster-not-verified": (absent, "unknown"),
              "one-entry-unreviewed": ([complete, absent[0]], "unknown"),
              "another-scope": ([other_scope], "unknown"), "no-record": ([], "unknown")}
    return trial_case(source, text, {"act": "assert", "claim": formula}, {"act": "ask", "ask": formula},
                      {"closed_roster": members}, worlds, scope, receive)


def reviewed_polarity(corpus: dict, receive: Callable) -> list[dict]:
    rows = []
    for ident, case in READINGS.items():
        target = case.target
        opposite = ["not", target]
        asked, refuted = (opposite, target) if case.negative else (target, opposite)
        anchors = list(case.anchors)
        formula = ["and", *anchors, asked]
        question = {"act": "ask", "ask": formula}
        body = {"act": "assert", "claim": formula} if case.negative else question
        worlds = {"supported": ([*anchors, asked], "true"), "explicitly-opposed": ([*anchors, refuted], "false"),
                  "contradictory": ([*anchors, asked, refuted], "both"), "no-record": ([], "unknown"),
                  "no-relevant-entry": (anchors, "unknown"), "unsupported-scope": ([asked], "unknown"),
                  "nearby-but-different": ([*anchors, case.confusable], "unknown")}
        rows.append(trial_case(corpus[ident], case.text, body, question, {}, worlds, case.scope, receive))
    rows.append(_closed_absence(corpus["01-02"], "访客没有门禁卡。",
                 "本次入口承认的候选门禁卡完整核对后，可确认该访客都未持有。",
                 ["本入口有效卡甲", "本入口有效卡乙"], "本访客当前所需门禁卡的完整盘点",
                 ["holds", "本次所指访客", "?item"], ["completed", "另一名访客门禁卡盘点"], receive))
    rows.append(_closed_absence(corpus["09-02"], "本合同没有自动续期条款。",
                 "同一签发版本及完整条款表，草案或其他合同的检索结果不作为证明。",
                 ["本合同候选条款甲", "本合同候选条款乙"], "本合同生效版本的完整自动续期条款核对",
                 ["instance_of", "?item", "本合同生效版本的自动续期条款"], ["completed", "废弃旧稿的条款核对"], receive))
    return rows
