"""Check drafting and duplex PCM with a deterministic HTTP transport substitute."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from unittest.mock import patch

from awlp import __version__, open_language

from session_demo import run

HERE = Path(__file__).resolve().parent
MOCK_URL = "http://127.0.0.1/v1/chat/completions"
MOCK_MODEL = "awlp-interface-mock"


def save(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def mock_worker(fixtures: Path, trace: Path, argv: list[str]) -> None:
    answers = json.loads(fixtures.read_text(encoding="utf-8"))

    def urlopen(request, *, timeout):
        payload = json.loads(request.data)
        text = payload["messages"][1]["content"]
        if (request.full_url != MOCK_URL or request.get_method() != "POST"
                or timeout != 30 or payload["model"] != MOCK_MODEL or text not in answers):
            raise ValueError("unexpected model request")
        with trace.open("a", encoding="utf-8") as log:
            log.write(json.dumps(payload, ensure_ascii=False) + "\n")
        response = {"choices": [{"message": {"content": json.dumps(answers[text], ensure_ascii=False)}}]}
        return BytesIO(json.dumps(response, ensure_ascii=False).encode())

    with patch.dict(os.environ, AWLP_LLM_URL=MOCK_URL, AWLP_LLM_MODEL=MOCK_MODEL, AWLP_LLM_KEY=""), \
            patch("awlp.agents.urllib.request.urlopen", side_effect=urlopen), \
            patch.object(sys, "argv", [sys.argv[0], *argv]):
        open_language.main()


def verify(folder: Path, carrier: str, *, compact_session: bool = False) -> dict:
    cases = json.loads((HERE / "natural-cases.json").read_text(encoding="utf-8"))
    fixtures = save(folder / "mock-answers.json", {case["text"]: case["draft"] for case in cases.values()})
    trace = folder / "mock-requests.jsonl"
    trace.write_text("", encoding="utf-8")
    mocked = (sys.executable, str(Path(__file__).resolve()), "--mock-worker", str(fixtures), str(trace))
    results = {}
    for name in ("seal", "prints"):
        case = cases[name]
        share = save(folder / f"{name}-share.json", case["share"])
        knowledge = save(folder / f"{name}-peer.json", case["peer"])
        if name == "prints":
            public = save(folder / "prints-public.json", case["domains"])
            checked = folder / "prints-draft.json"
            subprocess.check_output([*mocked, "draft", case["text"], "--domains", str(public), "--out", str(checked)],
                                    stdin=subprocess.DEVNULL, timeout=30)
            report = run(folder / f"{name}.json", knowledge, carrier, source=("--draft", str(checked)), share=share,
                         compact_session=compact_session)
        else:
            report = run(folder / f"{name}.json", knowledge, carrier, source=("--text", case["text"]), share=share,
                         sender_command=mocked, compact_session=compact_session)
        stage = next((i for i, event in enumerate(report["events"])
                      if event["reply"]["fields"]["state"] == "unknown"), None)
        if stage is None or (report["draft"]["goal"] != case["draft"]["goal"]
                or report["events"][stage]["reply"]["fields"]["value"]["need"] != [case["needed"]]
                or report["events"][stage + 1]["request"]["fields"]["value"] != [case["needed"]]
                or report["result"]["fields"]["state"] != "true"
                or report["result"]["fields"]["value"]["support"] != case["support"]
                or case["text"] in json.dumps(report["events"], ensure_ascii=False)
                or report["evidence_rounds"] != 1):
            raise ValueError(f"unexpected protocol trace for {name}")
        results[name] = report

    clarification = folder / "ambiguous.json"
    output = subprocess.check_output(
        [*mocked, "collaborate", "--text", cases["ambiguous"]["text"], "--share",
         str(folder / "seal-share.json"), "--report", str(clarification)],
        stdin=subprocess.DEVNULL, timeout=30,
    )
    declined = json.loads(clarification.read_text(encoding="utf-8"))
    if output or declined["draft"]["status"] != "clarify":
        raise ValueError("ambiguous text generated protocol audio")

    calls = [json.loads(line)["messages"] for line in trace.read_text(encoding="utf-8").splitlines()]
    if [messages[1]["content"] for messages in calls] != [cases[name]["text"] for name in ("seal", "prints", "ambiguous")]:
        raise ValueError("unexpected model requests")
    for messages in calls:
        prompt = messages[0]["content"]
        if any(private in prompt for private in ("sender_private", "peer_private", "private_auxiliary",
                                                  "private_batch", "withheld_batch")):
            raise ValueError("the draft request exposed private facts or domains")
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "carrier": carrier, "compact_session": compact_session, "model": "scripted HTTP transport substitute", "cases": results,
            "clarification": declined, "requests": len(calls), "private_data_sent_to_model": False,
            "clarification_pcm_bytes": len(output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--carrier", default="brief-meow")
    parser.add_argument("--compact-session", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    print(save(args.out / "results.json", verify(args.out, args.carrier, compact_session=args.compact_session)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--mock-worker"]:
        mock_worker(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
    else:
        main()
