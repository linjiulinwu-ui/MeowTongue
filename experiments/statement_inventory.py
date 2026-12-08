"""Count refund lines in a pinned statement and preserve open-world lower bounds."""

from collections.abc import Callable
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__, logic
from experiments.issued_scope import same_roster, verified_issuance

DOMAIN = "statement_lines"
REFUND = "发行账单退款分录"
CLASSIFICATIONS = {"refund", "other", "unknown"}
DOMAIN_LIMIT = 64


def question(version: str, count: int, *, operator: str = "count.exactly") -> list:
    return [operator, count, {"?line": DOMAIN},
            ["and", ["listed_in", "?line", version], ["instance_of", "?line", REFUND]]]


def _valid_line(line: object, version: str) -> bool:
    return (isinstance(line, dict)
            and line.get("issued_version") == version
            and isinstance(line.get("id"), str) and line["id"].strip() == line["id"]
            and bool(line["id"]) and not line["id"].startswith("?")
            and isinstance(line.get("category"), str) and line["category"] in CLASSIFICATIONS)


def _issued_lines(issued: dict) -> list[dict] | None:
    pages = issued.get("pages")
    expected = issued.get("total_pages")
    total_lines = issued.get("total_lines")
    if (type(expected) is not int or expected < 1 or not isinstance(pages, list) or len(pages) != expected
            or type(total_lines) is not int or total_lines < 0):
        return None
    numbers = []
    lines = []
    for page in pages:
        if (not isinstance(page, dict) or type(page.get("page")) is not int
                or not isinstance(page.get("lines"), list)
                or not all(_valid_line(line, issued["issued_version"]) for line in page["lines"])):
            return None
        numbers.append(page["page"])
        lines.extend(page["lines"])
    if sorted(numbers) != list(range(1, expected + 1)) or len({entry["id"] for entry in lines}) != len(lines):
        return None
    if len(lines) != total_lines:
        return None
    return lines


def _facts(version: str, lines: list[dict]) -> list[dict]:
    atoms = []
    for line in lines:
        category = line["category"]
        atoms.append(["listed_in", line["id"], version])
        refund = ["instance_of", line["id"], REFUND]
        if category != "unknown":
            atoms.append(refund if category == "refund" else ["not", refund])
    return [{"id": f"issuer-line:{i}", "literal": atom} for i, atom in enumerate(atoms, 1)]


def assess(version: str, count: int, members: list[str], statement: bytes | None,
           statement_pins: dict[str, str], receive: Callable) -> dict:
    """Use the statement version's complete line scope, independent of the shared list."""
    issued = verified_issuance(version, statement, statement_pins)
    lines = None if issued is None else _issued_lines(issued)
    if lines is None:
        return {"state": "unknown", "reason": "statement-not-verified"}
    if len(lines) > DOMAIN_LIMIT:
        return {"state": "unknown", "reason": "statement-scope-too-large"}
    if not same_roster(members, [row["id"] for row in lines]):
        return {"state": "unknown", "reason": "scope-membership-mismatch"}
    formula = question(version, count)
    domains = {DOMAIN: members}
    facts = _facts(version, lines)
    receipt = receive({"act": "assert", "claim": formula}, [], domains)
    if receipt["value"] != {"act": "assert"} or receipt["state"] != "received":
        raise ValueError("a statement count must receive only a speech-act acknowledgement")
    reply = receive({"act": "ask", "ask": formula}, facts, domains)
    return {"state": reply["state"], "reason": "issued-statement", "facts": facts,
            "receipt": receipt, "reply": reply}


def _receipt_refunds(version: str, receipts: bytes | None, receipt_pins: dict[str, str]
                     ) -> tuple[dict[str, dict], list[str]] | None:
    bundle = verified_issuance(version, receipts, receipt_pins)
    lines = None if bundle is None else bundle.get("received_lines")
    if not isinstance(lines, list) or not all(_valid_line(line, version) for line in lines):
        return None
    # Canonical issuer line IDs survive repeated receipts and shared transaction IDs.
    positive = {row["id"]: row for row in lines if row["category"] == "refund"}
    refuted = {row["id"] for row in lines if row["category"] == "other"}
    disputed = sorted(positive.keys() & refuted)
    return {ident: row for ident, row in positive.items() if ident not in refuted}, disputed


