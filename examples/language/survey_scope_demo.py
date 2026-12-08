"""Exchange timed physical survey counts over the existing cat-call format."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, cat_script, cat_voice, logic, open_language
from examples.language.open_witness_demo import recorded, save
from experiments.language_progress import _received, audit_current
from experiments.survey_inventory import DOMAIN, SCOPES, assess

WORK = ROOT / "runs/language-dev84/survey-exchange"
REPORT = ROOT / "experiments/results/survey-exchange-dev84.json"
TRIALS = ("complete-exact", "complete-one-too-many", "unobserved-extra-category",
          "contradictory-extra-category", "one-partition-unexamined")


def receive(input_path: Path, output_path: Path, local_path: Path) -> None:
    local = json.loads(local_path.read_bytes())
    scope = SCOPES[local["survey"]]
    frame = cat_voice.read(input_path)
    body = cat_voice.act(frame)
    formula = scope.formula()
    domains = {DOMAIN: local["members"]}
    facts = []
    refusal = None
    if body == {"act": "ask", "ask": formula}:
        checked = assess(scope, local["members"], local["record"].encode(), local["local_pin"], _received)
        if checked["reason"] == "verified-survey":
            facts = checked["facts"]
        else:
            refusal = checked["reason"]
    elif body != {"act": "assert", "claim": formula}:
        raise ValueError("the decoded speech act does not match this survey")
    expected = open_language.packet(body, frame["id"], domains=domains, context=local.get("context"))
    if frame != expected:
        raise ValueError("the decoded scope or previous acknowledgement does not match")
    if refusal is None:
        reply = open_language.answer(frame, logic.Language({"facts": facts, "domains": domains},
                                                          lexicon=open_language.lexicon()))
    else:
        reply = {"version": 1, "id": (frame["id"] + 1000) % 2**32, "kind": "error",
                 "fields": {"context": frame["id"], "detail": refusal}}
    cat_voice.compile_score(reply).write(output_path)


def exchange(folder: Path, case: str, body: dict, ident: int, survey: dict, context: int | None = None) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    question_path, reply_path, local = (folder / name for name in ("ask.wav", "reply.wav", "receiver.json"))
    save(local, {"survey": case, "members": survey["members"], "record": survey["record"],
                 "local_pin": survey["local_pin"], "context": context})
    message = open_language.packet(body, ident, domains={DOMAIN: survey["members"]}, context=context)
    glyphs = cat_script.encode(message)
    (folder / "ask.meow").write_text(glyphs, encoding="utf-8")
    cat_voice.compile_score(cat_script.decode(glyphs)).write(question_path)
    heard = recorded(question_path)
    if heard["decoded"] != message:
        raise ValueError(f"the recording changed the survey message: {folder.name}")
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--receive",
                    str(question_path), str(reply_path), str(local)], timeout=90, check=True)
    reply = recorded(reply_path)
    if reply["decoded"]["fields"]["context"] != ident:
        raise ValueError("the WAV reply does not refer to the utterance")
    return {"utterance": heard, "reply": reply}


def run_case(item: tuple[int, dict]) -> dict:
    index, case = item
    ident = case["id"]
    locations = WORK / ident
    fixtures = case["trials"]
    assertion = exchange(locations / "assertion", ident, case["statement"], index * 10,
                         fixtures["complete-exact"])
    receipt = assertion["reply"]["decoded"]
    if receipt["fields"].get("value") != {"act": "assert"}:
        raise ValueError("the receiver did not acknowledge the survey statement")
    questions = {}
    for offset, name in enumerate(TRIALS, 1):
        fixture = fixtures[name]
        flow = exchange(locations / name, ident, {"act": "ask", "ask": case["statement"]["claim"]},
                        index * 10 + offset, fixture, receipt["id"])
        actual = flow["reply"]["decoded"]
        wanted = fixture["result"]
        if wanted["reason"] == "verified-survey":
            if actual["kind"] != "ack" or actual["fields"]["value"] != wanted["reply"]["value"]:
                raise ValueError(f"scope evidence changed over the acoustic exchange: {ident} {name}")
        elif actual["kind"] != "error" or actual["fields"]["detail"] != wanted["reason"]:
            raise ValueError("a short count was treated as an exhaustive survey")
        questions[name] = flow
    return {"id": ident, "text": case["text"], "assertion": assertion, "questions": questions}


def main() -> None:
    audit = audit_current()
    cases = [row for row in audit["requalified"] if row["id"] in SCOPES]
    with ThreadPoolExecutor(max_workers=len(SCOPES)) as workers:
        exchanges = list(workers.map(run_case, enumerate(cases, 841)))
    save(REPORT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent local AWLP reference processes", "model_tokens": None,
                  "command": ["python", "examples/language/survey_scope_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "exchanges": exchanges})
    print(f"Decoded {len(exchanges)} statements and {sum(len(row['questions']) for row in exchanges)} evidence replies.")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--receive":
        receive(*map(Path, sys.argv[2:]))
    else:
        main()
