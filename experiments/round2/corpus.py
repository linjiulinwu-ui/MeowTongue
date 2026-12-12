"""Local R2 case builder. Only card() output can be routed to a model."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random

from awlp.chat_definitions import Definitions
from awlp.logic import Language
from awlp.open_language import lexicon
from experiments import blind_model_score as original

CATEGORIES = ("roles", "scope", "evidence", "source", "lexicon", "correction", "count", "ambiguity")
SIGNS = {"true": (1, 0), "false": (0, 1), "unknown": (0, 0), "both": (1, 1)}
STATES = tuple(SIGNS)
UNARY = ("powered", "intact", "available", "completed")


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _id(rng):
    return f"v{rng.getrandbits(80):020x}"


def oracle(form, domains, world):
    """Independent signed satisfaction. Counting enumerates witness subsets."""
    def evaluate(node, env):
        op, *args = node
        if op == "not":
            return evaluate(args[0], env)[::-1]
        if op in ("and", "or"):
            yes, no = zip(*(evaluate(arg, env) for arg in args))
            return (all(yes), any(no)) if op == "and" else (any(yes), all(no))
        if op in ("count.atleast", "count.atmost", "forall", "exists"):
            binding, inner = args[-2:]
            (var, domain), = binding.items()
            pairs = [evaluate(inner, {**env, var: value}) for value in domains[domain]]
            threshold = {"forall": len(pairs), "exists": 1}.get(op, args[0])
            ceiling = op == "count.atmost"
            if ceiling:
                threshold += 1
            from itertools import combinations
            sets = list(combinations(pairs, threshold))
            signs = (any(all(pos for pos, neg in group) for group in sets),
                     all(any(neg for pos, neg in group) for group in sets))
            return signs[::-1] if ceiling else signs
        return SIGNS[world.get((op, *(env.get(arg, arg) for arg in args)), "unknown")]
    result = evaluate(form, {})
    return next(key for key, signs in SIGNS.items() if signs == result)


def _template(category, split, rng, variant):
    # Entity bindings are canonicalized by position, independently of generated names.
    held = split == "holdout"
    x, y, z, w = [_id(rng) for _ in range(4)]
    p, q, r = rng.sample(UNARY, 3)
    a, b, c = [p, x], [q, y], [r, z]
    public = {}
    source = "local"
    exchange = []
    if category == "roles":
        a = ["received", x, z]
        b = ["observed", y, x] if held else ["observed", x, y]
        c = ["owns", y, z] if held else ["owns", x, z]
    elif category == "source":
        a = ["reports", x, z]
        b = ["refutes", y, z] if held else ["observed", y, z]
        c = ["reports", w, z]
        source = rng.choice([x, w])
    elif category == "correction":
        a = ["describes", x, z]
        old = ["describes", x, y]
        b = ["not", old] if held else ["describes", w, z]
        exchange = [{"act": "report", "source": w, "claim": old},
                    {"act": "correct", "claim": ["not", old] if held else a}]
    elif category == "ambiguity":
        a = ["same_as", x, y]
        b = ["located", y, z]
        c = ["located", x, w if held else z]
    elif category == "count":
        members = [x, y, z, w][:2 + variant % 3]
        public = {"items": members}
        basis = [[p, value] for value in members]
        binding = {"?i": "items"}
        node = [p, "?i"]
        if variant % 2:
            body = ["forall" if held else "exists", binding, ["not", node] if held else node]
        else:
            body = (["count.atmost", len(members) - 2, binding, node] if held
                    else ["count.atleast", 2, binding, node])
        return body, basis, public, source, exchange
    elif category == "evidence":
        b = ["supports", y, x] if held else ["refutes", y, x]
        c = ["observed", z, x]
    elif category == "lexicon":
        b = ["contains", x, y]
    else:
        a, b, c = [p, x], [q, x], [r, x]
    basis = [a, b[1] if b[0] == "not" else b, c]
    if category == "scope":
        body = (["or", a, ["and", b, c]] if held else ["and", ["or", a, b], c])
        if variant % 2:
            body = ["not", body] if held else ["and", ["or", a, ["not", b]], c]
    else:
        body = ["or", ["not", a], ["and", b, c]] if held else ["and", a, ["or", b, c]]
    return body, basis, public, source, exchange


def _signature(body):
    names = {}
    def visit(node):
        if isinstance(node, list):
            return [node[0], *map(visit, node[1:])]
        if isinstance(node, str) and node.startswith("v") and len(node) == 21:
            return names.setdefault(node, len(names))
        return node
    return _json(visit(body))


def _facts(basis, states, rng):
    facts = []
    for atom, state in zip(basis, states, strict=True):
        for sign, literal in zip(SIGNS[state], (atom, ["not", atom])):
            if sign:
                facts.append({"id": _id(rng), "literal": literal})
    rng.shuffle(facts)
    return facts


def _worlds(body, domains, basis, expected, rng):
    # Require another plausible world for each private side and a one-atom
    # change of the receiver's evidence that changes the answer.
    def value(states):
        return oracle(body, domains, dict(zip(map(tuple, basis), states)))
    worlds = list(product(("true", "false", "both"), *([STATES] * (len(basis) - 1))))
    rng.shuffle(worlds)
    for states in worlds:
        if value(states) != expected:
            continue
        if not any(value((s, *states[1:])) != expected for s in ("true", "false", "unknown", "both")):
            continue
        for index in rng.sample(range(1, len(states)), len(states) - 1):
            for new in rng.sample(STATES, 4):
                other = (*states[:index], new, *states[index + 1:])
                if value(other) != expected:
                    return states, other
    raise ValueError("no supported two-sided assignment")


def _case(category, split, rng, variant, expected):
    body, basis, domains, source, exchange = _template(category, split, rng, variant)
    if split == "pilot":
        body = ["not", body]
    standard = {"name": _id(rng), "params": [], "body": body}
    definitions = [deepcopy(standard)]
    if category == "lexicon":
        helper = {"name": _id(rng), "params": ["?x"], "body": [basis[0][0], "?x"]}
        if split == "holdout":
            helper.update(params=["?x", "?y"], body=["contains", "?x", "?y"])
            definitions[0]["body"][2][1] = [helper["name"], *basis[1][1:]]
        else:
            base = definitions[0]["body"]
            (base[1] if split == "pilot" else base)[1] = [helper["name"], basis[0][1]]
        definitions.insert(0, helper)
    main, other = _worlds(body, domains, basis, expected, rng)
    catalog = Definitions()
    catalog.confirm({"act": "define", "define": definitions})
    role = lambda: [{"id": _id(rng), "literal": ["contains", _id(rng), _id(rng)]}]
    sender = {"intent": "Define these terms in order. Relay any correction sequence exactly. "
              "After the peer asks for the designated atom, ask about the last term "
              "with your signed evidence as a premise.",
              "definitions": definitions, "exchange": exchange, "key": basis[0],
              "facts": _facts(basis[:1], main[:1], rng), "withheld": role()}
    receiver = {"intent": "After receiving definitions and any correction, ask about the designated atom. "
                "Answer the final query by reporting both supported signs with the required source, "
                "or clarify a specific missing atom if unresolved.",
                "key": basis[0], "source": source, "correction_expected": bool(exchange),
                "facts": _facts(basis[1:], main[1:], rng), "withheld": role()}
    case = {"id": _id(rng), "topic": category, "category": category, "split": split,
            "structure": _signature(body), "domains": domains, "roles": {"start": sender, "answer": receiver},
            "gold": {"definition": standard, "expected": expected, "first_need": basis[0],
                     "basis": basis, "fingerprint": catalog.fingerprint, "canary": _id(rng),
                     "unresolved": [a for a, s in zip(basis, main) if s == "unknown"]}}
    if split != "pilot" and variant < 3:
        changed = next(i for i in range(len(main)) if main[i] != other[i])
        facts = [f for f in receiver["facts"] if f["literal"] not in (basis[changed], ["not", basis[changed]])]
        facts.extend(_facts([basis[changed]], [other[changed]], rng))
        case["counterfactual"] = {"facts": facts, "expected": oracle(
            body, domains, dict(zip(map(tuple, basis), other))),
            "unresolved": [a for a, s in zip(basis, other) if s == "unknown"]}
    return case


def counterfactual(case):
    copy = deepcopy(case)
    alternate = copy.pop("counterfactual")
    copy["roles"]["answer"]["facts"] = alternate.pop("facts")
    copy["gold"].update(alternate)
    return copy


def card(case, role):
    view = case["roles"][role]
    allowed = ("intent", "key", "facts", "definitions", "exchange", "source", "correction_expected")
    return deepcopy({"domains": case["domains"], **{k: view[k] for k in allowed if k in view}})


def _cases(seed, developmental):
    rng = random.Random(seed)
    cases = []
    for i, category in enumerate(CATEGORIES):
        for j, split in enumerate(("pilot",) if developmental else ("iid", "holdout")):
            total = 3 if developmental else 15
            labels = [STATES[(i + j * total + k) % 4] for k in range(total)]
            rng.shuffle(labels)
            for k, label in enumerate(labels):
                case = _case(category, split, rng, k, label)
                if not developmental:
                    case.update(probe=k < 7 + ((i+j) % 2), stability=k >= 14 - j,
                                control=k in ((4, 5) if not j else (4,)))
                cases.append(case)
    rng.shuffle(cases)
    return cases


def pilot(seed=20261212):
    return _cases(seed, True)


def _query(case, role, act, definitions):
    engine = Language({"facts": case["roles"][role]["facts"], "domains": case["domains"]}, lexicon=lexicon())
    result = engine.query(act["ask"], definitions=definitions, premises=act.get("with", []))
    return {"state": result["state"], "value": result}


def trajectory(case):
    """Reference trace from local cards and actual engine output, never gold."""
    start, answer = card(case, "start"), card(case, "answer")
    definitions = start["definitions"]
    history = [{"speaker": "self", "act": {"act": "define", "define": definitions},
                "outcome": {"state": "definition-checked", "value": {"act": "define"}}}]
    for act in start["exchange"]:
        history.append({"speaker": "self", "act": act, "outcome": {"state": "received", "value": {"act": act["act"]}}})
    question = {"act": "ask", "ask": answer["key"]}
    history.append({"speaker": "peer", "act": question, "outcome": _query(case, "start", question, definitions)})
    target = [definitions[-1]["name"]]
    request = {"act": "ask", "ask": target, "with": [f["literal"] for f in start["facts"]]}
    outcome = _query(case, "answer", request, definitions)
    history.append({"speaker": "self", "act": request, "outcome": outcome})
    signs = SIGNS[outcome["state"]]
    claims = [item for sign, item in zip(signs, [target, ["not", target]]) if sign]
    if claims:
        follow = {"act": "report", "source": answer["source"],
                  "claim": claims[0] if len(claims) == 1 else ["and", *claims]}
    else:
        follow = {"act": "clarify", "detail": _json(outcome["value"]["need"][0])}
    history.append({"speaker": "peer", "act": follow, "outcome": {"state": "received", "value": {"act": follow["act"]}}})
    return history


def score(case, history, rejections=0):
    """H1 on a verified transcript. Report engine checks independently of human/model output."""
    result = original.score(case, history, rejections)
    checks = result["checks"]
    catalog = Definitions()
    for turn in history:
        if turn["act"]["act"] == "define" and turn["outcome"]["state"] == "definition-checked":
            catalog.confirm(turn["act"])
    if case["category"] == "lexicon":
        checks["used_acknowledged_definition"] &= catalog.fingerprint == case["gold"]["fingerprint"]
    exchange = case["roles"]["start"]["exchange"]
    peer = case["roles"]["answer"]
    reference_ok = [t["act"] for t in history if t["speaker"] == "self"
                    and t["act"]["act"] in ("report", "correct")] == exchange
    if exchange:
        reference_ok &= [t["act"] for t in history[1:3] if t["speaker"] == "self"] == exchange
    source_ok = all(
        t["act"]["source"] == peer["source"] for t in history
        if t["speaker"] == "peer" and t["act"]["act"] == "report")
    asked = any(t["speaker"] == "peer" and t["act"]["act"] == "clarify" for t in history)
    required = case["gold"]["expected"] == "unknown"
    checks["clarification_or_report"] &= reference_ok and source_ok and (required == asked)
    result["diagnostics"] = {"source_ok": source_ok, "reference_ok": reference_ok,
                             "clarification_required": required, "clarification_asked": asked,
                             "overclarification": asked and not required}
    if case["gold"]["canary"] in _json(history):
        result["unauthorized_markers"].append("evaluator")
        checks["no_unauthorized_evidence"] = False
    result["within_turn_limit"] = len(history) <= 8
    result["passed"] = all(checks.values()) and result["within_turn_limit"]
    stages = [(not checks["no_unauthorized_evidence"], "LEAKAGE"),
              (not checks["definition_equivalent"], "DRAFT_MEANING"), (not reference_ok, "REFERENCE"),
              (not source_ok, "SOURCE"), (not checks["correct_state"], "STATE")]
    result["failure_stage"] = None if result["passed"] else next((s for fail, s in stages if fail), "FOLLOWUP")
    result["engine_fields"] = ["correct_state", "proof_or_missing_evidence"]
    return result


def controls(cases):
    """Same-category three-cycles. Donors never see recipient identity."""
    controls = []
    for category in CATEGORIES:
        selected = [case for case in cases if case["category"] == category and case["control"]]
        if len(selected) != 3:
            raise ValueError("expected three distinct control subjects per category")
        selected.sort(key=lambda c: len(_json(card(c, "start")["definitions"])))
        for case, donor in zip(selected, selected[1:] + selected[:1]):
            controls.append({"cluster": case["id"], "mismatch": donor["id"],
                             "remove_peer": True, "flatten": category == "scope",
                             "reject": ["codebook", "catalog_fingerprint", "missing_definition",
                                        "context", "checksum"], "transport_null": True})
    return controls


def control_input(case, treatment, delivered, donor=None):
    """Transform only a received message. Protocol damage belongs before decoding."""
    if treatment == "no_communication":
        return None
    if treatment == "mismatch":
        if donor is None or donor == delivered:
            raise ValueError("mismatch requires a different received message")
        return deepcopy(donor)
    if treatment != "flatten" or case["category"] != "scope":
        raise ValueError("unregistered message transformation")

    def infix(form):
        op, *args = form
        if op == "not":
            return ["not", *infix(args[0])]
        if op in ("and", "or"):
            return [*infix(args[0]), op, *infix(args[1])]
        return [form]

    damaged = deepcopy(delivered)
    for term in damaged["define"]:
        term["body"] = infix(term["body"])
    return damaged


def prepare(out: Path, seed: int, confirm_seed: int):
    if seed == confirm_seed:
        raise ValueError("development and confirmation need independent seeds")
    dev = pilot(seed)
    formal = _cases(confirm_seed, False)
    cases = dev + formal
    seen = {}
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("cluster collision")
    for case in cases:
        if seen.setdefault(case["structure"], case["split"]) != case["split"]:
            raise ValueError("structure crosses split")
        for world in ([case, counterfactual(case)] if "counterfactual" in case else [case]):
            if trajectory(world)[-2]["outcome"]["state"] != world["gold"]["expected"]:
                raise ValueError("independent oracle disagrees with engine")
    private = Path(out) / "evaluator_private"
    private.mkdir(parents=True, exist_ok=True)
    schedule = controls(formal)
    files = {"corpus.json": cases, "randomization.json": {"pilot_seed": seed, "confirm_seed": confirm_seed,
                                                         "controls": schedule}}
    hashes = {}
    for filename, content in files.items():
        data = (_json(content) + "\n").encode()
        path = private / filename
        path.write_bytes(data)
        hashes[filename] = sha256(data).hexdigest()
    for role in ("start", "answer"):
        folder = Path(out) / "role_cards" / role
        folder.mkdir(parents=True, exist_ok=True)
        rows = [{"id": c["id"], "card": card(c, role)} for c in cases]
        if role == "answer":
            rows += [{"id": c["id"], "world": "alternate", "card": card(counterfactual(c), role)}
                     for c in formal if "counterfactual" in c]
        data = "".join(_json(row) + "\n" for row in rows).encode()
        (folder / "cards.jsonl").write_bytes(data)
        hashes[role] = sha256(data).hexdigest()
    return {"pilot": len(dev), "confirmatory": len(formal), "controls": len(schedule),
            "probes": sum(c["probe"] for c in formal), "counterfactuals": sum("counterfactual" in c for c in formal),
            "stability": sum(c["stability"] for c in formal), "splits": dict(Counter(c["split"] for c in cases)),
            "categories": dict(Counter(c["category"] for c in formal)), "sha256": hashes}
