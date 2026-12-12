"""A coordinate admission task with a deterministic or HTTP-backed receiver."""
import json
import os
import secrets
import urllib.request
import urllib.error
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


def normalize_usage(raw: object, schema: str = "chat_completions") -> dict:
    """Explicit usage contracts. No tokenizer estimation, guessing or double counting."""
    data = raw if isinstance(raw, dict) else {}

    def count(name, source=data):
        value = source.get(name) if isinstance(source, dict) else None
        return value if type(value) is int and value >= 0 else None

    extra = {}
    if schema == "chat_completions":
        inputs, outputs = count("prompt_tokens"), count("completion_tokens")
        prompt = data.get("prompt_tokens_details")
        completion = data.get("completion_tokens_details")
        cached = count("cached_tokens", prompt)
        reasoning = count("reasoning_tokens", completion)
        audio_in, audio_out = count("audio_tokens", prompt), count("audio_tokens", completion)
    elif schema == "exclusive_cache":
        # Adapter contract: both disjoint cache buckets must be reported, even when zero.
        base, outputs = count("input_tokens"), count("output_tokens")
        cached, writes = count("cache_read_input_tokens"), count("cache_creation_input_tokens")
        inputs = None if None in (base, cached, writes) else base + cached + writes
        extra["cache_write_tokens"] = writes
        reasoning = audio_in = audio_out = None
    else:
        raise ValueError("unsupported provider usage contract")
    total = inputs + outputs if inputs is not None and outputs is not None else None
    complete = (total is not None and ("total_tokens" not in data or count("total_tokens") == total)
                and all(x is None or x <= inputs for x in (cached, audio_in))
                and all(x is None or x <= outputs for x in (reasoning, audio_out)))
    return {"raw_usage": raw, "input_tokens": inputs, "output_tokens": outputs,
            "total_tokens": total if complete else None, "cached_tokens": cached,
            "reasoning_tokens": reasoning, "audio_input_tokens": audio_in, "audio_output_tokens": audio_out,
            "usage_source": "provider" if data else None, "usage_complete": complete, **extra}


def _token_usage(response: object, schema: str = "chat_completions") -> dict[str, int] | None:
    """Keep the three-count callback contract for existing callers."""
    result = normalize_usage(response.get("usage") if isinstance(response, dict) else None, schema)
    if not result["usage_complete"]:
        return None
    return {"prompt_tokens": result["input_tokens"], "completion_tokens": result["output_tokens"],
            "total_tokens": result["total_tokens"]}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def llm_chat(instructions: str, text: str, *,
             observe_usage: Callable[[dict[str, int] | None], None] | None = None,
             observe_http: Callable[..., None] | None = None, max_tokens: int | None = None,
             no_redirect: bool = False, transport: Callable | None = None) -> str:
    """Expose bodies and selected non-secret metadata only. No automatic retries."""
    endpoint = os.environ["AWLP_LLM_URL"]
    url = urlsplit(endpoint)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}):
        raise ValueError("use HTTPS or loopback HTTP")
    headers = {"Content-Type": "application/json"}
    if transport is None and (token := os.getenv("AWLP_LLM_KEY")):
        headers["Authorization"] = "Bearer " + token
    payload = dict(model=os.environ["AWLP_LLM_MODEL"], messages=[
        dict(role="system", content=instructions), dict(role="user", content=text)])
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    body = json.dumps(payload).encode()
    req = urllib.request.Request(endpoint, body, headers)
    if observe_http:
        observe_http("request", body)
    open_request = transport
    if open_request is None:
        open_request = urllib.request.build_opener(_NoRedirect).open if no_redirect else urllib.request.urlopen
    try:
        response = open_request(req, timeout=30)
    except urllib.error.HTTPError as exc:
        with exc:
            if observe_http:
                observe_http("response", exc.read(65537), exc.code, (exc.headers or {}).get("x-request-id"))
        raise
    with response as response_body:
        raw = response_body.read(65537)
        if observe_http:
            observe_http("response", raw, getattr(response_body, "status", None),
                         (getattr(response_body, "headers", None) or {}).get("x-request-id"))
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
