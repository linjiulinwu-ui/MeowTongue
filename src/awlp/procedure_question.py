"""Ask for an applicable procedure, then for its supported step order."""

from collections.abc import Sequence

PLAN = "?plan"
STEP = "?step"
POSITION = "?position"


def _reference(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not value.startswith("?")


def question(goal: str, context: str, *, constraints: Sequence[str] = (), domain: str = "plans") -> dict:
    """Ask which shared candidates achieve a goal under the given conditions."""
    if isinstance(constraints, str) or not all(_reference(value) for value in (goal, context, domain, *constraints)):
        raise ValueError("the procedure needs resolved goal, context, constraints and scope")
    formula = ["and", ["has_goal", PLAN, goal], ["valid_for", PLAN, context],
               *(["satisfies", PLAN, item] for item in constraints)]
    return {"act": "ask", "bind": {PLAN: domain}, "ask": formula}


def step_order(plan: str, *, steps: str = "steps", positions: str = "positions") -> dict:
    """Ask for that plan's steps at the candidate positions."""
    if not all(_reference(value) for value in (plan, steps, positions)) or steps == positions:
        raise ValueError("the plan and its two distinct step scopes must be resolved")
    return {"act": "ask", "bind": {STEP: steps, POSITION: positions},
            "ask": ["and", ["has_step", plan, STEP], ["measured", STEP, f"在{plan}中的顺位", POSITION, "位"]]}


def _rows(reply: dict, context: int, variables: set[str]) -> list[dict]:
    fields = reply.get("fields", {})
    if (reply.get("kind") != "ack" or not isinstance(fields, dict)
            or fields.get("context") != context or fields.get("state") != "bindings"):
        raise ValueError("the reply does not answer this procedure question")
    value = fields.get("value")
    rows = value.get("rows") if isinstance(value, dict) else None
    if not isinstance(rows, list):
        raise ValueError("incorrect procedure binding rows")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(binding := row.get("bind"), dict) or binding.keys() != variables:
            raise ValueError("incorrect procedure binding rows")
        if any(type(value) not in (str, int) for value in binding.values()):
            raise ValueError("invalid procedure binding value")
        key = tuple(sorted(row["bind"].items()))
        if key in seen or row.get("state") not in ("true", "false", "unknown", "both"):
            raise ValueError("duplicate or invalid procedure binding row")
        seen.add(key)
    return rows


def supported_plan(reply: dict, context: int) -> str | None:
    """Select one supported plan in the received roster when the evidence permits it."""
    rows = _rows(reply, context, {PLAN})
    if any(not _reference(row["bind"][PLAN]) for row in rows):
        raise ValueError("non-text plan reference in result")
    chosen = [row["bind"][PLAN] for row in rows if row["state"] == "true"]
    return chosen[0] if len(chosen) == 1 and not any(row["state"] == "both" for row in rows) else None


def confirmed_order(reply: dict, context: int, positions: Sequence[int]) -> tuple[str, ...] | None:
    """Read a complete, unambiguous supported order within the requested positions."""
    wanted = range(1, len(positions) + 1)
    if not positions or any(type(value) is not int for value in positions) or sorted(positions) != list(wanted):
        raise ValueError("step positions must be consecutive positive integers")
    rows = _rows(reply, context, {STEP, POSITION})
    by_position: dict[int, str] = {}
    for row in rows:
        item, index = row["bind"][STEP], row["bind"][POSITION]
        if not _reference(item) or type(index) is not int or index not in wanted:
            raise ValueError("incorrect step reference or ordinal in result")
        if row["state"] == "both":
            return None
        if row["state"] == "true":
            if index in by_position or item in by_position.values():
                return None
            by_position[index] = item
    if len(by_position) != len(positions):
        return None
    return tuple(by_position[index] for index in wanted)
