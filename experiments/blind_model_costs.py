"""Replay one verified conversation in three representations without new model calls."""
from collections.abc import Iterator
import json
from typing import Any

from awlp import codec, speech
from awlp.chat_compact import SHARED_PROTOCOL, Vocabulary
from awlp.chat_definitions import Definitions
from awlp.logic import QUANTIFIERS
from awlp.meow_compact import COMPACT_PROFILES, RATE, compact_pcm

_PCM_BYTES_PER_SECOND = 2 * RATE  # mono PCM16
# Leave room in the existing frame for the text envelope even for four-byte UTF-8 characters.
_TEXT_CHUNK = (codec.LIMIT - 256) // 4
_FRAME_NAMES = {"hello": "协商会话", "ack": "回应", "request": "发言", "close": "结束会话"}
_FIELDS = {
    "context": "所回应的消息", "sender": "会话协议", "versions": "支持的版本", "action": "发言协议",
    "state": "状态", "value": "内容", "ask": "要核实的命题", "claim": "命题", "goal": "目标", "when": "条件",
    "bind": "变量范围", "with": "前提", "define": "约定新词", "name": "名字", "params": "参数",
    "body": "含义", "gloss": "解释", "detail": "说明", "source": "来源", "need": "待核实的事实",
    "support": "支持证据", "refute": "反驳证据", "rows": "查询结果", "definition_digest": "词义校验值",
    "x-awlp-chat-catalog": "已约定词义的校验值", "x-awlp-chat-version": "会话版本",
}
_ACT_NAMES = {
    "ask": "请回答", "assert": "我认为", "report": "我报告", "challenge": "我质疑", "correct": "我更正",
    "clarify": "请澄清", "define": "我们约定一个词义", "propose": "我建议", "request": "请执行",
}
_STATES = {
    "true": "有支持证据", "false": "有反驳证据", "unknown": "缺少证据", "both": "支持和反驳证据并存",
    "ready": "已就绪", "closed": "已结束", "received": "已收到", "definition-checked": "已核对词义",
}
_CONNECTIVES = {"and": "，且", "or": "，或"}
_QUANTITY = {"forall": "每个", "exists": "至少一个", "count.atleast": "至少",
             "count.atmost": "至多", "count.exactly": "恰好"}
_OPERATORS = {"eq": "等于", "lt": "小于", "le": "不大于", "gt": "大于", "ge": "不小于",
              "add": "加", "sub": "减", "mul": "乘"}
_FORMULA_FIELDS = {"ask", "body", "claim", "goal", "when"}


def _formula(form: list) -> str:
    predicate, *args = form
    if predicate in _CONNECTIVES:
        if not args:
            return "恒真" if predicate == "and" else "恒假"
        return "（" + _CONNECTIVES[predicate].join(map(_formula, args)) + "）"
    if predicate == "not":
        return "并非（" + _formula(args[0]) + "）"
    if predicate == "implies":
        return "（若" + _formula(args[0]) + "，则" + _formula(args[1]) + "）"
    if predicate == "iff":
        return "（" + _formula(args[0]) + "当且仅当" + _formula(args[1]) + "）"
    if predicate in QUANTIFIERS:
        *count, bounds, body = args
        quantity = _QUANTITY[predicate] + (str(count[0]) + "个" if count else "")
        return f"（{quantity}满足范围「{_describe(bounds)}」的取值使命题「{_formula(body)}」成立）"
    operands = [_formula(item) if isinstance(item, list) else _describe(item) for item in args]
    if predicate in _OPERATORS:
        return "（" + _OPERATORS[predicate].join(operands) + "）"
    return f"{_describe(predicate)}对（{'、'.join(operands)}）成立"


def _describe(value: Any, key: str = "") -> str:
    if isinstance(value, dict):
        parts = [f"{_FIELDS.get(name, name)}是{_describe(item, name)}"
                 for name, item in sorted(value.items()) if name != "act"]
        if "act" in value:
            act = value["act"]
            parts.insert(0, _ACT_NAMES.get(act, f"发言类型是{_describe(act)}"))
        return "，".join(parts) or "无项目"
    if isinstance(value, list):
        if not value:
            return "无项目"
        if key in _FORMULA_FIELDS:
            return _formula(value)
        if key in {"with", "need"}:
            return "、".join(map(_formula, value))
        return "（" + "、".join(_describe(item) for item in value) + "）"
    if isinstance(value, str):
        if key == "state" and value in _STATES:
            return _STATES[value]
        return "「" + value.replace("「", "「「").replace("」", "」」") + "」"
    if value is None:
        return "未填写"
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)


