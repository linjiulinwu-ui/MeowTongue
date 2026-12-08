"""Review two frozen open-existence statements against shared facility meanings."""

from collections.abc import Callable
from hashlib import sha256
import json
from pathlib import Path

from awlp import logic
from experiments.coverage_dev77 import _item

SCOPE = Path(__file__).resolve().parents[1] / "examples/language/facility-scope.json"
CASES = {
    "03-17": ("医院里有一间药房。", "所指医院围界", "pharmacy-premises", "院内配药室", "专设售药处", "药品仓储点"),
    "10-17": ("农场里有一间仓库。", "所指农场围界", "goods-storehouse", "粮食存放屋", "农具仓库", "牲畜棚"),
}


def category_id(key: str, definition: dict) -> str:
    """Bind the category name to the exact agreed meaning and distinguish its revisions."""
    raw = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return f"{key}@{sha256(raw).hexdigest()[:24]}"


def reviewed_facilities(corpus: dict, receive: Callable) -> list[dict]:
    agreement = json.loads(SCOPE.read_bytes())
    reviewed = []
    for case_id, (text, place, key, main, other, mismatch) in CASES.items():
        definition = agreement["categories"][key]
        kind = category_id(key, definition)
        formula = [logic.OPEN_EXISTS, "?room", ["within_region", "?room", place], ["instance_of", "?room", kind]]
        within = ["within_region", main, place]
        typed = ["instance_of", main, kind]
        shifted = category_id(key, definition | {"definition": "只有某一子类的处所。"})
        worlds = {
            "actual-witness-without-roster": ([within, typed], "true"),
            "two-witnesses-still-satisfy-exists": ([within, typed, ["within_region", other, place],
                                                    ["instance_of", other, kind]], "true"),
            "another-eligible-kind-of-premises": ([["within_region", other, place], ["instance_of", other, kind]], "true"),
            "wrong-purpose-premises": ([["within_region", mismatch, place],
                                         ["not", ["instance_of", mismatch, kind]]], "unknown"),
            "type-and-location-on-different-objects": ([["within_region", "普通房间", place], typed], "unknown"),
            "typed-but-adjacent": ([["near", main, place], typed, ["not", within]], "unknown"),
            "operated-at-another-location": ([["within_region", main, "异地围界"], typed], "unknown"),
            "other-definition-with-same-name": ([within, ["instance_of", main, shifted]], "unknown"),
            "empty-records-leave-open-existence-unknown": ([], "unknown"),
            "conflicted-witness-retains-positive-support": ([within, typed, ["not", within]], "true"),
        }
        reading = {"location": place, "category": definition, "category_id": kind,
                   "containment": agreement["space"], "quantity": agreement["quantifier"]}
        reviewed.append(_item(corpus[case_id], text, {"act": "assert", "claim": formula}, worlds, reading, receive))
    return reviewed
