"""Exercise a natural-language plan draft through independent PCM endpoints."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys

from awlp import __version__
from awlp.open_draft import PLAN_SCHEMA

from natural_session_demo import save
from plan_demo import receiver_knowledge, verify_outcomes
from session_demo import HERE, run

TEXT = (
    "先判断包裹 parcel_A 能不能出库。「可出库」是包裹完整且已通过 inspection_A 核验。"
    "如果可出库，就问是否完成复验，「完成复验」是指通过 inspection_A 核验。"
    "如果有证据说明不可出库，就问备用件 replacement_A 是否可用。"
)
INVALID = "如果第二题已经成立才问第一题，第二题等第一题成立再问。"


def compare(folder: Path) -> dict:
    plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    fixture = save(folder / "mock-answers.json", {TEXT: {"plan": plan}, INVALID: {"plan": {"questions": [
        {"id": "first", "ask": ["intact", "parcel_A"], "when": {"id": "later", "states": ["true"]}},
        {"id": "later", "ask": ["available", "replacement_A"], "when": {"id": "first", "states": ["true"]}},
    ]}}})
    trace = folder / "model-requests.jsonl"
    trace.write_text("", encoding="utf-8")
    worker = (sys.executable, str(HERE / "natural_session_demo.py"), "--mock-worker", str(fixture), str(trace))
    share = HERE / "plan-share.json"
    ready = folder / "saved-plan.json"
    cases = {}
    for name, intact in (("intact", True), ("damaged", False)):
        knowledge = receiver_knowledge(folder / f"{name}-knowledge.json", intact=intact)
        command = worker if intact else None
        if intact:
            source = ("--text", TEXT)
        else:
            subprocess.check_output([*worker, "draft", TEXT, "--out", str(ready)],
                                    stdin=subprocess.DEVNULL, timeout=30)
            source = ("--draft", str(ready))
        report = run(folder / f"{name}.json", knowledge, "brief-meow", source=source, share=share,
                     sender_command=command, compact_session=True)
        verify_outcomes(report, intact=intact)
        if (report["draft"]["schema"] != PLAN_SCHEMA or report["draft"]["goal"] != plan
                or TEXT in json.dumps(report["events"], ensure_ascii=False)):
            raise ValueError("expected the checked formal plan on the acoustic channel")
        cases[name] = report
    failed = subprocess.run([*worker, "collaborate", "--text", INVALID, "--share", str(share),
                             "--report", str(folder / "invalid.json")],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    if (failed.returncode != 2 or failed.stdout or b"earlier question" not in failed.stderr
            or (folder / "invalid.json").exists()):
        raise ValueError("an invalid plan was accepted by the acoustic initiator")
    payloads = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    if [item["messages"][1]["content"] for item in payloads] != [TEXT, TEXT, INVALID]:
        raise ValueError("unexpected model request")
    if any(private in item["messages"][0]["content"] for item in payloads
           for private in ("sender-inspection", "peer-inspection", "peer-spare")):
        raise ValueError("private records appeared in the model request")
    return {"version": __version__, "platform": platform.system(), "python": platform.python_version(),
            "model": "scripted HTTP transport substitute", "requests": len(payloads),
            "invalid_plan_pcm_bytes": len(failed.stdout), "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    print(save(args.out / "results.json", compare(args.out)))


if __name__ == "__main__":
    main()
