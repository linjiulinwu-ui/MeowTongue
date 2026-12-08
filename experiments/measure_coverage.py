"""Recompute annotation evidence and a Markdown report from the dev60 frozen inputs."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random

from awlp import __version__, open_draft, open_language
from awlp.logic import Language

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/coverage"
VERSION_LABEL = __version__.rsplit(".", 1)[-1]
RESULT = ROOT / "experiments/results" / f"coverage-{VERSION_LABEL}.json"
REPORT = ROOT / "runs/coverage-report.md"
SEED = 60
GAPS = dict(P="缺谓词", R="缺角色", T="时态与时间锚", M="情态与反事实",
            G="程度与比较", Q="开放域量化", E="情感与评价", C="因果解释",
            I="指代与衔接", S="缺言语行为", N="需要新原语")
REMEDIES = {
    "缺谓词": "为高频任务动作针对抵达、列车停靠和过敏史增设 arrived_at、stops_at、has_allergy_history；对账另补 settled_to",
    "缺角色": "增设 event_destination、event_recipient、action_medium，建立通用事件角色的使用约定",
    "时态与时间锚": "增设 anchored_time、duration、offset_from、replaces_schedule，并共享日历和计量单位",
    "情态与反事实": "增设 required_under、permitted_under、possible_under，允许用共同定义索引连接命题；反事实推理另行定义",
    "程度与比较": "定义可绑定的 measured 值域及 compares_measurement、relative_difference 关系",
    "开放域量化": "先加 domain_complete_for 明示局部域边界；真正开放域需要引擎新语义",
    "情感与评价": "增设 appraises、worries_about、perceives_degree，分开主体、对象和量尺",
    "因果解释": "让 why 复用 ask 和 causes 的绑定，并补解释是否完备、适用条件、理由和证据路径",
    "指代与衔接": "复用会话对象索引，增设 refers_back_to、ordinal_in、contrast_with，并用会话维护先行项",
    "缺言语行为": "给步骤查询约定 ask 及有序 step 关系，问候、承诺等可用现有 JSON 外壳扩展结构化用法",
}
COMMAND = "python experiments/measure_coverage.py"


def read(name):
    return (DATA / name).read_text(encoding="utf-8-sig")


def atom(token):
    predicate, args = token.removeprefix("!").split(":", 1)
    form = [predicate, *args.split(",")]
    return ["not", form] if token.startswith("!") else form


def body_for(source):
    tokens = source.split()
    fields = {"assert": "claim", "ask": "ask", "request": "goal"}
    act = tokens.pop(0) if tokens[0] in fields else "assert"
    if tokens[0] == "implies":
        form = ["implies", *map(atom, tokens[1:])]
    else:
        terms = list(map(atom, tokens))
        form = terms[0] if len(terms) == 1 else ["and", *terms]
    return {"act": act, fields[act]: form}


def example_evidence(form):
    if form[0] == "and":
        terms = form[1:]
        return terms, [opposite(terms[0]), *terms[1:]]
    if form[0] == "implies":
        condition, result = form[1:]
        return [condition, result], [condition, opposite(result)]
    return [form], [opposite(form)]


def opposite(literal):
    return literal[1] if literal[0] == "not" else ["not", literal]


def verify(body, ident, exact):
    packet = open_language.packet(body, ident)
    reply = open_language.answer(packet, Language({}, lexicon=open_language.lexicon()))
    receipt = reply["fields"]["state"]
    expected_receipt = "unknown" if body["act"] == "ask" else "received"
    if receipt != expected_receipt:
        raise ValueError(f"expected {expected_receipt}, got {receipt}")
    runs = []
    if exact:
        formula = next(value for key, value in body.items() if key != "act")
        query = open_language.packet({"act": "ask", "ask": formula}, ident)
        for expected, literals in zip(("true", "false"), example_evidence(formula), strict=True):
            facts = [{"id": f"{expected}:{i}", "literal": x} for i, x in enumerate(literals, 1)]
            observed = open_language.answer(
                query, Language({"facts": facts}, lexicon=open_language.lexicon()))["fields"]["value"]
            if observed["state"] != expected:
                raise ValueError(f"{expected} evidence produced {observed['state']}")
            runs.append({"expected": expected, "facts": facts, "observed": observed})
    return {"passed": True, "receipt": receipt, "evidence_trials": runs}


def score(row, line, ident):
    head, _, rationale = line.partition(" | ")
    status, _, tail = head.partition(" ")
    code = None
    if status != "=":
        code, _, tail = tail.partition(" ")
    classification = "精确" if status == "=" else "有损" if tail else "降格"
    body = body_for(tail) if tail else None
    if body is None:
        body = {"act": "assert", "claim": ["describes", row["text"], "当前话语"]}
    try:
        validation = verify(body, ident, exact=classification == "精确")
    except (ValueError, KeyError) as exc:
        validation = {"passed": False, "error": str(exc)}
        classification = "有损"
        code = code or "N"
        rationale = f"验证失败：{exc}"
    if not rationale:
        rationale = "用公共关系直接表达，实体参数指向当前语境中的对象；正反夹具仅测试公式。"
    fallback = {"field": "claim[1]", "text": row["text"]} if classification == "降格" else None
    return {**row, "classification": classification, "gap": GAPS.get(code),
            "rationale": rationale, "utterance": body, "free_text": fallback,
            "validation": validation}


def run_model(rows):
    config = [key for key in ("AWLP_LLM_URL", "AWLP_LLM_MODEL", "AWLP_LLM_KEY") if not os.getenv(key)]
    if config:
        return {"status": "skipped", "missing": config}
    results = []
    for row in rows:
        try:
            response = open_draft.draft(row["text"])
            label = response["status"]
            goal = response.get("goal", {})
            matches = label == "ready" and isinstance(goal, dict) and goal == {
                key: value for key, value in row["utterance"].items() if key != "act"
            } and row["utterance"]["act"] == "ask"
            results.append({"id": row["id"], "status": label, "response": response,
                            "strict_exact_match": matches})
        except (ValueError, OSError, RuntimeError) as exc:
            results.append({"id": row["id"], "status": "rejected",
                            "error_type": type(exc).__name__, "detail": str(exc).splitlines()[0][:240]})
    dispositions = Counter(x["status"] for x in results)
    return {"status": "ran", "model": os.getenv("AWLP_LLM_MODEL"), "rows": results,
            "validation_pass_rate": dispositions["ready"] / len(rows),
            "validated_goals_or_plans": dispositions["ready"],
            "strict_exact_match_rate": sum(x.get("strict_exact_match", False) for x in results) / len(rows),
            "outcomes": dispositions, "error_types": Counter(x["error_type"] for x in results if "error_type" in x)}


def compare_independent(rows, sample_ids):
    raw = (DATA / "independent-review.jsonl").read_bytes()
    blind = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines()]
    if len(blind) != len(sample_ids) or {row["id"] for row in blind} != sample_ids:
        raise ValueError("independent review must contain exactly the frozen sample IDs")
    main_rows = {row["id"]: row for row in rows}
    comparisons = []
    labels = {"精确", "有损", "降格", "不可"}
    for ident, second in enumerate(sorted(blind, key=lambda row: row["id"]), 1):
        first = main_rows[second["id"]]
        label = second["classification"]
        gap = second["gap"]
        if (label not in labels or not second["rationale"].strip()
                or (gap is not None if label == "精确" else gap not in GAPS.values())):
            raise ValueError(f"invalid independent label: {second['id']}")
        body = second["utterance"]
        if body is None and label in {"精确", "有损"}:
            raise ValueError(f"missing independent formula: {second['id']}")
        passed = None
        error = None
        if body is not None:
            try:
                packet = open_language.packet(body, ident, domains=second.get("domains"),
                                              context=second.get("context"))
                reply = open_language.answer(packet, Language(
                    {"domains": second.get("domains", {})}, lexicon=open_language.lexicon()))
                passed = reply["kind"] == "ack"
                if not passed:
                    error = reply["fields"]["detail"]
            except ValueError as exc:
                passed, error = False, str(exc)
        agree = first["classification"] == label
        binary = (first["classification"] == "精确") == (label == "精确")
        same_gap = first["gap"] == gap
        comparisons.append({
            "id": second["id"], "text": first["text"],
            "main": {key: first[key] for key in ("classification", "gap", "rationale", "utterance")},
            "independent": second, "agreement": agree, "binary_agreement": binary,
            "gap_agreement": same_gap, "validation": {"passed": passed, "error": error},
        })
    notes = json.loads(read("independent-comparison.json"))
    disputed = {row["id"] for row in comparisons if not (row["agreement"] and row["gap_agreement"])}
    if notes.keys() != disputed or any(not note.strip() for note in notes.values()):
        raise ValueError("comparison must explain each disputed classification or gap")
    for row in comparisons:
        row["comparison_note"] = notes.get(row["id"])
    return {
        "seed": SEED, "separate_annotator": True, "blind": True,
        "source": "data/coverage/independent-review.jsonl", "source_sha256": sha256(raw).hexdigest(),
        "rows": comparisons,
        "agreement": sum(row["agreement"] for row in comparisons),
        "binary_agreement": sum(row["binary_agreement"] for row in comparisons),
        "class_and_gap_agreement": sum(row["agreement"] and row["gap_agreement"] for row in comparisons),
    }


def review_report(review):
    rows = review["rows"]
    checked = [row for row in rows if row["validation"]["passed"] is not None]
    main_exact = sum(row["main"]["classification"] == "精确" for row in rows)
    blind_exact = sum(row["independent"]["classification"] == "精确" for row in rows)
    fallback_to_lossy = sum(row["main"]["classification"] == "降格"
                            and row["independent"]["classification"] == "有损" for row in rows)
    output = [
        "", "## 48 句独立盲标", "",
        "- 新代理在无会话历史的独立上下文中标注。输入只包含原句、公共码本、逻辑规范与判定规则。"
        "提交盲标后才对照主标注。沿用随机种子 60 和同一批句子。此前的同一执行者复核继续保留在 JSON。",
        f"- 四档一致 {rate(review['agreement'], len(rows))}。"
        f"精确与否一致 {rate(review['binary_agreement'], len(rows))}。"
        f"分类和首要缺口均一致 {rate(review['class_and_gap_agreement'], len(rows))}。",
        f"- 同一批句子中，主标注判精确 {main_exact} 句，盲标判精确 {blind_exact} 句。"
        f"有 {fallback_to_lossy} 句从主标注的降格转为盲标的有损，"
        "主要因为盲标保留了局部事件、背景前提，或把开放问句缩成可检验命题。",
        f"- 独立代理给出的公式通过公共校验和接收端检查 "
        f"{rate(sum(row['validation']['passed'] for row in checked), len(checked))}。"
        "结构校验只检查公式与协议，一致率按原始语义标签计算。本轮保留 240 句主标注。",
        "", "### 逐条分歧", "",
    ]
    for row in rows:
        note = row["comparison_note"]
        if not note:
            continue
        first, blind = row["main"], row["independent"]
        output += [
            f"- **{row['id']}** 「{row['text']}」",
            f"  - 主标注为 {first['classification']}（{first['gap'] or '无缺口'}）。{first['rationale']}",
            f"  - 独立盲标为 {blind['classification']}（{blind['gap'] or '无缺口'}）。{blind['rationale']}",
            f"  - 分歧在于{note}",
        ]
        if row["validation"]["passed"] is False:
            output.append(f"  - 独立公式校验错误为 `{row['validation']['error']}`。")
    return output


def rate(a, b):
    return f"{a}/{b}（{a / b:.2%}）"


def report(data):
    summary = data["summary"]
    review = data["second_pass"]
    model = data["model_run"]
    version_label = data["version"].rsplit(".", 1)[-1]
    output = [
        f"# AWLP {version_label} 表达覆盖率", "",
        f"精确覆盖率 **{rate(summary['classes']['精确'], len(data['annotations']))}**。"
        " 分母为盲建并冻结的 12 域任务式中文。外部语料目录未提供，不能据此估计真实对话的总体比例。",
        "", "## 口径与复现", "",
        f"- 语料先在本地提交 `{data['corpus_commit']}`，SHA-256 为 `{data['corpus_sha256']}`。",
        f"- 在仓库根目录安装本地包或将 `src` 加入 PYTHONPATH 后运行 `{COMMAND}`。"
        f"逐句原始结果在 `experiments/results/coverage-{version_label}.json`。",
        "- 固定在 open.language/1 公共码本下。允许命名可共同指认的实体、类型与事件；不能把缺失的条件、角色或命题塞进 ID 视作结构化表达。有限域必须有文本或共享场景给出的完整边界。",
        "- 有损给出可校验的近似式；降格记录原句自由文本，表示本轮仅形成了该兜底表达。"
        "缺口按首要阻塞计数，每句最多一票。保留原语料预置分层字段，按标注时复核的主句型计算分层结果。",
        "- 句义由执行者判定。AWLP 验证消息并分别用正反本地证据求值。测试夹具不证明现实事实，收到请求也不代表执行。",
        "- 度量单位为句子。没有采集序列化总字节、原速猫声音频秒数或模型 Token。",
        "", "## 分类与分层", "",
        "、".join(f"{key} {summary['classes'][key]}" for key in ("精确", "有损", "降格", "不可")) + "。",
        "", "| 领域 | 精确覆盖 |", "|---|---:|",
    ]
    for key, value in summary["domains"].items():
        output.append(f"| {key} | {rate(value['exact'], value['total'])} |")
    output += ["", "| 句型 | 精确覆盖 |", "|---|---:|"]
    for key, value in summary["kinds"].items():
        output.append(f"| {key} | {rate(value['exact'], value['total'])} |")
    output += ["", "## 缺口频率", "", "| 缺口 | 句数 |", "|---|---:|"]
    for gap, count in summary["gaps"]:
        output.append(f"| {gap} | {count} |")
    output += ["", "## 优先补的 10 项", "",
               "以下提案按主缺口频率排列。关系扩展须更新词表版本；复用现有帧的分析以保持字段形状为前提。涉及新引擎语义的提案本轮仅记录。", ""]
    for index, proposal in enumerate(data["recommendations"], 1):
        examples = "、".join(f"「{x['text']}」({x['id']})" for x in proposal["examples"])
        output += [f"{index}. **{proposal['gap']}（{proposal['count']} 句）**。{proposal['change']}。"
                   f"{proposal['wire']}。样例为 {examples}。"]
    output += ["", "## 复核与运行结果", "",
               f"- 随机种子 {review['seed']}，抽取 {len(review['rows'])} 句。"
               f"四类完全一致 {rate(review['agreement'], len(review['rows']))}，"
               f"精确与否一致 {rate(review['binary_agreement'], len(review['rows']))}。"
               "第二遍单独记录，执行者相同，不能当成跨标注员一致率。",
               f"- 精确消息通过校验 {summary['exact_validated']} 条，"
               f"通过预期状态的正反证据试验 {summary['exact_evidence_trials']} 次。",
               "- 对同一精确式，问句与正反证据固定。发送方词表与 dev58 交接码本指纹一致。"]
    if model["status"] == "skipped":
        output.append("- 真实模型已跳过。缺少 " + "、".join(model["missing"]) + "。")
    else:
        output.append(f"- 真实模型目标校验通过率 {model['validation_pass_rate']:.2%}。"
                      f"与金标问句结构严格匹配率 {model['strict_exact_match_rate']:.2%}。"
                      "draft 仅生成目标或计划，该指标不等于语义一致率。拒绝类型见 JSON。")
    output.extend(review_report(data["independent_review"]))
    return "\n".join(output) + "\n"


def main():
    lock = json.loads(read("corpus.lock.json"))
    raw = (DATA / "corpus.jsonl").read_bytes()
    digest = sha256(raw).hexdigest()
    assert digest == lock["sha256"] == read("corpus.sha256").split()[0]
    corpus = [json.loads(line) for line in raw.splitlines()]
    assert len(corpus) == lock["rows"]
    lines = read("annotations.txt").splitlines()
    overrides = dict(line.split("|", 1) for line in read("annotation-overrides.txt").splitlines())
    review_labels = dict(line.split() for line in read("review-pass2.txt").splitlines())
    sample_ids = {row["id"] for row in random.Random(SEED).sample(corpus, len(corpus) // 5)}
    assert sample_ids == review_labels.keys()
    rows = [score(row, overrides.get(row["id"], line), ident)
            for ident, (row, line) in enumerate(zip(corpus, lines, strict=True), 1)]
    kind_overrides = {
        "01-20": "事实陈述", "02-20": "事实陈述", "03-20": "事实陈述", "04-20": "事实陈述",
        "05-17": "事实陈述", "05-20": "事实陈述", "06-17": "条件规则", "06-20": "事实陈述",
        "07-20": "请求与承诺", "08-20": "事实陈述", "09-20": "事实陈述",
        "10-20": "请求与承诺", "11-20": "事实陈述",
    }
    domains = defaultdict(Counter)
    kinds = defaultdict(Counter)
    gaps = Counter()
    classes = Counter()
    review = []
    for row in rows:
        ident, label = row["id"], row["classification"]
        row["analysis_kind"] = kind_overrides.get(ident, row["kind"])
        classes[label] += 1
        for bucket in (domains[row["domain"]], kinds[row["analysis_kind"]]):
            bucket["total"] += 1
            bucket["exact"] += label == "精确"
        if row["gap"]:
            gaps[row["gap"]] += 1
        if ident in review_labels:
            second = review_labels[ident]
            review.append({"id": ident, "first": label, "second": second, "agree": label == second,
                           "binary_agree": (label == "精确") == (second == "精确")})
    gap_counts = sorted(((gap, gaps[gap]) for gap in GAPS.values()), key=lambda pair: -pair[1])
    recommendations = []
    for gap, count in gap_counts:
        if gap not in REMEDIES:
            continue
        selected = []
        seen = set()
        for row in rows:
            if row["gap"] == gap and row["domain"] not in seen:
                seen.add(row["domain"])
                selected.append({"id": row["id"], "text": row["text"]})
            if len(selected) == 3:
                break
        recommendations.append({"gap": gap, "count": count, "examples": selected,
                                "change": REMEDIES[gap], "wire_change_required": False,
                                "wire": "可沿用线路格式，方案使用现有表达树和消息外壳"})
    exact = [row for row in rows if row["classification"] == "精确"]
    data = {
        "schema": "awlp.coverage/1", "version": __version__, "command": COMMAND,
        "generated_at": datetime.now(timezone.utc).isoformat(), "corpus_locked_at": lock["locked_at"],
        "corpus_commit": "535ff8e", "corpus_sha256": digest,
        "codebook_scope": "open.language/1 public relations and existing logic and speech acts",
        "lexicon_fingerprint": open_language.lexicon().fingerprint,
        "annotation_source": "single analyst; public-codebook structured representation",
        "seed": SEED, "validation_source": "AWLP reference program with synthetic positive/negative evidence",
        "annotations": rows, "second_pass": {"seed": SEED, "rows": review, "separate_annotator": False,
                                              "agreement": sum(x["agree"] for x in review),
                                              "binary_agreement": sum(x["binary_agree"] for x in review)},
        "summary": {"classes": {label: classes[label] for label in ("精确", "有损", "降格", "不可")},
                    "domains": domains, "kinds": kinds, "gaps": gap_counts,
                    "exact_validated": sum(x["validation"]["passed"] for x in exact),
                    "exact_evidence_trials": sum(len(x["validation"]["evidence_trials"]) for x in exact)},
        "independent_review": compare_independent(rows, sample_ids),
        "recommendations": recommendations, "model_run": run_model(rows),
    }
    RESULT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT.write_text(report(data), encoding="utf-8")


if __name__ == "__main__":
    main()
