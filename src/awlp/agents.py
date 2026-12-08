"""A coordinate admission task with a deterministic or HTTP-backed receiver."""
import json
import os
import secrets
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

from .codec import Message


def request(x: int, y: int, confidence: float, ident: int | None = None) -> Message:
    return dict(version=1, id=secrets.randbits(32) if ident is None else ident,
                kind="request", fields=dict(action="verify", subject="observation",
                                            x=x, y=y, confidence=confidence))


def describe(message: Message) -> str:
    f = message["fields"]
    if message["kind"] == "request" and {"subject", "action", "x", "y", "confidence"} <= f.keys():
        return (f"Protocol {message['version']}, request {message['id']}. Please {f['action']} the "
                f"{f['subject']} at ({f['x']}, {f['y']}) with confidence {f['confidence']}.")
    return f"{message['kind']} #{message['id']} " + json.dumps(f, ensure_ascii=False)


RULE = "Accept exactly when both integer grid coordinates are in [0,99] and confidence >= 0.80."


def _token_usage(response: object) -> dict[str, int] | None:
    usage = response.get("usage") if isinstance(response, dict) else None
    if not isinstance(usage, dict):
        return None
    names = ("prompt_tokens", "completion_tokens", "total_tokens")
    counts = {name: usage.get(name) for name in names}
    if any(type(count) is not int or count < 0 for count in counts.values()):
        return None
    return counts


def llm_chat(instructions: str, text: str, *,
             observe_usage: Callable[[dict[str, int] | None], None] | None = None) -> str:
    """Ask a configured chat-completions model for a nonempty text response."""
    endpoint = os.environ["AWLP_LLM_URL"]
    url = urlsplit(endpoint)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}):
        raise ValueError("use HTTPS or loopback HTTP")
    headers = {"Content-Type": "application/json"}
    if token := os.getenv("AWLP_LLM_KEY"):
        headers["Authorization"] = "Bearer " + token
    payload = dict(model=os.environ["AWLP_LLM_MODEL"], messages=[
        dict(role="system", content=instructions), dict(role="user", content=text)])
    req = urllib.request.Request(endpoint, json.dumps(payload).encode(), headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("LLM response exceeds 64 KiB")
    try:
        response = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid LLM response") from exc
    if observe_usage is not None:
        observe_usage(_token_usage(response))
    try:
        answer = response["choices"][0]["message"]["content"]
    except (TypeError, KeyError, IndexError) as exc:
        raise ValueError("invalid LLM response") from exc
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("expected a nonempty LLM answer")
    return answer.strip()


def llm_decide(fields: dict) -> str:
    """Ask for a single coordinate decision and validate the response."""
    state = llm_chat(RULE + " Reply with exactly accepted or rejected.",
                     json.dumps({k: fields[k] for k in ("x", "y", "confidence")}))
    if state not in {"accepted", "rejected"}:
        raise ValueError("invalid LLM decision")
    return state


def respond(message: Message, backend: str = "mock") -> Message:
    f = message["fields"]
    reply = dict(version=1, id=secrets.randbits(32), kind="ack", fields={"context": message["id"]})
    if (message["kind"] != "request" or f.get("action") != "verify"
            or f.get("subject") != "observation" or not {"x", "y", "confidence"} <= f.keys()):
        reply["kind"] = "error"
        reply["fields"]["detail"] = "unsupported task"
    elif backend == "mock":
        accepted = 0 <= f["x"] < 100 and 0 <= f["y"] < 100 and f["confidence"] >= 0.8
        reply["fields"]["state"] = "accepted" if accepted else "rejected"
    elif backend == "llm":
        reply["fields"]["state"] = llm_decide(f)
    else:
        raise ValueError("unknown adapter")
    return reply
