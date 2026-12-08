"""Carry logical requests and their evidence through AWLP messages."""
from hashlib import sha256
import json
import secrets

from .codec import Message, encode
from .logic import Atom, Language, OPEN_EXISTS, QUANTIFIERS
from .lexicon import FIELD

ACTION = "logic.ask/1"
LEXICAL_ACTION = "logic.lexical/1"
DOMAIN_ACTION = "logic.domain/1"
DOMAIN_FIELD = "x-awlp-domains"


def fingerprint_domains(domains: dict) -> str:
    """Identify the exact membership of a set of named domains."""
    selected = {name: sorted(members, key=lambda member: (isinstance(member, str), member))
                for name, members in domains.items()}
    canonical = json.dumps(selected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()[:32]


def referenced_domains(question: dict) -> set[str]:
    """Collect the domains used by result bindings and quantified subexpressions."""
    bindings = question.get("bind", {})
    if "ask" not in question or not isinstance(bindings, dict):
        raise ValueError("invalid-logic-question")
    used = list(bindings.values())
    pending = [question["ask"]]
    if "define" in question:
        definitions = question["define"]
        if not isinstance(definitions, list) or not all(isinstance(item, dict) and "body" in item for item in definitions):
            raise ValueError("invalid definition list")
        pending.extend(item["body"] for item in definitions)
    while pending:
        form = pending.pop()
        if not isinstance(form, list) or not form:
            continue
        if form[0] == OPEN_EXISTS and len(form) == 4:
            pending.append(form[-1])
        elif form[0] in QUANTIFIERS and len(form) >= 3 and isinstance(form[-2], dict):
            used.extend(form[-2].values())
            pending.append(form[-1])
        elif form[0] in ("and", "or", "not", "implies", "iff"):
            pending.extend(form[1:])
    if not all(isinstance(name, str) for name in used):
        raise ValueError("domain-mismatch")
    return set(used)


def domain_fingerprint(question: dict, domains: dict) -> str | None:
    """Hash the membership of just the domains actually used by a question."""
    used = referenced_domains(question)
    if not used:
        return None
    if not used <= domains.keys():
        raise ValueError("domain-mismatch")
    return fingerprint_domains({name: domains[name] for name in used})


def answer(message: Message, knowledge: Language, *, askable: frozenset[Atom] | None = None) -> Message:
    """Answer a decoded question with the receiver's own knowledge and rules."""
    context = message["id"]
    ident = (context + 1 + secrets.randbelow(2**32 - 1)) % 2**32
    response = dict(version=1, id=ident)
    fields = message["fields"]
    action = fields.get("action")
    if message["kind"] != "request" or action not in (ACTION, LEXICAL_ACTION, DOMAIN_ACTION):
        return dict(**response, kind="error", fields={"context": context, "detail": "unsupported-action"})
    if action in (LEXICAL_ACTION, DOMAIN_ACTION):
        expected = knowledge.lexicon.fingerprint if knowledge.lexicon else None
        if fields.get(FIELD) != expected or expected is None:
            return dict(**response, kind="error", fields={
                "context": context, "detail": "lexicon-mismatch" if expected else "lexicon-required",
            })
    question = fields.get("value")
    if (not isinstance(question, dict) or "ask" not in question
            or set(question) - {"ask", "bind", "with", "define"}
            or not isinstance(question.get("bind", {}), dict)
            or not isinstance(question.get("with", []), list)
            or not isinstance(question.get("define", []), list)):
        return dict(**response, kind="error", fields={"context": context, "detail": "invalid-logic-question"})
    try:
        if action == DOMAIN_ACTION:
            domain_id = domain_fingerprint(question, knowledge.domains)
            if domain_id is None or fields.get(DOMAIN_FIELD) != domain_id:
                raise ValueError("domain-mismatch")
        result = knowledge.query(question["ask"], variables=question.get("bind"),
                                 premises=question.get("with"), definitions=question.get("define"), askable=askable)
    except ValueError as exc:
        return dict(**response, kind="error", fields={"context": context, "detail": str(exc)})
    reply = dict(**response, kind="ack", fields={
        "context": context, "state": result["state"] if "state" in result else "bindings",
        "value": result,
    })
    try:
        encode(reply)
    except ValueError:
        return dict(**response, kind="error", fields={"context": context, "detail": "result-too-large"})
    return reply
