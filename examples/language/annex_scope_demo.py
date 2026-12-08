"""Verify the annex count scope in a receiver that hears the v1 question as recorded cat calls."""

import argparse
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_voice, logic, open_language
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import recorded, save
from experiments.annex_inventory import DOMAIN, assess, question, run

WORK = ROOT / "runs/language-dev82/annex-exchange"
REPORT = ROOT / "experiments/results/annex-exchange-dev82.json"


def receive(input_path: Path, output_path: Path, local_path: Path) -> None:
    local = json.loads(local_path.read_bytes())
    frame = cat_voice.read(input_path)
    version, count, members = local["version"], local["count"], local["shared_members"]
    domains = {DOMAIN: members}
    expected = open_language.packet({"act": "ask", "ask": question(version, count)}, frame["id"], domains=domains)
    if frame != expected:
        raise ValueError("received message differs from the expected scoped annex question")
    decision = assess(version, count, members, local["registry"].encode("utf-8"), local["issued_registry_digests"])
    if decision["reason"] == "issued-registry":
        local_knowledge = logic.Language({"facts": decision["facts"], "domains": domains},
                                         lexicon=open_language.lexicon())
        reply = open_language.answer(frame, local_knowledge)
    else:
        reply = {"version": 1, "id": frame["id"] + 1000, "kind": "error",
                 "fields": {"context": frame["id"], "detail": decision["reason"]}}
    cat_voice.compile_score(reply).write(output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=WORK)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    audit = run()
    version = audit["issued_version"]
    cases = ("ten-issued", "eleven-issued", "shared-ten-omits-eleventh", "shared-shortlist-omits-tenth")
    exchanges = {}
    for ident, name in enumerate(cases, 8261):
        fixture = audit["trials"][name]
        work = args.out / name
        work.mkdir(parents=True, exist_ok=True)
        body, scope, local = work / "ask.json", work / "shared.json", work / "local-receiver.json"
        query, response = work / "ask.wav", work / "response.wav"
        save(body, {"act": "ask", "ask": audit["ask"]})
        save(scope, {DOMAIN: fixture["members"]})
        save(local, {"version": version, "count": 10, "shared_members": fixture["members"],
                     "registry": fixture["candidate"], "issued_registry_digests": fixture["local_pins"]})
        sent = encode(body, query, ident, scope)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--receive",
                        str(query), str(response), str(local)], check=True, timeout=90)
        reply = recorded(response)
        packet = reply["decoded"]
        fields = packet["fields"]
        result = fixture["result"]
        matches = (packet["kind"] == "ack" and fields["value"] == result["reply"]["value"]
                   if result["reason"] == "issued-registry"
                   else packet["kind"] == "error" and fields["detail"] == result["reason"])
        if not matches or fields["context"] != ident:
            raise ValueError(f"the counted or withheld result changed across the recording: {name}")
        exchanges[name] = {"scoped_state": result["state"], "receiver_inputs": json.loads(local.read_bytes()),
                           "question": sent, "reply": reply}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    save(args.report, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                       "model": audit["model"], "model_tokens": None,
                       "command": ["python", "examples/language/annex_scope_demo.py", *sys.argv[1:]],
                       "sentence": audit["sentence"], "corpus_sha256": audit["corpus_sha256"], "exchanges": exchanges})
    print(f"Recovered {len(exchanges)} scoped count conversations from original-speed cat calls.")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--receive":
        receive(*map(Path, sys.argv[2:]))
    else:
        main()
