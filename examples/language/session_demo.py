"""Run separate open-codebook peers connected only by two raw PCM streams."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import platform
import subprocess
import sys
from typing import BinaryIO

from awlp import __version__, codec
from awlp.logic_dialogue import ASK_INDEXED, DEFINE, SUPPLY
from awlp.meow_compact import RATE
from awlp.meow_input import iter_pcm, write_pcm


HERE = Path(__file__).resolve().parent


def transfer(source: BinaryIO, sink: BinaryIO) -> bytearray:
    pcm = bytearray()
    with source, sink:
        while block := source.read1(8192):
            pcm.extend(block)
            write_pcm((block,), sink)
    return pcm


def run(out: Path, knowledge: Path, carrier: str, *,
        source: tuple[str, ...] = (str(HERE / "session-goal.json"),),
        share: Path = HERE / "session-share.json", sender_command: tuple[str, ...] | None = None,
        compact_session: bool = False, askable: Path | None = None) -> dict:
    app = [sys.executable, "-m", "awlp.open_language"]
    initiator = [*(sender_command or app), "collaborate", *source, "--share", str(share),
                 "--report", str(out), "--carrier", carrier]
    peer = [*app, "peer", "--knowledge", str(knowledge)]
    if askable is not None:
        peer.extend(("--askable", str(askable)))
    if compact_session:
        initiator.append("--compact-session")
        peer.append("--compact-session")
    with subprocess.Popen(initiator, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(peer, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b, \
            ThreadPoolExecutor(max_workers=2) as routes:
        sent = routes.submit(transfer, a.stdout, b.stdin)
        received = routes.submit(transfer, b.stdout, a.stdin)
        try:
            if a.wait(timeout=120) or b.wait(timeout=30):
                raise ValueError("a collaboration endpoint exited unsuccessfully")
        finally:
            for endpoint in (a, b):
                if endpoint.poll() is None:
                    endpoint.kill()
                    endpoint.wait()
    report = json.loads(out.read_text(encoding="utf-8"))
    for direction, pcm in (("request", sent.result()), ("reply", received.result())):
        actual = [codec.encode(frame.message) for frame in iter_pcm(BytesIO(pcm), RATE)]
        expected = [codec.encode(event[direction]) for event in report["events"]]
        if actual != expected:
            raise ValueError(f"{direction} capture differed from the protocol report")
        report[f"{direction}_audio_seconds"] = len(pcm) / (2 * RATE)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--carrier", default="brief-meow")
    parser.add_argument("--compact-session", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    variants = {
        "sensor": (HERE / "moisture-knowledge.json", ["authorized", "operator_A", "start", "press_A"], True,
                   {"cover-reading", "local-moisture-limit", "premise:0"}),
        "access": (HERE / "session-peer-authorization.json", ["wet", "cover_A"], False, {"local-denial", "premise:0"}),
    }
    results = {}
    for name, (source, missing, negative, support) in variants.items():
        report = run(args.out / f"{name}.json", source, args.carrier, compact_session=args.compact_session)
        events = report["events"]
        body = events[3]["request"]["fields"]["value"]
        if ([event["request"]["fields"].get("action") for event in events[1:4]] != [DEFINE, ASK_INDEXED, SUPPLY]
                or events[2]["reply"]["fields"]["value"]["need"] != [missing]
                or body != [["not", missing] if negative else missing]
                or report["result"]["fields"]["state"] != "true"
                or set(report["result"]["fields"]["value"]["support"]) != support
                or report["evidence_rounds"] != 1
                or events[-1]["reply"]["fields"]["state"] != "closed"):
            raise ValueError(f"unexpected collaboration for {name}")
        results[name] = report
    outcome = {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
               "carrier": args.carrier, "compact_session": args.compact_session, "cases": results}
    result = args.out / "results.json"
    result.write_text(json.dumps(outcome, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
