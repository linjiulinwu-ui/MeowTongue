"""Compile readable logic expressions into the portable AWLP logic tree."""
import ast
import keyword
import unicodedata

from . import codec
from .lexicon import FIELD, Lexicon
from .logic import COUNT_CALLS, OPEN_EXISTS, Reserved
from .logic_exchange import ACTION, LEXICAL_ACTION

_COMPARISONS = {
    ast.Eq: "eq", ast.NotEq: "eq", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge",
}
_ARITHMETIC = {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul"}


def _premise(text: str, lexicon: Lexicon | None) -> list:
    formula = _formula(_syntax(text), frozenset(), lexicon)
    atom = formula[1] if formula[0] == "not" else formula
    if atom[0] in Reserved:
        raise ValueError("a premise must be one fact or its negation")
    return formula


def _syntax(text: str) -> ast.expr:
    if not text.strip() or len(text.encode("utf-8")) > codec.LIMIT:
        raise ValueError("expected a nonempty logic expression of up to 8192 UTF-8 bytes")
    try:
        return ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid logic syntax") from exc


def premise_expressions(text: str) -> list[str]:
    """Separate a conjunction into premise expressions in source order."""
    def conjuncts(node: ast.expr) -> list[ast.expr]:
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And):
            return [part for child in node.values for part in conjuncts(child)]
        return [node]

    formula = _syntax(text)
    parts = conjuncts(formula)
    return [text] if len(parts) == 1 else [ast.unparse(part) for part in parts]


def _integer(node: ast.expr) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) is int):
        return -node.operand.value
    return None


def _term(node: ast.expr, scope: frozenset[str], depth: int, *, arithmetic: bool) -> object:
    if depth > 18:
        raise ValueError("logic expression is nested too deeply")
    if isinstance(node, ast.Name):
        return "?" + node.id if node.id in scope else node.id
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and not node.value.startswith("?"):
        return node.value
    integer = _integer(node)
    if integer is not None and -(2**63) <= integer < 2**63:
        return integer
    if arithmetic and isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        return [_ARITHMETIC[type(node.op)], _term(node.left, scope, depth + 1, arithmetic=True),
                _term(node.right, scope, depth + 1, arithmetic=True)]
    raise ValueError("expected a name, quoted string or signed 64-bit integer")


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    raise ValueError("quantifiers need a variable name and a domain name")


def _is_formula(node: ast.expr) -> bool:
    return (isinstance(node, (ast.Call, ast.Compare, ast.BoolOp))
            or isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not))


def _formula(node: ast.expr, scope: frozenset[str], lexicon: Lexicon | None, depth: int = 0) -> list:
    if depth > 18:
        raise ValueError("logic expression is nested too deeply")

    if isinstance(node, ast.BoolOp):
        operator = "and" if isinstance(node.op, ast.And) else "or"
        return [operator, *(_formula(child, scope, lexicon, depth + 1) for child in node.values)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return ["not", _formula(node.operand, scope, lexicon, depth + 1)]
    if isinstance(node, ast.Compare):
        terms = [_term(child, scope, depth + 1, arithmetic=True)
                 for child in [node.left, *node.comparators]]
        comparisons = []
        for op, left, right in zip(node.ops, terms[:-1], terms[1:], strict=True):
            if type(op) not in _COMPARISONS:
                raise ValueError("unsupported comparison")
            comparison = [_COMPARISONS[type(op)], left, right]
            comparisons.append(["not", comparison] if isinstance(op, ast.NotEq) else comparison)
        return comparisons[0] if len(comparisons) == 1 else ["and", *comparisons]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name, args = node.func.id, node.args
        if name in COUNT_CALLS and len(args) == 4 and not node.keywords and _is_formula(args[3]):
            count, variable, domain = _integer(args[0]), _name(args[1]), _name(args[2])
            if count is None or not 0 <= count < 2**63:
                raise ValueError("expected a nonnegative integer count")
            if variable in scope:
                raise ValueError("counting quantifier must introduce a new variable")
            body = _formula(args[3], scope | {variable}, lexicon, depth + 1)
            return [COUNT_CALLS[name], count, {"?" + variable: domain}, body]
        if name in {"forall", "exists"} and len(args) == 3 and not node.keywords:
            variable, domain = _name(args[0]), _name(args[1])
            if variable in scope:
                raise ValueError("quantifier must introduce a new variable")
            return [name, {"?" + variable: domain}, _formula(args[2], scope | {variable}, lexicon, depth + 1)]
        if name == "exists_open" and len(args) == 3 and not node.keywords:
            variable = _name(args[0])
            if variable in scope:
                raise ValueError("open existence must introduce a new variable")
            local = scope | {variable}
            children = [_formula(child, local, lexicon, depth + 1) for child in args[1:]]
            return [OPEN_EXISTS, "?" + variable, *children]
        if name in {"implies", "iff"} and len(args) == 2 and not node.keywords:
            return [name, *(_formula(child, scope, lexicon, depth + 1) for child in args)]
        word = lexicon.names.get(name) if lexicon else None
        if word and node.keywords:
            roles = {entry.arg: entry.value for entry in node.keywords}
            if args or len(roles) != len(node.keywords) or set(roles) != set(word.roles):
                raise ValueError(f"{name} requires exactly these roles: {', '.join(word.roles)}")
            args = [roles[role] for role in word.roles]
        elif node.keywords:
            raise ValueError("named roles need a word from the shared lexicon")
        if word and len(args) != len(word.roles):
            raise ValueError(f"{name} requires {len(word.roles)} arguments")
        if name not in Reserved and len(args) <= 8:
            name = word.name if word else name
            return [name, *(_term(child, scope, depth + 1, arithmetic=False) for child in args)]
    raise ValueError("expected a predicate, quantifier or logical expression")


def sentence(text: str, *, lexicon: Lexicon | None = None) -> list:
    """Compile a closed formula without naming the receiver's private facts."""
    return _formula(_syntax(text), frozenset(), lexicon)


def question(
    text: str,
    ident: int,
    *,
    bind: dict[str, str] | None = None,
    premises: list[str] | None = None,
    context: int | None = None,
    lexicon: Lexicon | None = None,
    definitions: list[dict] | None = None,
) -> codec.Message:
    """Build a question without requiring the receiver's private knowledge."""
    bind = {} if bind is None else bind
    if len(bind) > 8 or any(
        not name.isidentifier() or keyword.iskeyword(name)
        or name != unicodedata.normalize("NFKC", name) or not domain.isidentifier()
        for name, domain in bind.items()
    ):
        raise ValueError("use variable=domain for up to eight bindings")
    query = {"ask": _formula(_syntax(text), frozenset(bind), lexicon)}
    if bind:
        query["bind"] = {"?" + name: domain for name, domain in bind.items()}
    if premises:
        query["with"] = [_premise(premise, lexicon) for premise in premises]
    if definitions is not None:
        if not isinstance(definitions, list) or not definitions:
            raise ValueError("expected a nonempty definition list")
        query["define"] = definitions
    fields = {"action": LEXICAL_ACTION if lexicon is not None else ACTION, "value": query}
    if context is not None:
        fields["context"] = context
    if lexicon is not None:
        fields[FIELD] = lexicon.fingerprint
    packet = dict(version=1, id=ident, kind="request", fields=fields)
    codec.encode(packet)
    return packet