def natural_text(message: codec.Message) -> str:
    """Give the matched semantic frame a controlled Chinese prose rendition."""
    kind = message["kind"]
    return (f"版本{message['version']}的第{message['id']}号消息要{_FRAME_NAMES.get(kind, kind)}。"
            f"{_describe(message['fields'])}。")


def text_pcm(payload: str, ident: int, carrier: str) -> Iterator[bytes]:
    """Render UTF-8 text through existing recorded-cat frames, splitting long text in order."""
    for start in range(0, len(payload), _TEXT_CHUNK):
        message = {"version": 1, "id": (ident + start // _TEXT_CHUNK) % 2**32, "kind": "data",
                   "fields": {"media": speech.MEDIA, "content": payload[start:start + _TEXT_CHUNK]}}
        yield from compact_pcm(message, compact_text=True, profile=COMPACT_PROFILES[carrier])


def _resolved_frames(report: dict) -> Iterator[codec.Message]:
    """Resolve session references so text baselines carry the same acts and metadata."""
    vocabulary, definitions = Vocabulary(), Definitions()
    shared = report["protocol"] == SHARED_PROTOCOL
    for event in report["wire"]:
        message = event["message"]
        if message["kind"] == "request":
            message = vocabulary.expand(message, catalog_id=definitions.fingerprint)
            act = message["fields"]["value"]
            # The caller verified each request and acknowledgement before calculating costs.
            vocabulary.confirm(act)
            if shared:
                definitions.confirm(act)
        yield message


def compare_costs(report: dict, audio: dict, carrier: str, tokens: dict | None) -> dict:
    """Measure matched serializations and same-carrier PCM over an acoustically verified chat."""
    turns = len(report["history"])
    # The old key remains a compatibility alias. Neither count measures task success.
    common = {"effective_semantics": {"acknowledged_turns": turns, "useful_turns": turns}, "carrier": carrier}
    costs = {}
    for name, render in (("natural_language", natural_text), ("compact_json", _compact_json)):
        serialized = pcm_bytes = frames = 0
        for message in _resolved_frames(report):
            payload = render(message)
            serialized += len(payload.encode("utf-8"))
            frames += (len(payload) + _TEXT_CHUNK - 1) // _TEXT_CHUNK
            pcm_bytes += sum(len(block) for block in text_pcm(payload, message["id"], carrier))
        costs[name] = {**common, "measurement_kind": "serialization_replay", "serialized_bytes": serialized, "pcm_bytes": pcm_bytes,
                       "audio_seconds": pcm_bytes / _PCM_BYTES_PER_SECOND, "acoustic_frames": frames,
                       "model_tokens": None, "model_tokens_reason": "Replay does not invoke models.",
                       "measurement": {"serialization": "UTF-8, before AWLP text envelope",
                                       "audio": "Rendered PCM using existing lossless text envelope",
                                       "scope": "Acknowledged acts, responses and session controls"}}
    costs["awlp_binary"] = {
        **common, "measurement_kind": "observed_pcm_exchange",
        "serialized_bytes": sum(len(codec.encode(event["message"])) for event in report["wire"]),
        "pcm_bytes": sum(row.get("pcm_bytes", round(row["seconds"] * _PCM_BYTES_PER_SECOND))
                         for row in audio.values()),
        "audio_seconds": sum(row["seconds"] for row in audio.values()),
        "acoustic_frames": sum(row["frames"] for row in audio.values()),
        "model_tokens": tokens,
        "model_tokens_reason": "Provider usage was unavailable." if tokens is None else None,
        "measurement": {"serialization": "Canonical codec frames, before acoustic envelope compression",
                        "audio": "Retained PCM from both directions of the live exchange",
                        "scope": "Acknowledged acts, responses and session controls"},
    }
    return costs


def _compact_json(message: codec.Message) -> str:
    return json.dumps(message, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
