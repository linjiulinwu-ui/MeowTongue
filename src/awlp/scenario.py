"""Compose bounded hypothetical questions without adding facts to the actual world."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Literal

from . import attitude, logic, open_language


Basis = Literal["counterfactual", "possibility"]
Strength = Literal["all", "some"]
BASES = {"counterfactual": "awlp-scenario/1:counterfactual", "possibility": "awlp-scenario/1:possibility"}
QUANTIFIERS = {"all": "forall", "some": "exists"}
SCOPE = "worlds"
VARIABLE = "?world"


def _identifier(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not value.startswith("?")


@dataclass(frozen=True)
class Scenario:
    """Describe a shared finite roster of independently evaluated hypothetical worlds."""

    name: str
    basis: Basis
    strength: Strength
    assumption: list
    outcome: list

    def __post_init__(self) -> None:
        if (not _identifier(self.name) or not isinstance(self.basis, str) or self.basis not in BASES
                or not isinstance(self.strength, str) or self.strength not in QUANTIFIERS):
            raise ValueError("invalid scenario name, basis, or quantifier")
        attitude.quote(self.assumption)
        attitude.quote(self.outcome)

    def _header(self) -> list:
        return [["instance_of", self.name, BASES[self.basis]],
                ["describes", self.name, attitude.quote(self.assumption)]]

    def _formula(self) -> list:
        binding = {VARIABLE: SCOPE}
        membership = ["listed_in", VARIABLE, self.name]
        admitted = ["exists", binding, membership]
        modal = [QUANTIFIERS[self.strength], binding, ["and", membership, ["supports", VARIABLE, attitude.quote(self.outcome)]]]
        return ["and", *self._header(), admitted, modal]

    def assertion(self) -> dict:
        return {"act": "assert", "claim": self._formula()}

    def question(self) -> dict:
        return {"act": "ask", "ask": self._formula()}

    def domains(self, names: Sequence[str]) -> dict[str, list[str]]:
        """Bind a nonempty roster to this study and assumption, preserving caller order."""
        if (isinstance(names, str) or not 1 <= len(names) <= 64 or any(not _identifier(name) for name in names)
                or len(set(names)) != len(names)):
            raise ValueError("a scenario needs one to 64 distinct world names")
        prefix = json.dumps(self._header(), ensure_ascii=False, separators=(",", ":")).encode()
        keys = ["w-" + sha256(prefix + b"\0" + name.encode()).hexdigest()[:32] for name in names]
        return {SCOPE: keys}

    def evaluate_worlds(self, worlds: Mapping[str, dict]) -> tuple[dict, dict[str, dict[str, str]]]:
        """Project model results to signed, scenario-scoped evidence for the receiver."""
        domains = self.domains(list(worlds))
        literals = self._header()
        quote = attitude.quote(self.outcome)
        trace = {}
        for (name, program), key in zip(worlds.items(), domains[SCOPE], strict=True):
            world = logic.Language(program, lexicon=open_language.lexicon())
            premise = world.query(self.assumption)["state"]
            conclusion = world.query(self.outcome)["state"]
            trace[name] = {"id": key, "assumption": premise, "outcome": conclusion}
            if premise == "true":
                literals.append(["listed_in", key, self.name])
                fact = ["supports", key, quote]
                if conclusion in {"true", "both"}:
                    literals.append(fact)
                if conclusion in {"false", "both"}:
                    literals.append(["not", fact])
        output = {"domains": domains, "facts": [{"id": f"scenario:{index}", "literal": literal}
                                                 for index, literal in enumerate(literals)]}
        return output, trace


def read(body: dict) -> Scenario:
    """Recover the scenario from a canonical decoded assertion or question."""
    if not isinstance(body, dict) or body.get("act") not in ("ask", "assert"):
        raise ValueError("expected a scenario assertion or question")
    statement = body["act"] == "assert"
    match body.get("claim" if statement else "ask"):
        case ["and", ["instance_of", name, tagged_basis], ["describes", _, condition], _,
              [quantifier, _, ["and", ["listed_in", _, _], ["supports", _, outcome]]]]:
            bases = {tag: basis for basis, tag in BASES.items()}
            quantifiers = {tag: strength for strength, tag in QUANTIFIERS.items()}
            if not isinstance(tagged_basis, str) or not isinstance(quantifier, str):
                raise ValueError("invalid scenario operator")
            if tagged_basis not in bases or quantifier not in quantifiers:
                raise ValueError("unknown scenario basis or strength")
            result = Scenario(name, bases[tagged_basis], quantifiers[quantifier],
                              attitude.unquote(condition), attitude.unquote(outcome))
        case _:
            raise ValueError("invalid scenario formula")
    if body != (result.assertion() if statement else result.question()):
        raise ValueError("noncanonical or inconsistent scenario formula")
    return result
