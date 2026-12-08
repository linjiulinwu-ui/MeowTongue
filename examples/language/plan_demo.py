"""Compare independent endpoint choices for one conditional question plan."""

import argparse
import json
from pathlib import Path
import platform

from awlp import __version__
from awlp.logic_dialogue import ASK_DEFINED, ASK_INDEXED, DEFINE, DEFINITION_REF, SUPPLY

from session_demo import HERE, run

NEEDED = ["verified_by", "parcel_A", "inspection_A"]


def receiver_knowledge(path: Path, *, intact: bool) -> Path:
    item = ["intact", "parcel_A"]
    facts = [{"id": "peer-inspection", "literal": item if intact else ["not", item]},
             {"id": "peer-spare", "literal": ["available", "replacement_A"]}]
    path.write_text(json.dumps({"facts": facts}), encoding="utf-8")
    return path


def verify_outcomes(report: dict, *, intact: bool) -> None:
    questions = report["questions"]
    outcomes = [item["result"]["fields"]["state"] if item["status"] == "answered" else "skipped"
                for item in questions]
    wanted = ["true", "true", "skipped"] if intact else ["false", "skipped", "true"]
    if outcomes != wanted:
        raise ValueError(f"unexpected plan outcomes: {outcomes}")
    events = report["events"]
    definitions = [event for event in events if event["request"]["fields"].get("action") == DEFINE]
    asks = [event for event in events if event["request"]["fields"].get("action") in (ASK_DEFINED, ASK_INDEXED)]
    supplements = [event for event in events if event["request"]["fields"].get("action") == SUPPLY]
    if (len(definitions) != 1 or len(asks) != 2
            or any(event["request"]["fields"][DEFINITION_REF] != definitions[0]["reply"]["id"] for event in asks)):
        raise ValueError("the two questions did not reuse one definition catalog")
    if intact:
        if (len(supplements) != 2
                or any(event["reply"]["fields"]["value"].get("need") != [NEEDED] for event in asks)
                or any(event["request"]["fields"]["value"] != [NEEDED] for event in supplements)
                or questions[1]["result"]["fields"]["value"]["support"] != ["premise:0"]):
            raise ValueError("temporary evidence leaked between independent questions")
    elif supplements or questions[2]["result"]["fields"]["value"]["support"] != ["peer-spare"]:
        raise ValueError("unexpected evidence in the replacement branch")


def compare(out: Path) -> dict:
    cases = {}
    for case, intact in (("intact", True), ("damaged", False)):
        knowledge = receiver_knowledge(out / f"{case}-knowledge.json", intact=intact)
        report = run(out / f"{case}.json", knowledge, "brief-meow", source=(str(HERE / "plan.json"),),
                     share=HERE / "plan-share.json", compact_session=True)
        verify_outcomes(report, intact=intact)
        cases[case] = report
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(), "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "results.json"
    path.write_text(json.dumps(compare(args.out), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
