"""Quote sufficient and concessive policies without executing their consequences."""

from dataclasses import dataclass
from typing import Literal

from .attitude import quote, unquote


PolicyKind = Literal["sufficient", "concessive"]
TAGS = {"sufficient": "awlp-policy/1:sufficient", "concessive": "awlp-policy/1:concessive"}


@dataclass(frozen=True)
class Policy:
    """Describe an agreed scope, a trigger or concession, and a separate consequence."""

    name: str
    kind: PolicyKind
    scope: list
    condition: list
    consequence: list

    def __post_init__(self) -> None:
        if (not isinstance(self.name, str) or not self.name.strip() or self.name.startswith("?")
                or not isinstance(self.kind, str) or self.kind not in TAGS):
            raise ValueError("invalid policy identity or kind")
        for formula in (self.scope, self.condition, self.consequence):
            quote(formula)

    def declaration(self) -> list:
        return ["and", ["instance_of", self.name, TAGS[self.kind]], ["valid_for", self.name, quote(self.scope)],
                ["describes", self.name, quote(self.condition)], ["has_goal", self.name, quote(self.consequence)]]

    def assertion(self) -> dict:
        return {"act": "assert", "claim": self.declaration()}

    def applicability(self) -> dict:
        conditions = [self.scope, self.condition] if self.kind == "sufficient" else [self.scope]
        return {"act": "ask", "ask": ["and", *self.declaration()[1:], *conditions]}


def read(body: dict) -> Policy:
    if not isinstance(body, dict) or body.get("act") != "assert":
        raise ValueError("expected a policy assertion")
    match body.get("claim"):
        case ["and", ["instance_of", name, tag], ["valid_for", _, scope], ["describes", _, condition], ["has_goal", _, effect]]:
            kinds = {tag: kind for kind, tag in TAGS.items()}
            if not isinstance(tag, str) or tag not in kinds:
                raise ValueError("unknown policy kind")
            policy = Policy(name, kinds[tag], unquote(scope), unquote(condition), unquote(effect))
        case _:
            raise ValueError("invalid policy assertion")
    if policy.assertion() != body:
        raise ValueError("inconsistent policy assertion")
    return policy
