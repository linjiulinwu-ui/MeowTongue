"""Finite-domain reasoning with independent positive and negative evidence."""
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from copy import copy
from dataclasses import dataclass
from itertools import product
import operator
from typing import Any, TypeAlias

from .lexicon import Lexicon, _identifier

Scalar: TypeAlias = int | str
Atom: TypeAlias = tuple[Scalar, ...]
Proof: TypeAlias = frozenset[str] | None
Order = {"lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge}
Arithmetic = {"add": operator.add, "sub": operator.sub, "mul": operator.mul}
COUNT_CALLS = {"atleast": "count.atleast", "atmost": "count.atmost", "exactly": "count.exactly"}
COUNTING = tuple(COUNT_CALLS.values())
QUANTIFIERS = ("forall", "exists", *COUNTING)
OPEN_EXISTS = "exists.open"
Reserved = {"and", "or", "not", "implies", "iff", "eq", OPEN_EXISTS, *QUANTIFIERS, *Order}
MAX_STEPS = 100_000
MAX_RESULTS = 512
MAX_DEFINITIONS = 64
MAX_NEED_STEPS = 20_000


def _scalar(value: Any) -> bool:
    return type(value) is str or (type(value) is int and -(2**63) <= value < 2**63)


def _variable(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("?")


@dataclass(frozen=True)
class Evidence:
    yes: Proof = None
    no: Proof = None
    missing: frozenset[Atom] = frozenset()

    @property
    def state(self) -> str:
        if self.yes is not None:
            return "both" if self.no is not None else "true"
        return "false" if self.no is not None else "unknown"

    def negate(self) -> "Evidence":
        return Evidence(self.no, self.yes, self.missing)


def _all(proofs: list[Proof]) -> Proof:
    union: set[str] = set()
    for proof in proofs:
        if proof is None:
            return None
        union.update(proof)
    return frozenset(union)


def _any(proofs: list[Proof]) -> Proof:
    return next((proof for proof in proofs if proof is not None), None)


def _join(values: list[Evidence], conjunction: bool) -> Evidence:
    positives, negatives = [item.yes for item in values], [item.no for item in values]
    yes = _all(positives) if conjunction else _any(positives)
    no = _any(negatives) if conjunction else _all(negatives)
    missing = frozenset().union(*(item.missing for item in values)) if yes is None and no is None else frozenset()
    return Evidence(yes, no, missing)


def _at_least(values: list[Evidence], count: int) -> Evidence:
    if count <= 0:
        return Evidence(yes=frozenset())
    if count > len(values):
        return Evidence(no=frozenset())
    positives = [item.yes for item in values if item.yes is not None]
    negatives = [item.no for item in values if item.no is not None]
    rebuttal = len(values) - count + 1
    yes = _all(positives[:count]) if len(positives) >= count else None
    no = _all(negatives[:rebuttal]) if len(negatives) >= rebuttal else None
    missing = frozenset().union(*(item.missing for item in values)) if yes is None and no is None else frozenset()
    return Evidence(yes, no, missing)


def _count(op: str, values: list[Evidence], count: int) -> Evidence:
    if op == "count.atleast":
        return _at_least(values, count)
    ceiling = _at_least(values, count + 1).negate()
    if op == "count.atmost":
        return ceiling
    return _join([_at_least(values, count), ceiling], True)


class _BudgetExhausted(ValueError):
    pass


class _Budget:
    def __init__(self, steps: int = MAX_STEPS) -> None:
        self.steps = steps

    def use(self) -> None:
        self.steps -= 1
        if self.steps < 0:
            raise _BudgetExhausted("logic evaluation budget exhausted")


class Language:
    """A shared predicate signature and one agent's locally grounded knowledge."""

    def __init__(self, program: dict, *, lexicon: Lexicon | None = None,
                 evidence: Callable[[Atom], Proof] | None = None) -> None:
        if not isinstance(program, dict) or set(program) - {"domains", "predicates", "facts", "rules"}:
            raise ValueError("expected a logic program")
        self.domains = program.get("domains", {})
        self.predicates = program.get("predicates", {})
        self.lexicon = lexicon
        self.evidence = evidence
        self._definitions: dict[str, tuple[tuple[str, ...], list]] = {}
        if lexicon is not None:
            self.predicates = lexicon.signatures(self.predicates)
        if not isinstance(self.domains, dict) or not isinstance(self.predicates, dict):
            raise ValueError("domains and predicates must be objects")
        for name, values in self.domains.items():
            if (not isinstance(name, str) or not name.isidentifier() or not isinstance(values, list)
                    or len(values) > 64 or any(not _scalar(value) or _variable(value) for value in values)
                    or len(set(values)) != len(values)):
                raise ValueError("invalid finite domain")
        for name, arity in self.predicates.items():
            if (not isinstance(name, str) or not name.isidentifier() or name in Reserved
                    or type(arity) is not int or not 0 <= arity <= 8):
                raise ValueError("invalid predicate signature")
        self.facts: dict[tuple[bool, Atom], frozenset[str]] = {}
        self.rules: list[dict] = []
        ids: set[str] = set()
        for key in ("facts", "rules"):
            items = program.get(key, [])
            if not isinstance(items, list) or len(items) > 1024:
                raise ValueError(f"invalid {key} list")
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
                    raise ValueError("facts and rules require evidence IDs")
                ident = item["id"]
                if ident in ids or ident.startswith("premise:"):
                    raise ValueError("duplicate or reserved evidence ID")
                ids.add(ident)
                if key == "facts":
                    if set(item) != {"id", "literal"}:
                        raise ValueError("fact requires id and literal")
                    positive, atom = self._literal(item["literal"], set())
                    self.facts.setdefault((positive, atom), frozenset({ident}))
                else:
                    if set(item) != {"id", "vars", "if", "then"}:
                        raise ValueError("rule requires id, vars, if and then")
                    scope = self._bindings(item["vars"])
                    self._validate(item["if"], scope)
                    self._literal(item["then"], scope)
                    self.rules.append(item)

    def _bindings(self, bindings: Any) -> set[str]:
        if (not isinstance(bindings, dict) or len(bindings) > 8
                or any(not _variable(key) or not key[1:].isidentifier()
                       or not isinstance(domain, str) or domain not in self.domains
                       for key, domain in bindings.items())):
            raise ValueError("variables must bind to declared finite domains")
        return set(bindings)

    def _term(self, term: Any, scope: set[str]) -> None:
        if not _scalar(term) or (_variable(term) and term not in scope):
            raise ValueError("invalid or unbound term")

    def _expression(self, term: Any, scope: set[str], depth: int) -> None:
        if not isinstance(term, list):
            self._term(term, scope)
            return
        if (depth > 18 or len(term) != 3 or not isinstance(term[0], str)
                or term[0] not in Arithmetic):
            raise ValueError("invalid integer expression")
        for operand in term[1:]:
            self._expression(operand, scope, depth + 1)

    def _atom(self, form: Any, scope: set[str]) -> Atom:
        if (not isinstance(form, list) or not form or not isinstance(form[0], str)
                or self.predicates.get(form[0]) != len(form) - 1):
            raise ValueError("unknown predicate or invalid arity")
        for term in form[1:]:
            self._term(term, scope)
        return tuple(form)

    def _literal(self, form: Any, scope: set[str]) -> tuple[bool, Atom]:
        if isinstance(form, list) and len(form) == 2 and form[0] == "not":
            return False, self._atom(form[1], scope)
        return True, self._atom(form, scope)

    def _validate(self, form: Any, scope: set[str], depth: int = 0) -> None:
        if depth > 18 or not isinstance(form, list) or not form or not isinstance(form[0], str):
            raise ValueError("invalid formula")
        op, *args = form
        if op in ("and", "or", "not", "implies", "iff"):
            required = {"not": 1, "implies": 2, "iff": 2}.get(op)
            if required is not None and len(args) != required:
                raise ValueError("invalid number of operands")
            for child in args:
                self._validate(child, scope, depth + 1)
        elif op == OPEN_EXISTS:
            if (len(args) != 3 or not _variable(args[0]) or not args[0][1:].isidentifier()
                    or args[0] in scope):
                raise ValueError("open existence needs one new variable, a guard and a body")
            variable, guard, body = args
            local = scope | {variable}
            atom = self._atom(guard, local)
            if variable not in atom[1:] or atom[0] in self._definitions:
                raise ValueError("open existence guard must bind its variable in a primitive fact")
            self._validate(body, local, depth + 1)
        elif op in QUANTIFIERS:
            counting = op in COUNTING
            if counting and (len(args) != 3 or type(args[0]) is not int or not 0 <= args[0] < 2**63):
                raise ValueError("counting quantifier requires a nonnegative integer, binding and body")
            if not counting and len(args) != 2:
                raise ValueError("quantifier requires bindings and a body")
            bindings, body = args[-2:]
            local = self._bindings(bindings)
            if not local or local & scope:
                raise ValueError("quantifier must bind new variables")
            if counting and len(local) != 1:
                raise ValueError("counting quantifier requires exactly one variable")
            self._validate(body, scope | local, depth + 1)
        elif op == "eq" or op in Order:
            if len(args) != 2:
                raise ValueError("comparison requires two terms")
            for term in args:
                self._expression(term, scope, depth + 1)
        else:
            self._atom(form, scope)

    def _environments(self, bindings: dict, outer: dict, budget: _Budget) -> Iterator[dict]:
        variables = sorted(bindings)
        for values in product(*(self.domains[bindings[name]] for name in variables)):
            budget.use()
            yield outer | dict(zip(variables, values, strict=True))

    def _value(self, term: Any, env: dict, budget: _Budget) -> Scalar:
        budget.use()
        if not isinstance(term, list):
            return env.get(term, term)
        op, first, second = term
        left, right = self._value(first, env, budget), self._value(second, env, budget)
        if type(left) is not int or type(right) is not int:
            raise ValueError("arithmetic requires integers")
        result = Arithmetic[op](left, right)
        if not _scalar(result):
            raise ValueError("integer overflow")
        return result

    def _open_exists(self, variable: str, guard: list, body: list,
                     env: dict, facts: dict, budget: _Budget) -> Evidence:
        """Find one supported witness without treating the known objects as exhaustive."""
        terms = guard[1:]
        position = terms.index(variable) + 1
        missing: set[Atom] = set()
        for (positive, atom), support in facts.items():
            budget.use()
            if not positive or atom[0] != guard[0]:
                continue
            candidate = atom[position]
            local = env | {variable: candidate}
            if tuple(local.get(term, term) for term in terms) != atom[1:]:
                continue
            result = self._eval(body, local, facts, budget)
            if result.yes is not None:
                return Evidence(yes=support | result.yes)
            missing.update(result.missing)
        return Evidence(missing=frozenset(missing))

    def _eval(self, form: list, env: dict, facts: dict, budget: _Budget) -> Evidence:
        budget.use()
        op, *args = form
        if op in ("and", "or"):
            return _join([self._eval(arg, env, facts, budget) for arg in args], op == "and")
        if op == "not":
            return self._eval(args[0], env, facts, budget).negate()
        if op in ("implies", "iff"):
            left, right = (self._eval(arg, env, facts, budget) for arg in args)
            forward = _join([left.negate(), right], False)
            if op == "implies":
                return forward
            return _join([forward, _join([right.negate(), left], False)], True)
        if op == OPEN_EXISTS:
            variable, guard, body = args
            return self._open_exists(variable, guard, body, env, facts, budget)
        if op in QUANTIFIERS:
            bindings, body = args[-2:]
            values = [self._eval(body, local, facts, budget) for local in self._environments(bindings, env, budget)]
            if op in COUNTING:
                return _count(op, values, args[0])
            return _join(values, op == "forall")
        if op == "eq" or op in Order:
            left, right = (self._value(term, env, budget) for term in args)
            if op in Order and (type(left) is not int or type(right) is not int):
                raise ValueError("ordered comparison requires integers")
            result = left == right if op == "eq" else Order[op](left, right)
            return Evidence(yes=frozenset()) if result else Evidence(no=frozenset())
        values = tuple(env.get(term, term) for term in args)
        if definition := self._definitions.get(op):
            params, body = definition
            local = dict(zip(params, values, strict=True))
            return self._eval(body, local, facts, budget)
        atom = (op, *values)
        yes, no = facts.get((True, atom)), facts.get((False, atom))
        if yes is None and self.evidence is not None:
            yes = self.evidence(atom)
        return Evidence(yes, no, frozenset({atom}) if yes is None and no is None else frozenset())

    def _closure(self, premises: list[tuple[bool, Atom]], budget: _Budget) -> dict:
        facts = self.facts.copy()
        for index, handle in enumerate(premises):
            facts.setdefault(handle, frozenset({f"premise:{index}"}))
        changed = True
        while changed:
            changed = False
            for rule in self.rules:
                positive, head = self._literal(rule["then"], set(rule["vars"]))
                for env in self._environments(rule["vars"], {}, budget):
                    ground = (head[0], *(env.get(term, term) for term in head[1:]))
                    key = positive, ground
                    if key in facts:
                        continue
                    support = self._eval(rule["if"], env, facts, budget).yes
                    if support is not None:
                        facts[key] = support | {rule["id"]}
                        changed = True
        return facts

    def _validate_query(self, formula: list, variables: dict | None,
                        premises: list | None) -> tuple[dict, list[tuple[bool, Atom]]]:
        bindings = {} if variables is None else variables
        assumptions = [] if premises is None else premises
        if not isinstance(assumptions, list) or len(assumptions) > 128:
            raise ValueError("invalid premise list")
        scope = self._bindings(bindings)
        self._validate(formula, scope)
        premises = [self._literal(literal, set()) for literal in assumptions]
        if any(atom[0] in self._definitions for _, atom in premises):
            raise ValueError("temporary premises cannot assert a defined word")
        return bindings, premises

    def _definition_scope(self, definitions: list[dict]) -> "Language":
        if not isinstance(definitions, list) or not 1 <= len(definitions) <= MAX_DEFINITIONS:
            raise ValueError("invalid definition list")
        scoped = copy(self)
        scoped.predicates = self.predicates.copy()
        scoped._definitions = self._definitions.copy()
        aliases = self.lexicon.names if self.lexicon else {}
        for entry in definitions:
            if not isinstance(entry, dict) or set(entry) != {"name", "params", "body"}:
                raise ValueError("definition requires name, params and body")
            name, params, body = entry["name"], entry["params"], entry["body"]
            if not _identifier(name) or name in Reserved or name in scoped.predicates or name in aliases:
                raise ValueError("defined word conflicts with an existing word or has an invalid name")
            if (not isinstance(params, list) or len(params) > 8
                    or not all(_variable(param) and _identifier(param[1:]) for param in params)
                    or len(set(params)) != len(params)):
                raise ValueError("invalid definition parameters")
            # Only previously declared signatures are visible, so cycles and forward references fail here.
            scoped._validate(body, set(params))
            scoped.predicates[name] = len(params)
            scoped._definitions[name] = (tuple(params), body)
        return scoped

    def validate_query(self, formula: list, *, variables: dict | None = None,
                       premises: list | None = None, definitions: list[dict] | None = None) -> None:
        """Check formula, local signatures and variable scope without evaluating facts."""
        scoped = self if definitions is None else self._definition_scope(definitions)
        scoped._validate_query(formula, variables, premises)

    def ground_atoms(self, values: object, *, field: str) -> frozenset[Atom]:
        """Validate an explicit list of facts that may be sent or requested."""
        if not isinstance(values, list) or len(values) > 128:
            raise ValueError(f"{field} must list at most 128 ground atoms")
        atoms = frozenset(self._atom(value, set()) for value in values)
        if any(atom[0] in self._definitions for atom in atoms):
            raise ValueError(f"{field} must name primitive facts")
        return atoms

    def validate_definitions(self, definitions: list[dict]) -> None:
        """Check ordered definitions against this language without installing them."""
        self._definition_scope(definitions)

    def query(self, formula: list, *, variables: dict | None = None,
              premises: list | None = None, definitions: list[dict] | None = None,
              askable: frozenset[Atom] | None = None) -> dict:
        """Evaluate a sentence or enumerate bindings using private local rules."""
        if definitions is not None:
            scoped = self._definition_scope(definitions)
            try:
                return scoped.query(formula, variables=variables, premises=premises, askable=askable)
            except RecursionError as exc:
                raise ValueError("definition evaluation is nested too deeply") from exc
        bindings, assumptions = self._validate_query(formula, variables, premises)
        budget = _Budget()
        facts = self._closure(assumptions, budget)
        trace = None if askable is None else _NeedTrace(self, facts, askable)
        if not bindings:
            return self._result(self._eval(formula, {}, facts, budget), trace)
        rows = []
        for env in self._environments(bindings, {}, budget):
            if len(rows) >= MAX_RESULTS:
                raise ValueError("too many query bindings")
            rows.append({"bind": env, **self._result(self._eval(formula, env, facts, budget), trace)})
        return {"rows": rows}

    @staticmethod
    def _result(evidence: Evidence, trace: "_NeedTrace | None" = None) -> dict:
        result: dict[str, Any] = {"state": evidence.state}
        if evidence.yes is not None:
            result["support"] = sorted(evidence.yes)
        if evidence.no is not None:
            result["refute"] = sorted(evidence.no)
        missing = evidence.missing if trace is None else trace.leaves(evidence.missing)
        if missing:
            result["need"] = [list(atom) for atom in sorted(missing, key=repr)[:16]]
        return result


class _NeedTrace:
    """Trace unknown ground atoms through applicable local rule bodies."""

    def __init__(self, language: Language, facts: dict, allowed: frozenset[Atom]) -> None:
        self.language = language
        self.facts = facts
        self.allowed = allowed
        self.budget = _Budget(MAX_NEED_STEPS)
        self.by_head: dict[Scalar, list[tuple[Atom, dict]]] = defaultdict(list)
        if allowed:
            for rule in language.rules:
                _, head = language._literal(rule["then"], set(rule["vars"]))
                self.by_head[head[0]].append((head, rule))

    def _dependencies(self, atom: Atom) -> Iterator[Atom]:
        for head, rule in self.by_head.get(atom[0], []):
            self.budget.use()
            known = {}
            for term, value in zip(head[1:], atom[1:], strict=True):
                if _variable(term):
                    if value not in self.language.domains[rule["vars"][term]] or known.get(term, value) != value:
                        break
                    known[term] = value
                elif term != value:
                    break
            else:
                remaining = {key: domain for key, domain in rule["vars"].items() if key not in known}
                for env in self.language._environments(remaining, known, self.budget):
                    outcome = self.language._eval(rule["if"], env, self.facts, self.budget)
                    if outcome.state == "unknown":
                        yield from sorted(outcome.missing, key=repr)

    def leaves(self, missing: frozenset[Atom]) -> set[Atom]:
        """Return allowed requests, with cycle detection and best-effort bounded work."""
        found = set(missing & self.allowed)
        if not self.allowed or not missing or self.budget.steps < 0:
            return found
        pending = deque(sorted(missing - found, key=repr))
        seen = set(missing)
        try:
            while pending:
                atom = pending.popleft()
                self.budget.use()
                for neighbor in self._dependencies(atom):
                    if neighbor in self.allowed:
                        found.add(neighbor)
                    elif neighbor not in seen:
                        seen.add(neighbor)
                        pending.append(neighbor)
        except _BudgetExhausted:
            pass
        return found