def partial(version: str, count: int, receipts: bytes | None, receipt_pins: dict[str, str],
            receive: Callable) -> dict:
    """Derive a lower bound from locally verified distinct line identities."""
    verified = _receipt_refunds(version, receipts, receipt_pins)
    if verified is None:
        return {"minimum": None, "at_least_state": "unknown", "exact_state": "unknown"}
    positive, disputed = verified
    minimum = len(positive)
    answers = {}
    for name, threshold in (("at_least", count), ("above_claim", count + 1)):
        if not 0 <= threshold <= min(minimum, DOMAIN_LIMIT):
            continue
        observed = sorted(positive)[:threshold]
        facts = _facts(version, [positive[ident] for ident in observed])
        reply = receive({"act": "ask", "ask": question(version, threshold, operator="count.atleast")},
                        facts, {DOMAIN: observed})
        if reply["state"] != "true":
            raise ValueError("verified positive witnesses failed to support the lower bound")
        answers[name] = {"domains": {DOMAIN: observed}, "facts": facts, "reply": reply}
    return {"minimum": minimum, "at_least_state": "true" if "at_least" in answers else "unknown",
            "exact_state": "false" if "above_claim" in answers else "unknown",
            "disputed_lines": disputed, "answers": answers}


def extra_question(version: str, known: list[str]) -> list:
    """Ask about another qualifying line without declaring a complete roster."""
    return [logic.OPEN_EXISTS, "?extra", ["listed_in", "?extra", version],
            ["and", ["instance_of", "?extra", REFUND], *(["differs_from", "?extra", ident] for ident in known)]]


def extra_facts(version: str, known: list[str], receipts: bytes, receipt_pins: dict[str, str]) -> list[dict]:
    verified = _receipt_refunds(version, receipts, receipt_pins)
    if verified is None:
        return []
    positive, _ = verified
    if len(known) != len(set(known)) or not set(known) <= positive.keys():
        return []
    extra = min(positive.keys() - set(known), default=None)
    if extra is None:
        return []
    return [*_facts(version, [positive[extra]]), *(
        {"id": f"issuer-distinct:1-{n}", "literal": ["differs_from", extra, ident]}
        for n, ident in enumerate(known, 1)
    )]


