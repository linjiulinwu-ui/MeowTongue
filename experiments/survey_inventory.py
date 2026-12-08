"""Ask exact-count questions against a receiver's timed local survey."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from experiments.issued_scope import same_roster, verified_issuance

DOMAIN = "survey_units"
AT = 1000
PER_PERSON = "人"


@dataclass(frozen=True)
class SurveyScope:
    text: str
    subject: str
    zones: tuple[str, ...]
    threshold: int
    relation: str
    positive: str
    exclusions: tuple[str, ...] = ()

    @property
    def snapshot(self) -> str:
        return f"{self.subject}@{AT}"

    def position(self, item: str) -> list:
        return [self.relation, item, self.subject] if self.relation == "part_of" else [self.relation, self.subject, item]

    def qualifies(self, item: str) -> list:
        if self.relation == "part_of":
            return ["measured", item, self.positive, 0, PER_PERSON]
        return ["instance_of", item, self.positive]

    def formula(self) -> list:
        return ["count.exactly", self.threshold, {"?unit": DOMAIN},
                ["and", ["listed_in", "?unit", self.snapshot], self.position("?unit"), self.qualifies("?unit")]]


SCOPES = {
    "02-03": SurveyScope("车厢里还有两个空座。", "T2次07号车厢", ("前段", "后段"), 2,
                         "part_of", "发话时点1000座位实际乘客占位数"),
    "07-03": SurveyScope("篮子里有八个土豆。", "K1篮子", ("直接可见", "遮挡及内袋"), 8,
                         "contains", "oewn-07726361-n", ("土豆植株", "仿真土豆模型")),
    "11-03": SurveyScope("柜子里有十二个碗。", "G8柜子", ("上格及套叠", "下格及套叠"), 12,
                         "contains", "餐用实体碗", ("有把杯", "餐盘")),
}


def _identity(value: object) -> bool:
    return isinstance(value, str) and bool(value) and value == value.strip() and not value.startswith("?")


def _roster(scope: SurveyScope, recorded: dict) -> list[dict] | None:
    visits = recorded.get("visited")
    units = recorded.get("units")
    total = recorded.get("total_units")
    if (recorded.get("subject") != scope.subject or type(recorded.get("at")) is not int
            or recorded["at"] != AT or not same_roster(visits, list(scope.zones))
            or not isinstance(units, list) or type(total) is not int or total != len(units)):
        return None
    for row in units:
        if (not isinstance(row, dict) or not _identity(row.get("id")) or not _identity(row.get("unit_key"))
                or row.get("zone") not in scope.zones or not isinstance(row.get("readings"), list)
                or not all(isinstance(observation, dict) for observation in row["readings"])):
            return None
    if any(len({row[key] for row in units}) != len(units) for key in ("id", "unit_key")):
        return None
    return units


def _qualification(scope: SurveyScope, item: str, unit_key: str, readings: list[dict]) -> list[list]:
    atoms = []
    positive = scope.qualifies(item)
    for observation in readings:
        if (observation.get("subject") != scope.subject or observation.get("item") != item
                or observation.get("unit_key") != unit_key
                or type(observation.get("at")) is not int or observation["at"] != AT):
            continue
        value = observation.get("value")
        if scope.relation == "part_of":
            if (observation.get("property") != "实际乘客占位数" or observation.get("unit") != PER_PERSON
                    or type(value) is not int or not 0 <= value < 2**63):
                continue
            if value > 0:
                atoms.append(["measured", item, scope.positive, value, PER_PERSON])
                atoms.append(["not", positive])
            else:
                atoms.append(positive)
        elif observation.get("property") == "物品类别":
            if value == scope.positive:
                atoms.append(positive)
            elif value in scope.exclusions:
                atoms.append(["instance_of", item, value])
                atoms.append(["not", positive])
    return atoms


def assess(scope: SurveyScope, members: list[str], record: bytes, local_pin: str | None, receive: Callable) -> dict:
    pins = {} if local_pin is None else {scope.snapshot: local_pin}
    survey = verified_issuance(scope.snapshot, record, pins)
    if survey is None:
        return {"state": "unknown", "reason": "survey-not-verified"}
    rows = _roster(scope, survey)
    if rows is None or len(rows) > 64:
        return {"state": "unknown", "reason": "survey-scope-unverified"}
    if not same_roster(members, [row["id"] for row in rows]):
        return {"state": "unknown", "reason": "scope-membership-mismatch"}
    atoms = []
    for row in rows:
        item = row["id"]
        atoms.extend([["listed_in", item, scope.snapshot], scope.position(item),
                      *_qualification(scope, item, row["unit_key"], row["readings"])])
    unique = list(dict.fromkeys(json.dumps(atom, ensure_ascii=False) for atom in atoms))
    if len(unique) > 1024:
        return {"state": "unknown", "reason": "survey-evidence-too-large"}
    ids = [{"id": f"survey:{index}", "literal": json.loads(atom)} for index, atom in enumerate(unique, 1)]
    formula = scope.formula()
    domains = {DOMAIN: members}
    receipt = receive({"act": "assert", "claim": formula}, [], domains)
    if receipt["state"] != "received" or receipt["value"] != {"act": "assert"}:
        raise ValueError("a survey declaration requires a receipt")
    reply = receive({"act": "ask", "ask": formula}, ids, domains)
    return {"state": reply["state"], "reason": "verified-survey", "facts": ids, "receipt": receipt, "reply": reply}


def _cases(key: str, scope: SurveyScope, receive: Callable) -> dict:
    seats = scope.relation == "part_of"
    count = scope.threshold
    members = [f"{key}/{index:02}" for index in range(1, count + 2)]
    identity = {ident: f"{scope.subject}/实物编号{index:02}" for index, ident in enumerate(members)}
    yes, no = (0, 1) if seats else (scope.positive, scope.exclusions[0])
    prop = "实际乘客占位数" if seats else "物品类别"

    def reading(ident: str, value: str | int) -> dict:
        row = {"subject": scope.subject, "item": ident, "unit_key": identity[ident],
               "at": AT, "property": prop, "value": value}
        if seats:
            row["unit"] = PER_PERSON
        return row

    rows = [{"id": ident, "unit_key": identity[ident], "zone": scope.zones[index % len(scope.zones)],
             "readings": [reading(ident, yes if index < count else no)]}
            for index, ident in enumerate(members)]
    snapshot = {"issued_version": scope.snapshot, "subject": scope.subject, "at": AT,
                "visited": list(scope.zones), "units": rows, "total_units": len(rows)}
    last = members[-1]

    def with_readings(*readings: dict) -> dict:
        return {**snapshot, "units": rows[:-1] + [{**rows[-1], "readings": list(readings)}]}

    worlds = {
        "complete-exact": (snapshot, members, True, "true"),
        "complete-one-too-many": (with_readings(reading(last, yes)), members, True, "false"),
        "complete-one-too-few": ({**snapshot, "units": rows[1:], "total_units": count}, members[1:], True, "false"),
        "unobserved-extra-category": (with_readings(), members, True, "unknown"),
        "contradictory-extra-category": (with_readings(reading(last, yes), reading(last, no)), members, True, "both"),
        "negative-extra-from-before-reference-time": (with_readings({**reading(last, no), "at": AT - 1}), members,
                                                      True, "unknown"),
        "negative-extra-from-another-object": (with_readings({**reading(last, no), "item": members[0]}), members,
                                                True, "unknown"),
        "same-label-assigned-to-a-different-physical-unit": (
            with_readings({**reading(last, no), "unit_key": identity[members[0]]}), members, True, "unknown"),
        "negative-extra-from-another-container": (
            with_readings({**reading(last, no), "subject": "旁边的另一处"}), members, True, "unknown"),
        "negative-extra-on-unrelated-property": (
            with_readings({**reading(last, no), "property": "此前是否已预约"}), members, True, "unknown"),
        "old-snapshot": ({**snapshot, "at": AT - 1}, members, True, "unknown"),
        "different-snapshot-subject": ({**snapshot, "subject": "旁边的另一处"}, members, True, "unknown"),
        "one-partition-unexamined": ({**snapshot, "visited": [scope.zones[0]]}, members, True, "unknown"),
        "different-zone-in-unit-record": (
            {**snapshot, "units": rows[:-1] + [{**rows[-1], "zone": "旁边的另一处"}]}, members, True, "unknown"),
        "one-line-missing-in-capture": ({**snapshot, "units": rows[:-1]}, members[:-1], True, "unknown"),
        "same-registered-identity-repeated": (
            {**snapshot, "units": rows[:-1] + [rows[0]]}, members[:-1] + members[:1], True, "unknown"),
        "two-labels-point-to-one-registered-unit": (
            {**snapshot, "units": rows[:-1] + [{**rows[-1], "unit_key": rows[0]["unit_key"]}]}, members, True, "unknown"),
        "no-approved-local-snapshot": (snapshot, members, False, "unknown"),
        "shared-shortlist": (snapshot, members[:-1], True, "unknown"),
    }
    if seats:
        worlds["reported-as-available-without-recorded-occupancy"] = (
            with_readings({**reading(last, yes), "property": "购票可用"}), members, True, "unknown")
        worlds["occupancy-record-uses-unrelated-units"] = (
            with_readings({**reading(last, no), "unit": "百分比"}), members, True, "unknown")
    result = {}
    for name, (record, terms, trusted, expected) in worlds.items():
        raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        local_pin = sha256(raw).hexdigest() if trusted else None
        outcome = assess(scope, terms, raw, local_pin, receive)
        if outcome["state"] != expected:
            raise ValueError(f"{key} {name} changed the expected count state: {outcome}")
        result[name] = {"record": raw.decode(), "members": terms, "local_pin": local_pin,
                        "expected": expected, "result": outcome}
    return result


def reviewed_surveys(corpus: dict, receive: Callable) -> list[dict]:
    cases = []
    for ident, scope in SCOPES.items():
        if corpus[ident]["text"] != scope.text:
            raise ValueError(f"frozen survey language changed: {ident}")
        cases.append({"id": ident, "text": scope.text, "scope": scope.snapshot, "threshold": scope.threshold,
                      "statement": {"act": "assert", "claim": scope.formula()},
                      "trials": _cases(ident, scope, receive)})
    return cases


def main() -> None:
    from experiments.language_progress import CORPUS_HASH, _received

    raw = (ROOT / "data/coverage/corpus.jsonl").read_bytes()
    if sha256(raw).hexdigest() != CORPUS_HASH:
        raise ValueError("the frozen logic corpus changed")
    cases = reviewed_surveys({row["id"]: row for row in map(json.loads, raw.splitlines())}, _received)
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine and constructed survey records", "model_tokens": None,
              "command": ["python", "experiments/survey_inventory.py"], "corpus_sha256": CORPUS_HASH,
              "scenarios": sum(len(row["trials"]) for row in cases), "cases": cases}
    (ROOT / "experiments/results/survey-counts-dev84.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Replayed {report['scenarios']} local survey decisions.")


if __name__ == "__main__":
    main()
