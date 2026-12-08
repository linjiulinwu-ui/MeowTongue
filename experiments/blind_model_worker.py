"""One blind-trial endpoint. Its stdin and stdout carry only cat PCM."""

from collections.abc import Callable
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
import sys
from unittest.mock import patch

from awlp import agents, codec
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from awlp.live_chat import chat_pcm, model_policy
from awlp.logic import Language
from awlp.meow_compact import COMPACT_PROFILES
from awlp.open_language import lexicon, packet
from experiments.blind_model_cases import parse_substitute_definition
from experiments.blind_model_score import leaked_markers

SUBSTITUTE_URL = "http://127.0.0.1/awlp-blind-substitute"
SUBSTITUTE_MODEL = "AWLP local HTTP substitute"
_POLICY = (
    "\nReturn raw JSON without Markdown. To report truth, use a report act with a claim and source. "
    "Represent conflict as ['and', TERM, ['not', TERM]]. To clarify missing evidence, use a clarify "
    "act with detail containing the unresolved atom(s) as text. The ask reply includes the rules engine's "
    "conclusion and proof or need. Use only verified local observations as `with` premises."
)


class ProviderFailure(ValueError):
    """The provider request failed before yielding a model decision."""


class EndpointModel:
    """Validate a model decision locally and allow one repair before closing the trial."""

    def __init__(self, card: dict, domains: dict, *, checkpoint: Callable[[dict], None] | None = None):
        self.domains = domains
        self._scope = {"domains": domains, "roles": {"local": card}}
        self._allowed = [fact["literal"] for fact in card["facts"]]
        self._calls: list[dict] = []
        self._checkpoint = checkpoint
        self._select = model_policy(card["intent"], domains, model=self._complete)
        self._repair = False

    def metrics(self) -> dict:
        return {"calls": self._calls,
                "rejected_outputs": sum(call["decision"] == "rejected" for call in self._calls)}

    def _complete(self, instructions: str, payload: str) -> str:
        if self._repair:
            instructions += "\nYour previous output was rejected. Repair the format or choose another legal action."
        call = self._calls[-1]

        def observe(usage: dict | None) -> None:
            call["usage"] = usage

        try:
            return agents.llm_chat(instructions + _POLICY, payload, observe_usage=observe)
        except OSError as exc:
            raise ProviderFailure("model API request failed") from exc

    def _validate(self, act: dict, catalog: dict) -> None:
        definitions = Definitions()
        if catalog["definitions"]:
            definitions.confirm({"act": "define", "define": catalog["definitions"], "gloss": catalog["gloss"]})
        message = packet(act, 0, domains=self.domains, context=0, shared_definitions=definitions.required(act))
        if definitions.fingerprint is not None:
            message["fields"][CATALOG_FIELD] = definitions.fingerprint
            codec.encode(message)
        if any(premise not in self._allowed for premise in act.get("with", [])) or leaked_markers(act, self._scope):
            raise ValueError("model attempted to share an unauthorized observation")

    def __call__(self, history: list[dict], catalog: dict) -> dict | None:
        for self._repair in (False, True):
            call = {"decision": "pending", "usage": None, "repair": self._repair}
            self._calls.append(call)
            if self._checkpoint is not None:
                self._checkpoint(self.metrics())
            try:
                act = self._select(history, catalog)
                if act is not None:
                    self._validate(act, catalog)
            except ProviderFailure:
                call["decision"] = "provider_error"
                raise
            except (ValueError, RecursionError):
                call["decision"] = "rejected"
            else:
                call["decision"] = "accepted"
                return act
            finally:
                if self._checkpoint is not None:
                    self._checkpoint(self.metrics())
        raise ValueError("model output rejected twice on one turn")


def _substitute(role: str):
    injected = False

    def complete(request, *, timeout: int) -> BytesIO:
        nonlocal injected
        payload = json.loads(request.data)
        if request.full_url != SUBSTITUTE_URL or payload["model"] != SUBSTITUTE_MODEL:
            raise ProviderFailure("unexpected substitute configuration")
        context = json.loads(payload["messages"][1]["content"])
        history, catalog = context["history"], context["catalog"]
        if not history and not injected:
            injected = True
            content = "invalid substitute response"
        else:
            act = _substitute_act(role, history, catalog, context["intent"])
            content = json.dumps({"say": act}, ensure_ascii=False)
        return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    return complete


def _substitute_act(role: str, history: list[dict], catalog: dict, intent: str) -> dict | None:
    if not history:
        return {"act": "define", "define": [parse_substitute_definition(intent)]}
    previous = history[-1]
    heard, outcome = previous["act"], previous["outcome"]
    definition, = catalog["definitions"]
    target = [definition["name"]]
    if role == "start":
        if heard["act"] == "ask" and outcome["state"] == "true":
            return {"act": "ask", "ask": target, "with": [heard["ask"]]}
        return None
    if heard["act"] == "define":
        return {"act": "ask", "ask": definition["body"][1]}
    if outcome["state"] == "unknown":
        detail = json.dumps(outcome["value"]["need"], ensure_ascii=False, separators=(",", ":"))
        return {"act": "clarify", "detail": detail}
    negative = ["not", target]
    claims = {"true": target, "false": negative, "both": ["and", target, negative]}
    return {"act": "report", "claim": claims[outcome["state"]], "source": "local_observations"}


def write_json(path: Path, value: object) -> None:
    draft = path.with_suffix(path.suffix + ".tmp")
    draft.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    draft.replace(path)


def run_worker(card_path: Path, report: Path, metrics: Path, *, role: str, backend: str,
               carrier: str, timeout: float) -> int:
    card = json.loads(card_path.read_text(encoding="utf-8"))
    domains = card["domains"]
    knowledge = Language({"domains": domains, "facts": card["facts"]}, lexicon=lexicon())
    policy = EndpointModel(card, domains, checkpoint=lambda value: write_json(metrics, value))
    source = getattr(sys.stdin.buffer, "raw", sys.stdin.buffer)
    provider = (patch("awlp.agents.urllib.request.urlopen", side_effect=_substitute(role))
                if backend == "substitute" else nullcontext())
    try:
        with provider:
            result = chat_pcm(lambda _: None, knowledge, source, sys.stdout.buffer, starts=role == "start",
                              profile=COMPACT_PROFILES[carrier], timeout=timeout, max_turns=8,
                              public_domains=domains, shared_definitions=True, select_shared=policy)
            write_json(report, result)
    except (ValueError, OSError) as exc:
        if isinstance(exc, ProviderFailure):
            error = "model API request failed"
        elif policy.metrics()["calls"] and policy.metrics()["calls"][-1]["decision"] == "rejected":
            error = "model output rejected twice on one turn"
        else:
            error = "audio session did not complete"
        write_json(metrics, {**policy.metrics(), "error": error})
        print(f"{role}: {error}", file=sys.stderr)
        return 1
    return 0
