"""Replay compound readings and repaired archived forms over original-speed calls."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, observation
from examples.language.open_witness_demo import invoke, recorded, save
from examples.language.qualified_exchange_demo import receive
from experiments.coverage_dev77 import reviewed_cases
from experiments.language_progress import _received, audit_current

WORK = ROOT / "runs/language-dev77/compound-logic"
REPORT = ROOT / "experiments/results/compound-logic-dev77.json"


def author(case: dict, statement: Path, domains: Path) -> None:
    if case["id"] == "06-10":
        args = ("below", "所指测量", "--property", "相对测量误差幅值", "--unit", "ppm", "--bound", "10000",
                "--minimum", "0",
                "--domains-out", str(domains))
    elif case["id"] == "11-18":
        args = ("greater", "大浴巾", "小浴巾", "--property", "质量", "--unit", "毫克")
    else:
        save(statement, case["statement"])
        return
    subprocess.run([sys.executable, "-X", "utf8", "-m", "awlp.observation", *args, "--out", str(statement)],
                   cwd=ROOT, check=True, capture_output=True, timeout=90)
    if json.loads(statement.read_bytes()) != case["statement"]:
        raise ValueError(f"the CLI changed case {case['id']}")
    if case["domains"] and json.loads(domains.read_bytes()) != case["domains"]:
        raise ValueError("the CLI changed the public evidence sides")


def encode(body: Path, wav: Path, ident: int, domains: Path | None) -> dict:
    scope = ["--domains", str(domains)] if domains else []
    expected = invoke("awlp.open_language", "encode", str(body), str(wav), "--id", str(ident), *scope)
    decoded = recorded(wav)
    if decoded["decoded"] != expected or cat_script.decode(cat_script.encode(expected)) != expected:
        raise ValueError("the recording or pictograms changed an exchange frame")
    return decoded


def exchange(item: tuple[int, dict], *, work: Path = WORK, first_id: int = 7700) -> dict:
    index, case = item
    folder = work / case["id"]
    folder.mkdir(parents=True, exist_ok=True)
    body, primary = folder / "statement.json", folder / "statement.wav"
    domain_path = folder / "scope.json"
    author(case, body, domain_path)
    domains = domain_path if case["domains"] else None
    main = encode(body, primary, first_id + index * 2, domains)
    question, inquiry_wav = main, primary
    record = {"id": case["id"], "text": case["text"], "agreement": case["agreement"],
              "primary": main, "domains": case["domains"]}
    if case["statement"]["act"] == "assert":
        question_path, inquiry_wav = folder / "question.json", folder / "question.wav"
        save(question_path, case["question"])
        question = encode(question_path, inquiry_wav, first_id + index * 2 + 1, domains)
        receipt = receive(primary, "assertion", [], "received", work=folder)
        if receipt["decoded"]["fields"]["value"] != {"act": "assert"}:
            raise ValueError("the receiver changed the asserted act")
        record["assertion_receipt"] = receipt
    result = {}
    for name, fixture in case["trials"].items():
        expected = "bindings" if domains else fixture["expected"]
        trace = receive(inquiry_wav, name, fixture["facts"], expected, work=folder, domains=case["domains"])
        fields = trace["decoded"]["fields"]
        if fields["value"] != fixture["received"]["value"] or fields["context"] != question["decoded"]["id"]:
            raise ValueError(f"{case['id']} {name} did not retain the evidence")
        decision = observation.threshold_state(fields) if domains else fields["state"]
        if decision != fixture["expected"]:
            raise ValueError(f"{case['id']} {name} changed the decision")
        result[name] = {"receiver_facts": fixture["facts"], "decision": decision, "reply": trace}
    return {**record, "question": question, "trials": result}


def main() -> None:
    audit = audit_current()
    corpus = {row["id"]: row for row in map(json.loads, (ROOT / "data/coverage/corpus.jsonl").read_bytes().splitlines())}
    cases = reviewed_cases(corpus, _received)
    repairs = audit["baseline_replacements"]
    with ThreadPoolExecutor(max_workers=3) as workers:
        captured = list(workers.map(exchange, enumerate(cases + repairs, 1)))
    exchanges, replacements = captured[:len(cases)], captured[len(cases):]
    report = {"version": __version__, "date": date.today().isoformat(), "seed": None,
              "model": "local AWLP reference engine", "model_tokens": None,
              "command": ["python", "examples/language/compound_logic_demo.py"],
              "semantic_acts": {"new_benchmark_sentences": len(exchanges), "repaired_sentences": len(replacements),
                                "evidence_replies": sum(len(row["trials"]) for row in captured)},
              "exchanges": exchanges, "baseline_replacements": replacements}
    save(REPORT, report)
    print(f"Recovered {len(exchanges)} new readings, {len(replacements)} repairs, "
          f"and {report['semantic_acts']['evidence_replies']} evidence replies.")


if __name__ == "__main__":
    main()
