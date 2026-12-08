"""Exchange conditional requests and query trigger and completion evidence over cat calls."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.qualified_exchange_demo import receive
from experiments.coverage_dev80 import CASES, guard_state
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev80/conditional-exchange"
REPORT = ROOT / "experiments/results/conditional-exchange-dev80.json"


def exchange(item: tuple[int, dict], *, directory: Path = WORK) -> dict:
    number, case = item
    work = directory / case["id"]
    requests = {"request": case["request"], **case["questions"]}
    sent = {}
    for offset, (name, body) in enumerate(requests.items()):
        source, wav = work / f"{name}.json", work / f"{name}.wav"
        save(source, body)
        sent[name] = encode(source, wav, number * 10 + offset, None)
    receipt = receive(work / "request.wav", "receipt", [], "received", work=work)
    if receipt["decoded"]["fields"]["value"] != {"act": "request"}:
        raise ValueError("conditional directive lost its speech act")
    trials = {}
    for name, fixture in case["trials"].items():
        replies = {}
        for key, wanted in fixture["answers"].items():
            actual = receive(work / f"{key}.wav", f"{name}-{key}", fixture["facts"], wanted["state"], work=work)
            result = actual["decoded"]["fields"]
            if result["context"] != sent[key]["decoded"]["id"] or result["value"] != wanted["value"]:
                raise ValueError(f"{case['id']} {name} changed the evidence fields")
            replies[key] = actual
        states = {k: outcome["decoded"]["fields"]["state"] for k, outcome in replies.items()}
        decision = guard_state(states["when"], states.get("counter", "unknown"))
        completed = guard_state(states["goal"], states.get("goal_counter", "unknown"))
        if decision != fixture["guard"] or completed != fixture["goal"]:
            raise ValueError("conditional reply changed its guard or goal decision")
        trials[name] = {"facts": fixture["facts"], "replies": replies, "guard": decision, "goal": completed}
    return {"id": case["id"], "text": case["text"], "agreement": case["agreement"], "sent": sent,
            "receipt": receipt, "trials": trials}


def main() -> None:
    selected = [row for row in audit_current()["requalified"] if row["id"] in CASES]
    for row in selected:
        (WORK / row["id"]).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as workers:
        records = list(workers.map(exchange, enumerate(selected, 801)))
    replies = sum(len(trial["replies"]) for row in records for trial in row["trials"].values())
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "model_tokens": None,
              "command": ["python", "examples/language/conditional_request_demo.py"],
              "semantic_acts": {"requests": len(records), "evidence_replies": replies}, "exchanges": records}
    save(REPORT, report)
    print(f"Recovered {len(records)} conditional requests and {replies} evidence replies.")


if __name__ == "__main__":
    main()
