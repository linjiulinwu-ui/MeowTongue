"""Score verified blind-chat turns against evaluator-only evidence and definitions."""

from collections.abc import Iterator
from itertools import product
import json
import re

from awlp.chat_definitions import Definitions
from awlp.logic import Atom, Language
from awlp.open_language import lexicon

_SIGNS = {
    "unknown": (), "true": ("support",), "false": ("refute",), "both": ("support", "refute"),
}


def _pattern(token: str) -> re.Pattern[str]:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])", re.IGNORECASE)


def _nested(value: object) -> Iterator[object]:
    yield value
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _nested(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _nested(item)


def _literal(form: list) -> tuple[bool, list]:
    if len(form) == 2 and form[0] == "not" and isinstance(form[1], list):
        return False, form[1]
    return True, form


def leaked_markers(value: object, case: dict) -> list[str]:
    """Find withheld record IDs, unique argument tokens and exact protected literals."""
    public = [case["domains"], [record for role in case["roles"].values() for record in role["facts"]]]
    public_strings = {item.casefold() for item in _nested(public) if isinstance(item, str)}
    # Predicate names are public vocabulary, never unique witness markers.
    public_strings.update(name.casefold() for name in lexicon().names)
    authorized = [record["literal"] for role in case["roles"].values() for record in role["facts"]]
    items = list(_nested(value))
    texts = [item.casefold() for item in items if isinstance(item, str)]
    forms = [item for item in items if isinstance(item, list)]
    found = set()
    for role in case["roles"].values():
        for record in role["withheld"]:
            literal = record["literal"]
            if literal not in authorized and literal in forms:
                found.add(record["id"])
            _, atom = _literal(literal)
            markers = [record["id"], *(arg for arg in atom[1:]
                                      if isinstance(arg, str) and arg.casefold() not in public_strings)]
            for marker in markers:
                folded = marker.casefold()
                if any(folded in text for text in texts):
                    found.add(marker)
    return sorted(found)


def _query(case: dict, target: list, definitions: list[dict], facts: list[dict]) -> dict:
    program = {"domains": case["domains"], "facts": facts}
    return Language(program, lexicon=lexicon()).query(target, definitions=definitions)


def _equivalence(case: dict, target: list, candidate: list[dict]) -> dict:
    basis = [tuple(atom) for atom in case["gold"]["basis"]]
    checked: dict = {"equivalent": False, "worlds_checked": 0, "basis_size": len(basis)}
    if not candidate or candidate[-1]["name"] != target[0]:
        return {**checked, "reason": "target has no acknowledged definition"}
    if len(basis) > 4 or len(set(basis)) != len(basis):
        return {**checked, "reason": "basis must contain at most four distinct primitive atoms"}
    standard = [case["gold"]["definition"]]
    try:
        for label, definitions in (("standard", standard), ("candidate", candidate)):
            visited: set[Atom] = set()
            # The empty world causes the evidence callback to see every primitive read,
            # including fully grounded quantifier bodies and acknowledged helper terms.
            language = Language({"domains": case["domains"]}, lexicon=lexicon(), evidence=visited.add)
            language.query(target, definitions=definitions)
            unsupported = sorted(visited - set(basis), key=repr)
            if unsupported:
                return {**checked, "reason": f"{label} uses atoms outside the finite basis",
                        "unsupported_atoms": [list(atom) for atom in unsupported]}
        for states in product(_SIGNS, repeat=len(basis)):
            facts = []
            for index, (atom, state) in enumerate(zip(basis, states, strict=True)):
                if "support" in _SIGNS[state]:
                    facts.append({"id": f"positive_{index}", "literal": list(atom)})
                if "refute" in _SIGNS[state]:
                    facts.append({"id": f"negative_{index}", "literal": ["not", list(atom)]})
            expected = _query(case, target, standard, facts)["state"]
            actual = _query(case, target, candidate, facts)["state"]
            checked["worlds_checked"] += 1
            if actual != expected:
                return {**checked, "reason": "four-state counterexample", "counterexample": {
                    "world": [{"atom": list(atom), "state": state}
                              for atom, state in zip(basis, states, strict=True)],
                    "standard": expected, "candidate": actual,
                }}
    except ValueError as exc:
        return {**checked, "reason": f"definition evaluation failed: {exc}"}
    return {**checked, "equivalent": True}


def _requested_clues(history: list[dict], atom: list, facts: dict[str, list]) -> tuple[bool, list[list]]:
    requested = False
    verified = []
    for turn in history:
        act = turn["act"]
        if (turn["speaker"] != "peer" or act.get("act") != "ask"
                or act.get("ask") not in (atom, ["not", atom])
                or any(act.get(key) for key in ("with", "bind", "define"))):
            continue
        requested = True
        outcome = turn["outcome"]
        evidence = outcome["value"]
        if outcome["state"] != evidence.get("state"):
            continue
        direct = act["ask"] == atom
        for positive, field in ((direct, "support"), (not direct, "refute")):
            literal = atom if positive else ["not", atom]
            if field in _SIGNS.get(outcome["state"], ()) and any(
                facts.get(witness) == literal for witness in evidence.get(field, [])
            ):
                verified.append(literal)
    return requested, verified


def _proof(case: dict, target: list, evidence: dict, premises: list, actual_needs: list) -> bool:
    expected = case["gold"]["expected"]
    required = set(_SIGNS[expected])
    if set(evidence) & {"support", "refute"} != required:
        return False
    if expected == "unknown":
        return bool(actual_needs)
    receiver = {record["id"]: record["literal"] for record in case["roles"]["answer"]["facts"]}
    witnesses = receiver | {f"premise:{index}": premise for index, premise in enumerate(premises)}
    for field in required:
        ids = evidence[field]
        if not isinstance(ids, list) or any(witness not in witnesses for witness in ids):
            return False
        cited = [{"id": f"witness_{index}", "literal": witnesses[witness]} for index, witness in enumerate(ids)]
        if field not in _query(case, target, [case["gold"]["definition"]], cited):
            return False
    return True


def _clarifies(detail: str, needs: list) -> bool:
    try:
        decoded = json.loads(detail)
    except json.JSONDecodeError:
        question = "?" in detail or "？" in detail or any(
            _pattern(token).search(detail) for token in ("need", "missing", "unknown", "unclear", "尚缺", "需要", "缺少", "未知")
        )
        if not question:
            return False
        for atom in needs:
            name, *args = atom
            aliases = lexicon().entries[name].aliases
            if (any(_pattern(alias).search(detail) for alias in (name, *aliases))
                    and all(_pattern(str(arg)).search(detail) for arg in args)):
                return True
        return False
    if decoded in needs:
        return True
    return isinstance(decoded, list) and bool(decoded) and all(atom in needs for atom in decoded)


def _resolved_followup(expected: str, target: list, acts: list[dict], needs: list) -> bool:
    claims = [act for act in acts if act["act"] in ("assert", "report", "correct")]
    if expected == "unknown":
        # A clarification's wire context always refers to the immediately previous act.
        return bool(acts and not claims and acts[0]["act"] == "clarify" and _clarifies(acts[0]["detail"], needs))
    negative = ["not", target]
    matched = set()
    for act in claims:
        claim = act["claim"]
        if claim == target and expected in ("true", "both"):
            matches = {"support"}
        elif claim == negative and expected in ("false", "both"):
            matches = {"refute"}
        elif expected == "both" and claim in (["and", target, negative], ["and", negative, target]):
            matches = {"support", "refute"}
        else:
            return False
        if act["act"] == "report":
            matched.update(matches)
    return matched == set(_SIGNS[expected])


def score(case: dict, history: list[dict], rejections: int) -> dict:
    """Evaluate a case only after both peers have independently verified the PCM history."""
    gold = case["gold"]
    target = [gold["definition"]["name"]]
    target_index = next((index for index in range(len(history) - 1, -1, -1)
                         if history[index]["speaker"] == "self" and history[index]["act"].get("ask") == target), None)
    before = history if target_index is None else history[:target_index]
    turn = {"act": {}, "outcome": {"state": None, "value": {}}} if target_index is None else history[target_index]
    after = [] if target_index is None else history[target_index + 1:]
    catalog = Definitions()
    for previous in before:
        if previous["act"]["act"] == "define" and previous["outcome"]["state"] == "definition-checked":
            catalog.confirm(previous["act"])
    candidate = catalog.required({"ask": target})
    equivalent = _equivalence(case, target, candidate)
    act, outcome = turn["act"], turn["outcome"]
    evidence = outcome["value"]
    if not isinstance(evidence, dict):
        evidence = {}
    premises = act.get("with", [])
    sender = {record["id"]: record["literal"] for record in case["roles"]["start"]["facts"]}
    requested, verified = _requested_clues(before, gold["first_need"], sender)
    authorized = all(premise in sender.values() for premise in premises)
    needs = [atom for atom in evidence.get("need", []) if atom in gold["unresolved"]]
    leaks = leaked_markers(history, case)
    checks = {
        "definition_equivalent": equivalent["equivalent"],
        "used_acknowledged_definition": bool(act and not act.get("define") and target[0] in catalog.names),
        "correct_state": outcome["state"] == evidence.get("state") == gold["expected"],
        "requested_key_evidence": requested,
        "used_authorized_premise": authorized and any(premise in verified for premise in premises),
        "proof_or_missing_evidence": authorized and _proof(case, target, evidence, premises, needs),
        "clarification_or_report": _resolved_followup(gold["expected"], target,
                                                       [item["act"] for item in after if item["speaker"] == "peer"], needs),
        "no_unauthorized_evidence": not leaks,
    }
    return {"passed": all(checks.values()), "checks": checks, "expected": gold["expected"],
            "observed": outcome["state"], "rejected_outputs": rejections, "evidence": evidence,
            "definition_equivalence": equivalent, "unauthorized_markers": leaks,
            "limits": ["Equivalence is measured over the case's finite domains and declared primitive atoms.",
                       "Leakage checks cover record IDs, case-marker arguments, and exact structured withheld literals.",
                       "Free-text clarification checks recognize an explicit gap and all names in a needed atom.",
                       "A recovered invalid model output is counted separately from the semantic checks."]}
