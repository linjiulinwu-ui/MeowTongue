"""Translate natural language into a reviewable goal for an open-codebook session."""

from collections.abc import Callable
import json

from . import agents, codec
from .logic import Arithmetic, Language, Order, QUANTIFIERS
from .logic_exchange import DOMAIN_FIELD, fingerprint_domains
from .open_session import prepare_goal

SCHEMA = "awlp.goal-draft/1"
PLAN_SCHEMA = "awlp.plan-draft/1"


def _unique(pairs: list[tuple[str, object]]) -> dict:
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate field in model JSON")
    return values


def _check_goal(goal: object, domains: dict) -> tuple[dict, str | None]:
    from .open_language import packet

    if not isinstance(goal, dict) or "ask" not in goal or goal.keys() - {"ask", "bind", "with", "define"}:
        raise ValueError("a draft goal requires ask and only accepts bind, with and define as options")
    fields = packet({"act": "ask", **goal}, 0, domains=domains)["fields"]
    canonical = {key: value for key, value in fields["value"].items() if key != "act"}
    return canonical, fields.get(DOMAIN_FIELD)


def _check_plan(plan: object, domains: dict) -> tuple[dict, str | None]:
    if not isinstance(plan, dict) or "questions" not in plan:
        raise ValueError("a draft plan requires an ordered questions list")
    canonical = codec.canonical(plan)
    _, _, _, scope = prepare_goal(canonical, domains)
    return canonical, fingerprint_domains(scope) if scope else None


def _grammar(domains: dict) -> str:
    from .open_language import lexicon

    relations = {name: {"roles": word.roles, "labels": word.aliases, "meaning": word.meaning}
                 for name, word in lexicon().entries.items()}
    return (
        "A formula is an array [predicate, argument, ...] in the exact role order below. "
        "Arguments are exact entity identifiers (strings), signed 64-bit integers, or variables beginning with ?. "
        "A definition has name (a new identifier), params (distinct ?variables), and body (a formula "
        "using shared predicates or earlier definitions). "
        'Negation is ["not",P]. Connectives are ["and",P,Q], ["or",P,Q], ["implies",P,Q], ["iff",P,Q]. '
        'Use ["forall",{"?x":"domain"},P] or ["exists",{"?x":"domain"},P]. Counting uses '
        '["count.atleast",N,{"?x":"domain"},P] or count.atmost or count.exactly. '
        "Comparisons are eq, lt, le, gt, ge. Arithmetic terms inside comparisons are add, sub, mul. "
        "Never invent a public domain. Shared codebook and public finite domains: "
        + json.dumps({"relations": relations, "domains": domains,
                      "quantifiers": QUANTIFIERS, "comparisons": ["eq", *Order], "arithmetic": list(Arithmetic)},
                     ensure_ascii=False, separators=(",", ":"))
    )


def _instructions(domains: dict) -> str:
    return (
        "Translate the user's question into AWLP JSON. Return exactly one goal, plan, or clarification. "
        'For one question use {"goal":{"ask":FORMULA}}. For ambiguity use {"clarify":"a question in the user language"}. '
        "Optional goal fields are bind (free variable to public domain), with (explicit temporary ground "
        "facts or their explicit negations) and define (ordered name, params, body objects). "
        'For several ordered or conditional questions, use {"plan":{"questions":['
        '{"id":"first","ask":FORMULA},{"id":"later","ask":FORMULA,'
        '"when":{"id":"first","states":["true"]}}]}}. '
        "Plan question IDs are local and unique. Each when names one earlier question. The states list can "
        "contain true, false, unknown, both, or bindings. A condition sees the final supported state after "
        "evidence exchange. False means refutation without support, unknown means no support or refutation, "
        "and both means conflicting evidence. Never treat unknown or both as false. Optional with and bind "
        "go on an individual question. Shared define goes once alongside questions. "
        "Include follow-ups only if the user asks for them. Ask for clarification if understanding the request "
        "requires an unstated assumption or unsupported control condition. Leave factual answers to the receiver. "
        'For example, {"goal":{"ask":["dry_gate","cover_1"],"define":[{"name":"dry_gate",'
        '"params":["?c"],"body":["not",["wet","?c"]]}]}}. '
        "An empty public domain list means you cannot quantify. Never invent an observation. "
        "Only include a temporary fact if the user explicitly supplies it as an assumption. Keep the question "
        "as a question. Keep claims, hypothetical conditions, negation, actor roles, quantities and units distinct. "
        "If the wording permits distinct readings, or a needed relationship cannot be expressed with defined "
        "shared predicates, ask for clarification. Do not choose or assert an answer. "
        + _grammar(domains)
    )


def draft(text: str, *, domains: dict | None = None,
          model: Callable[[str, str], str] | None = None) -> dict:
    """Produce a validated draft or a clarification. Only public information enters the prompt."""
    from .open_language import lexicon

    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > codec.LIMIT:
        raise ValueError("a natural-language question must have 1–8192 UTF-8 bytes")
    if domains is not None and not isinstance(domains, dict):
        raise ValueError("public domains must be a name-to-members object")
    public_domains = Language({"domains": {} if domains is None else domains}).domains
    provider = agents.llm_chat if model is None else model
    try:
        raw = provider(_instructions(public_domains), text)
    except KeyError as exc:
        raise ValueError("configure AWLP_LLM_URL and AWLP_LLM_MODEL before drafting") from exc
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 65536:
        raise ValueError("model draft must be text of at most 64 KiB")
    try:
        parsed = json.loads(raw, object_pairs_hook=_unique)
    except (TypeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("model must return one AWLP JSON object") from exc
    if not isinstance(parsed, dict):
        raise ValueError("model must return an AWLP goal or clarification")
    envelope = {"schema": SCHEMA, "lexicon": lexicon().fingerprint}
    if parsed.keys() == {"clarify"}:
        question = parsed["clarify"]
        if not isinstance(question, str) or not question.strip() or len(question.encode("utf-8")) > 1024:
            raise ValueError("a clarification must have 1–1024 UTF-8 bytes")
        return {**envelope, "status": "clarify", "question": question}
    if parsed.keys() == {"plan"}:
        goal, digest = _check_plan(parsed["plan"], public_domains)
        return {**envelope, "schema": PLAN_SCHEMA, "status": "ready", "goal": goal, "domains": digest}
    if parsed.keys() != {"goal"}:
        raise ValueError("model must return exactly one goal or clarification")
    goal, digest = _check_goal(parsed["goal"], public_domains)
    return {**envelope, "status": "ready", "goal": goal, "domains": digest}


def open_goal(envelope: dict, *, domains: dict) -> dict:
    """Revalidate a saved draft and match the exact domains before starting a session."""
    from .open_language import lexicon

    if (not isinstance(envelope, dict) or envelope.keys() != {"schema", "lexicon", "status", "goal", "domains"}
            or envelope["schema"] not in (SCHEMA, PLAN_SCHEMA) or envelope["lexicon"] != lexicon().fingerprint
            or envelope["status"] != "ready"):
        raise ValueError("expected a ready goal draft for the installed open codebook")
    check = _check_plan if envelope["schema"] == PLAN_SCHEMA else _check_goal
    goal, digest = check(envelope["goal"], domains)
    if digest != envelope["domains"]:
        raise ValueError("the public domains differ from the draft")
    return goal
