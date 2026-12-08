"""Send an exact elapsed-time statement and a newly cataloged action in recorded calls."""

from datetime import date
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script
from examples.language.open_witness_demo import invoke, recorded, save
from examples.language.qualified_exchange_demo import receive
from experiments.language_progress import audit_current

WORK = ROOT / "runs/language-dev76/temporal-action"
REPORT = ROOT / "experiments/results/offset-action-exchange-dev76.json"
CATALOG = ROOT / "runs/language-dev76/cat-actions.json"


def timing() -> dict:
    case = next(item for item in audit_current()["requalified"] if item["id"] == "06-05")
    agreement = case["agreement"]
    data = {}
    for ident, kind in enumerate(("claim", "question"), 761):
        body, wav = WORK / f"{kind}.json", WORK / f"{kind}.wav"
        mode = ["--ask"] if kind == "question" else []
        subprocess.run([sys.executable, "-X", "utf8", "-m", "awlp.time_order", "offset",
                        agreement["earlier"], agreement["later"], "--seconds", str(agreement["offset"]),
                        "--out", str(body), *mode], cwd=ROOT, check=True, timeout=90)
        frame = invoke("awlp.open_language", "encode", str(body), str(wav), "--id", str(ident))
        heard = recorded(wav)
        if heard["decoded"] != frame or frame["fields"]["value"] != case[kind]:
            raise ValueError(f"elapsed time {kind} was changed")
        if cat_script.decode(cat_script.encode(frame)) != frame:
            raise ValueError("writing did not preserve the elapsed time expression")
        data[kind] = heard
    receipt = receive(WORK / "claim.wav", "assertion", [], "received", work=WORK)
    if receipt["decoded"]["fields"]["value"] != {"act": "assert"}:
        raise ValueError("elapsed time statement lost its assertion")
    traces = {}
    for name, fixture in case["trials"].items():
        got = receive(WORK / "question.wav", name, fixture["facts"], fixture["expected"], work=WORK)
        if got["decoded"]["fields"]["value"] != fixture["received"]:
            raise ValueError(f"{name} altered the receipt evidence")
        traces[name] = {"receiver_facts": fixture["facts"], "reply": got}
    return {"id": case["id"], "text": case["text"], "agreement": agreement,
            "recordings": data, "receipt": receipt, "trials": traces}


def cataloged_action() -> dict:
    path = WORK / "cataloged-action.wav"
    frame = invoke("awlp.action_lexicon", "--catalog", str(CATALOG), "clause", "登记入册", "入藏登记甲", "猫甲",
                   "--patient", "书册乙", "--id", "763", "--wav", str(path))
    source = recorded(path)
    if source["decoded"] != frame:
        raise ValueError("new action did not survive the recording")
    formula = frame["fields"]["value"]["ask"]
    event = "入藏登记甲"
    occurred = ["happens", event]
    kind = ["instance_of", event, "oewn-01001613-v"]
    actor = ["agent_of", "猫甲", event]
    patient = ["patient_of", "书册乙", event]
    if formula != ["and", occurred, kind, actor, patient]:
        raise ValueError("the new action's participants or sense changed")
    worlds = {
        "all-evidence": ([occurred, kind, actor, patient], "true"),
        "patient-on-other-event": ([occurred, kind, actor, ["patient_of", "书册乙", "另一次登记"]], "unknown"),
        "wrong-patient-explicitly": ([occurred, kind, actor, ["patient_of", "书册丙", event], ["not", patient]], "false"),
        "both-patient-records": ([occurred, kind, actor, patient, ["not", patient]], "both"),
    }
    result = {}
    for name, (atoms, state) in worlds.items():
        facts = [{"id": f"fact:{i}", "literal": atom} for i, atom in enumerate(atoms)]
        result[name] = {"receiver_facts": facts,
                        "reply": receive(path, name, facts, state, work=WORK)}
    return {"label": "登记入册", "sense": kind[-1], "query": source, "trials": result}


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    report = {"version": __version__, "date": date.today().isoformat(), "model": "local AWLP reference engine",
              "seed": None, "model_tokens": None, "command": ["python", "examples/language/offset_action_demo.py"],
              "action_catalog_sha256": sha256(CATALOG.read_bytes()).hexdigest(),
              "semantic_acts": {"assertion": 1, "elapsed_time_question": 1, "action_question": 1},
              "timing": timing(), "action": cataloged_action()}
    save(REPORT, report)
    print("Recovered an elapsed-time statement and separate time and action replies.")


if __name__ == "__main__":
    main()
