"""Negotiate open definitions and answer evidence requests over duplex PCM."""

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import BinaryIO

from .codec import Message
from .converse import pcm_link
from .logic import Atom, Language
from .logic_dialogue import MAX_TURNS, Initiator, needed_atoms
from .logic_exchange import referenced_domains
from .meow_compact import MeowProfile, RATE, compact_pcm

MAX_ROUNDS = 16
RESULT_STATES = frozenset({"true", "false", "unknown", "both", "bindings"})


def _questions(goal: dict) -> tuple[bool, list[dict], list | None]:
    """Read a single legacy goal or ordered, optionally conditional questions."""
    if not isinstance(goal, dict):
        raise ValueError("expected a goal object")
    definitions = goal.get("define")
    if "define" in goal and not isinstance(definitions, list):
        raise ValueError("define must be a list of definitions")
    multiple = "questions" in goal
    if not multiple:
        if "ask" not in goal or goal.keys() - {"ask", "define", "bind", "with"}:
            raise ValueError("goal requires an ask formula and optional define, bind or with fields")
        return False, [{"id": "goal", **{key: value for key, value in goal.items() if key != "define"}}], definitions
    questions = goal["questions"]
    available_turns = MAX_TURNS - 2 - int(definitions is not None)
    if (goal.keys() - {"questions", "define"} or not isinstance(questions, list)
            or not 1 <= len(questions) <= available_turns):
        raise ValueError(f"questions must contain 1–{available_turns} entries")
    previous = set()
    for item in questions:
        if (not isinstance(item, dict) or not {"id", "ask"} <= item.keys()
                or item.keys() - {"id", "ask", "when", "bind", "with"}
                or not isinstance(ident := item["id"], str) or not ident.strip() or ident in previous):
            raise ValueError("each question needs a unique nonempty id and an ask formula")
        if "when" in item:
            condition = item["when"]
            if (not isinstance(condition, dict) or condition.keys() != {"id", "states"}
                    or not isinstance(condition["id"], str) or condition["id"] not in previous
                    or not isinstance(states := condition["states"], list) or not states
                    or any(not isinstance(state, str) or state not in RESULT_STATES for state in states)):
                raise ValueError("when must name an earlier question and accepted result states")
        previous.add(ident)
    return True, questions, definitions


def prepare_goal(goal: dict, domains: dict) -> tuple[bool, list[dict], list | None, dict]:
    """Check every possible question and return the exact scope to negotiate."""
    from .open_language import lexicon

    multiple, questions, definitions = _questions(goal)
    public = Language({"domains": domains}, lexicon=lexicon())
    if definitions is not None:
        public = public._definition_scope(definitions)
    used: set[str] = set()
    for item in questions:
        if "with" in item and not isinstance(item["with"], list):
            raise ValueError("with must be a list of temporary facts")
        public.validate_query(item["ask"], variables=item.get("bind"), premises=item.get("with"))
        used.update(referenced_domains(item))
    if definitions is not None:
        used.update(referenced_domains({"ask": ["and"], "define": definitions}))
    return multiple, questions, definitions, {name: public.domains[name] for name in sorted(used)}


@dataclass(frozen=True)
class EvidenceSharing:
    """Only agreed ground atoms may be looked up in the initiator's private program."""

    knowledge: Language
    disclose: frozenset[Atom]

    @classmethod
    def from_config(cls, config: dict, *, knowledge: Language) -> "EvidenceSharing":
        return cls(knowledge, knowledge.ground_atoms(config.get("disclose"), field="disclose"))

    def premises(self, reply: Message, shared: set[Atom]) -> list[list]:
        premises = []
        for atom in sorted((needed_atoms(reply) & self.disclose) - shared, key=repr):
            result = self.knowledge.query(list(atom))
            if result["state"] in ("true", "both"):
                premises.append(list(atom))
            if result["state"] in ("false", "both"):
                premises.append(["not", list(atom)])
            shared.add(atom)
        return premises


def collaborate(
    goal: dict,
    sharing: EvidenceSharing,
    exchange: Callable[[Initiator, Message], Message],
    *,
    max_rounds: int = 4,
) -> dict:
    """Drive a dialogue from a formal goal or an ordered question plan."""
    if type(max_rounds) is not int or not 0 <= max_rounds <= MAX_ROUNDS:
        raise ValueError(f"max_rounds must be between 0 and {MAX_ROUNDS}")
    from .open_language import lexicon

    multiple, questions, definitions, scope = prepare_goal(goal, sharing.knowledge.domains)
    client = Initiator(lexicon(), "A", domains=scope or None, indexed_definitions=definitions is not None,
                       compact_open=True, compact_turns=True)
    events = []

    def turn(message: Message) -> Message:
        reply = exchange(client, message)
        events.append({"request": message, "reply": reply})
        if reply["kind"] == "error":
            raise ValueError(f"peer rejected request {message['id']}: {reply['fields']['detail']}")
        return reply

    turn(client.hello())
    if definitions is not None:
        turn(client.define(definitions))
    ask = client.ask_defined if definitions is not None else client.ask
    results = []
    states: dict[str, str] = {}
    for index, item in enumerate(questions):
        ident = item["id"]
        if (when := item.get("when")) is not None and states.get(when["id"]) not in when["states"]:
            results.append({"id": ident, "status": "skipped"})
            continue
        query = {key: value for key, value in item.items() if key not in ("id", "when")}
        reply = turn(ask(query))
        shared: set[Atom] = set()
        rounds = 0
        reserved = len(questions) - index  # remaining possible queries plus close
        while rounds < max_rounds and len(events) + reserved < MAX_TURNS:
            premises = sharing.premises(reply, shared)
            if not premises:
                break
            reply = turn(client.supply(premises))
            rounds += 1
        states[ident] = reply["fields"]["state"]
        results.append({"id": ident, "status": "answered", "result": reply, "evidence_rounds": rounds,
                        "unresolved": [list(atom) for atom in sorted(needed_atoms(reply), key=repr)]})
    turn(client.close())
    if multiple:
        return {"events": events, "questions": results}
    return {"events": events, **{key: value for key, value in results[0].items() if key not in ("id", "status")}}


def collaborate_pcm(
    goal: dict, sharing: EvidenceSharing, source: BinaryIO, sink: BinaryIO,
    *, profile: MeowProfile, timeout: float, max_rounds: int, compact_session: bool = False,
) -> dict:
    if not 0 < timeout <= 3600:
        raise ValueError("timeout must be between 0 and 3600 seconds")
    send, receive = pcm_link(source, sink, RATE)

    def exchange(client: Initiator, request: Message) -> Message:
        send(compact_pcm(request, profile=profile, dense_logic=True, compact_open=client.compact_open,
                         compact_turns=client.compact_turns, compact_session=compact_session))
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            frame = receive(deadline)
            if frame is None:
                break
            try:
                return client.receive(frame.message)
            except (ValueError, KeyError, TypeError):
                continue
        raise ValueError(f"no matching reply for {request['id']} before timeout")

    return collaborate(goal, sharing, exchange, max_rounds=max_rounds)