def _bytes(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")


def run(source: dict, receive: Callable) -> dict:
    if source["id"] != "04-03" or source["text"] != "账单里有五笔退款。":
        raise ValueError("the frozen statement count changed")
    version = "银行账单B17/v3"
    count = 5
    base = [{"id": f"B17-v3/第{i:02}行", "issued_version": version, "category": "refund" if i <= 5 else "other",
             "transaction": "同一笔原交易", "amount_cents": -300 if i % 2 else 250}
            for i in range(1, 9)]
    members = [row["id"] for row in base]
    def category_at(index: int, category: str) -> list[dict]:
        return [{**row, "category": category} if i == index else row for i, row in enumerate(base)]

    def issue(rows: list[dict], revision: str = version) -> bytes:
        return _bytes({"issued_version": revision, "total_pages": 2, "total_lines": len(rows),
                       "pages": [{"page": 1, "lines": rows[:4]}, {"page": 2, "lines": rows[4:]}]})

    equal = issue(base)
    six = issue(category_at(5, "refund"))
    four = issue(category_at(4, "other"))
    unclassified = issue(category_at(5, "unknown"))
    duplicate = issue(base[:7] + [{**base[1], "category": "other"}])
    old = issue(base, "银行账单B17/v2")
    mixed = issue(base[:4] + [{**base[4], "issued_version": "银行账单B17/v2"}] + base[5:])
    omitted = _bytes({"issued_version": version, "total_pages": 2, "total_lines": len(base),
                      "pages": [{"page": 1, "lines": base[:4]}]})
    repeated_page = _bytes({"issued_version": version, "total_pages": 2, "total_lines": len(base),
                            "pages": [{"page": 1, "lines": base[:4]}, {"page": 1, "lines": base[4:]}]})
    missing_line = _bytes({"issued_version": version, "total_pages": 2, "total_lines": len(base),
                           "pages": [{"page": 1, "lines": base[:4]}, {"page": 2, "lines": base[5:]}]})
    worlds = {
        "five-formal-refunds-with-same-original-transaction": (members, equal, equal, "true"),
        "six-formal-refunds": (members, six, six, "false"),
        "four-formal-refunds": (members, four, four, "false"),
        "one-additional-line-has-no-classification": (members, unclassified, unclassified, "unknown"),
        "joint-shortlist-of-five-omits-sixth-refund": (members[:5], six, six, "unknown"),
        "joint-shortlist-of-four-omits-fifth-refund": (members[:4], equal, equal, "unknown"),
        "issued-pdf-missing-page-two": (members[:4], omitted, omitted, "unknown"),
        "issued-pdf-missing-one-line": (members[:4] + members[5:], missing_line, missing_line, "unknown"),
        "two-pages-have-the-same-number": (members, repeated_page, repeated_page, "unknown"),
        "same-line-cannot-fill-two-inventory-slots": (members[:7] + [members[1]], duplicate, duplicate, "unknown"),
        "archived-two-pages-from-another-revision": (members, old, old, "unknown"),
        "one-line-imported-from-another-revision": (members, mixed, mixed, "unknown"),
        "report-replaced-after-issuer-pin": (members, equal, six, "unknown"),
        "untrusted-forwarded-copy": (members, equal, None, "unknown"),
    }
    trials = {}
    for name, (scope, candidate, pinned, wanted) in worlds.items():
        pins = {} if pinned is None else {version: sha256(pinned).hexdigest()}
        result = assess(version, count, scope, candidate, pins, receive)
        if result["state"] != wanted:
            raise ValueError(f"incorrect scoped statement result: {name}")
        trials[name] = {"members": scope, "candidate": candidate.decode(), "local_pins": pins,
                        "expected": wanted, "result": result}

    witnesses = {
        "four-distinct-and-two-duplicates": (base[:4] + base[:2], version, True, (4, "unknown", "unknown")),
        "five-distinct-do-not-prove-exactly-five": (base[:5], version, True, (5, "true", "unknown")),
        "six-distinct-refute-exactly-five": (category_at(5, "refund")[:6], version, True, (6, "true", "false")),
        "ordinary-negative-amount-is-no-refund": (base[:6] + [base[6]], version, True, (5, "true", "unknown")),
        "six-rows-from-another-version": (category_at(5, "refund")[:6], "银行账单B17/v2", True,
                                          (None, "unknown", "unknown")),
        "sixth-receipt-belongs-to-another-version": (
            base[:5] + [{**base[5], "category": "refund", "issued_version": "银行账单B17/v2"}],
            version, True, (None, "unknown", "unknown")),
        "conflicting-classifications-withhold-sixth-refund": (
            category_at(5, "refund")[:6] + [base[5]], version, True, (5, "true", "unknown")),
        "six-lines-from-untrusted-copy": (category_at(5, "refund")[:6], version, False,
                                         (None, "unknown", "unknown")),
    }
    lower_bounds = {}
    for name, (rows, revision, trusted, wanted) in witnesses.items():
        receipt = _bytes({"issued_version": revision, "received_lines": rows})
        pins = {version: sha256(receipt).hexdigest()} if trusted else {}
        result = partial(version, count, receipt, pins, receive)
        actual = (result["minimum"], result["at_least_state"], result["exact_state"])
        if actual != wanted:
            raise ValueError(f"incorrect open lower bound: {name}, {actual}")
        lower_bounds[name] = {"candidate": receipt.decode(), "local_pins": pins, "expected": wanted, "result": result}
    return {"id": source["id"], "text": source["text"], "issued_version": version, "threshold": count,
            "statement": {"act": "assert", "claim": question(version, count)},
            "trials": trials, "lower_bounds": lower_bounds}


def main() -> None:
    from experiments.language_progress import _received

    source = (ROOT / "data/coverage/corpus.jsonl").read_bytes()
    frozen = next(row for row in map(json.loads, source.splitlines()) if row["id"] == "04-03")
    audit = run(frozen, _received)
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine and constructed issuer archives", "model_tokens": None,
              "command": ["python", "experiments/statement_inventory.py"], "corpus_sha256": sha256(source).hexdigest(),
              **audit}
    (ROOT / "experiments/results/statement-inventory-dev83.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(audit['trials'])} issued-statement states and {len(audit['lower_bounds'])} lower bounds.")


if __name__ == "__main__":
    main()
