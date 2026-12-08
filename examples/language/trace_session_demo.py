"""Compare independent evidence dialogues with and without tracing receiver rules."""

import argparse
import json
from pathlib import Path
import platform

from awlp import __version__
from awlp.logic_dialogue import SUPPLY

from session_demo import HERE, run


def compare(out: Path) -> dict:
    cases = {}
    for case, askable in (("baseline", None), ("trace", HERE / "needs-askable.json")):
        result = run(out / f"{case}.json", HERE / "needs-peer.json", "brief-meow",
                     source=(str(HERE / "needs-goal.json"),), share=HERE / "needs-share.json",
                     compact_session=True, askable=askable)
        cases[case] = result
    baseline, traced = cases["baseline"], cases["trace"]
    allowed = json.loads((HERE / "needs-askable.json").read_text(encoding="utf-8"))
    supplies = [event for event in traced["events"] if event["request"]["fields"].get("action") == SUPPLY]
    initial = next(event["reply"]["fields"]["value"] for event in traced["events"]
                   if event["reply"]["fields"]["state"] == "unknown")
    if (baseline["result"]["fields"]["state"] != "unknown"
            or baseline["unresolved"] != [["ready", "press_A", "polish"]]
            or baseline["evidence_rounds"] != 0
            or initial["need"] != allowed
            or len(supplies) != 1 or supplies[0]["request"]["fields"]["value"] != allowed
            or traced["result"]["fields"]["state"] != "true"
            or set(traced["result"]["fields"]["value"]["support"]) != {
                "private-ready", "private-fixture", "local-power", "premise:0", "premise:1"}):
        raise ValueError("rule trace did not reach the allowed primary evidence")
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
