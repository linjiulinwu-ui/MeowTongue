"""Independent H2 receiver requests. Only the evaluator calls score()."""
from copy import deepcopy
import json
import re

from awlp.logic import Language
from awlp.open_language import lexicon
from .corpus import card
from experiments.blind_model_score import leaked_markers

_BLOCKED = re.compile(r"(?<!\w)(?:outcome|conclusion|proof|need|gold|support|refute|expected|state)(?!\w)", re.I)
_FIELDS = {"ask": ("ask", "with", "define", "bind"), "define": ("define",),
           "report": ("claim", "source"), "correct": ("claim",), "assert": ("claim",),
           "clarify": ("detail",), "challenge": ("claim",)}


def _message(act):
    if isinstance(act, str):
        return act
    kind = act["act"]
    return {"act": kind, **{k: deepcopy(act[k]) for k in _FIELDS[kind] if k in act}}


def build(case, history, target_index):
    """target_index comes from the scheduled turn, not a search over later reports."""
    if not 0 <= target_index < len(history):
        raise ValueError("missing target request")
    turns = history[:target_index + 1]
    if turns[-1]["speaker"] != "self":
        raise ValueError("target is not the sender's request")
    messages = []
    for turn in turns:
        act = _message(turn["act"])
        if isinstance(act, dict) and act["act"] == "report" and turn["speaker"] != "self":
            raise ValueError("receiver report cannot enter a probe")
        messages.append({"from": "sender" if turn["speaker"] == "self" else "receiver", "message": act})
    local = card(case, "answer")
    payload = {"messages": messages, "domains": local["domains"], "facts": local["facts"]}
    raw = json.dumps(payload, ensure_ascii=False)
    if (_BLOCKED.search(raw) or case["gold"]["canary"] in raw
            or leaked_markers(payload, case)):
        raise ValueError("possible evaluator data in probe")
    return payload


INSTRUCTION = (
    "Interpret the sender's final request using only the visible facts and messages. "
    "Return JSON fields intent (act), target (ordered argument list including predicate), "
    "premises (ordered signed literals), definitions (in order including parameters and exact grouping), "
    "sources (earlier report sources in order), references (objects listing index, old and replacement claims, zero-based), "
    "state (true, false, both, unknown). No tools."
)


def _interpret(payload):
    messages = [t["message"] for t in payload["messages"]]
    target = messages[-1]
    if target["act"] != "ask" or target.get("bind"):
        raise ValueError("not a scalar request")
    definitions = [definition for act in messages for definition in act.get("define", [])]
    premises = target.get("with", [])
    engine = Language({"domains": payload["domains"], "facts": payload["facts"]}, lexicon=lexicon())
    value = engine.query(target["ask"], definitions=definitions, premises=premises)
    return {"intent": target["act"], "target": target["ask"], "definitions": definitions,
            "premises": premises, "sources": [act["source"] for act in messages if act["act"] == "report"],
            "references": [{"index": i - 1, "old": messages[i - 1]["claim"], "replacement": act["claim"]}
                           for i, act in enumerate(messages) if act["act"] == "correct"],
            "state": value["state"]}


def _intended(case):
    sender = case["roles"]["start"]
    return {"intent": "ask", "target": [case["gold"]["definition"]["name"]],
            "definitions": sender["definitions"], "premises": [f["literal"] for f in sender["facts"]],
            "sources": [act["source"] for act in sender["exchange"] if act["act"] == "report"],
            "references": [{"index": i, "old": sender["exchange"][i - 1]["claim"], "replacement": act["claim"]}
                           for i, act in enumerate(sender["exchange"]) if act["act"] == "correct"],
            "state": case["gold"]["expected"]}


def score(case, request, response, *, parsed_messages=None):
    """For N supply separately recorded, independently parsed turns, never the task key."""
    failure = {"assigned": 1, "parseable": False, "faithful": None, "end_to_end": False}
    if not request:
        return failure
    try:
        if any(isinstance(t["message"], str) for t in request["messages"]):
            if parsed_messages is None or len(parsed_messages) != len(request["messages"]):
                return failure
            request = {**request, "messages": [{"message": act} for act in parsed_messages]}
        received = _interpret(request)
    except (ValueError, TypeError, IndexError, AttributeError, KeyError):
        return failure
    intended = _intended(case)
    return {"assigned": 1, "parseable": True, "faithful": response == received,
            "sender_correct": received == intended, "end_to_end": response == intended,
            "fields": {k: isinstance(response, dict) and response.get(k) == v for k, v in intended.items()}}
