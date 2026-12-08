"""Evaluate an exact annex count only against the receiver's issued registry."""

from collections.abc import Callable
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.issued_scope import same_roster, verified_issuance

DOMAIN = "annexes"
KIND = "正式纳入的协议附件单元"


def question(version: str, count: int) -> list:
    return ["count.exactly", count, {"?annex": DOMAIN},
            ["and", ["part_of", "?annex", version], ["instance_of", "?annex", KIND]]]


def assess(version: str, count: int, members: list[str], registry: bytes | None,
           issued_registry_digests: dict[str, str], *, receive: Callable | None = None) -> dict:
    """Use only local issuance pins for coverage, with one canonical ID per annex."""
    pending = {"state": "unknown", "reason": "registry-not-verified"}
    issued = verified_issuance(version, registry, issued_registry_digests)
    if issued is None:
        return pending
    annexes = issued.get("incorporated_annex_ids")
    if (not isinstance(annexes, list) or any(not isinstance(key, str) or not key.strip() for key in annexes)
            or len(annexes) != len(set(annexes))):
        return pending
    if not same_roster(members, annexes):
        return {"state": "unknown", "reason": "scope-membership-mismatch"}
    atoms = [atom for item in annexes for atom in (["part_of", item, version], ["instance_of", item, KIND])]
    facts = [{"id": f"issued-registry:{n}", "literal": atom} for n, atom in enumerate(atoms, 1)]
    formula = question(version, count)
    domains = {DOMAIN: members}
    if receive is None:
        from experiments.language_progress import _received as receive
    receipt = receive({"act": "assert", "claim": formula}, [], domains)
    if receipt["state"] != "received":
        raise ValueError("the receiver did not acknowledge the annex claim")
    reply = receive({"act": "ask", "ask": formula}, facts, domains)
    return {"state": reply["state"], "reason": "issued-registry", "facts": facts,
            "receipt": receipt, "reply": reply}


def run(receive: Callable | None = None) -> dict:
    source = (ROOT / "data/coverage/corpus.jsonl").read_bytes()
    target = next(row for row in map(json.loads, source.splitlines()) if row["id"] == "09-03")
    if target["text"] != "本协议包含十份附件。":
        raise ValueError("the frozen annex count changed")
    version, draft = "A9协议正式v4", "A9协议草案v3"
    ids = [f"A9-v4/附件-{number:02d}" for number in range(1, 12)]

    def issue(revision: str, members: list[str]) -> bytes:
        return json.dumps({"issued_version": revision, "incorporated_annex_ids": members},
                          ensure_ascii=False, sort_keys=True).encode("utf-8")

    eleven, ten, nine = (issue(version, ids[:n]) for n in (11, 10, 9))
    duplicate = issue(version, ids[:9] + [ids[8]])
    old = issue(draft, ids[:10])
    # Each row is a separate fixture world. The pin is supplied by the receiver's
    # issuance store, never obtained from the peer's claimed membership.
    trials = {
        "ten-issued": (ids[:10], ten, ten, "true"),
        "nine-issued": (ids[:9], nine, nine, "false"),
        "eleven-issued": (ids, eleven, eleven, "false"),
        "same-members-different-order": (ids[:10][::-1], ten, ten, "true"),
        "shared-ten-omits-eleventh": (ids[:10], eleven, eleven, "unknown"),
        "shared-shortlist-omits-tenth": (ids[:9], ten, ten, "unknown"),
        "shared-alias-is-not-canonical-member": (ids[:9] + ["邮件里的附件10.pdf"], ten, ten, "unknown"),
        "matching-claimed-members-without-issuance-pin": (ids[:10], ten, None, "unknown"),
        "rewritten-attachment-list": (ids[:10], ten, eleven, "unknown"),
        "old-draft": (ids[:10], old, old, "unknown"),
        "repeated-canonical-annex": (ids[:9] + [ids[8]], duplicate, duplicate, "unknown"),
    }
    records = {}
    for name, (members, candidate, pinned, expected) in trials.items():
        pins = {} if pinned is None else {version: sha256(pinned).hexdigest()}
        result = assess(version, 10, members, candidate, pins, receive=receive)
        if result["state"] != expected:
            raise ValueError(f"annex inventory changed its conclusion: {name}")
        records[name] = {"members": members, "candidate": candidate.decode(), "local_pins": pins,
                         "expected": expected, "result": result}
    return {"version": __version__, "command": ["python", "experiments/annex_inventory.py"],
            "model": "local AWLP reference engine with fictional issuance archives",
            "model_tokens": None, "seed": None, "date": date.today().isoformat(),
            "corpus_sha256": sha256(source).hexdigest(), "sentence": target, "issued_version": version,
            "ask": question(version, 10),
            "scope": "locally pinned exhaustive annex index for one formally issued version", "trials": records}


def main() -> None:
    report = run()
    path = ROOT / "experiments/results/annex-inventory-dev82.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Recovered all {len(report['trials'])} annex scope decisions.")


if __name__ == "__main__":
    main()
