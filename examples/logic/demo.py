"""Ask, inspect the decoded evidence request, and supply a private premise."""
import argparse
from functools import partial
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

from awlp.meow_packet import write_packet
from awlp.meow_compact import COMPACT_PROFILES, write_compact

EXAMPLE = Path(__file__).resolve().parent


def exchange(question: dict, folder: Path, carrier: str) -> dict:
    ident = question["id"]
    outbound, inbound = folder / f"ask-{ident}.wav", folder / f"answer-{ident}.wav"
    writer = write_packet if carrier == "cat" else partial(write_compact, profile=COMPACT_PROFILES[carrier])
    writer(question, outbound)
    command = [sys.executable, "-m", "awlp.meow"]
    subprocess.run([*command, "reason", str(outbound), str(inbound),
                    "--knowledge", str(EXAMPLE / "knowledge.json"), "--carrier", carrier], check=True)
    return json.loads(subprocess.check_output([*command, "decode", str(inbound), "--carrier", carrier]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--deny", action="store_true", help="supply the opposite authorization")
    parser.add_argument("--carrier", choices=("cat", *COMPACT_PROFILES), default="cat")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="logic-", dir=args.out)).resolve()
    original = json.loads((EXAMPLE / "question.json").read_text(encoding="utf-8"))

    # A's observation stays local until B asks about its atom.
    private = {("authorized", "lab"): not args.deny}
    first = exchange(original, folder, args.carrier)
    if first["kind"] != "ack" or first["fields"]["context"] != original["id"]:
        raise ValueError("invalid answer")
    needed = first["fields"]["value"].get("need", [])
    premises = [atom if private[tuple(atom)] else ["not", atom]
                for atom in needed if tuple(atom) in private]
    if not premises:
        raise ValueError("the answer did not request an available premise")
    follow_up = {
        **original, "id": original["id"] + 1,
        "fields": {**original["fields"], "context": first["id"],
                   "value": {**original["fields"]["value"], "with": premises}},
    }
    second = exchange(follow_up, folder, args.carrier)
    if second["kind"] != "ack" or second["fields"]["context"] != follow_up["id"]:
        raise ValueError("invalid follow-up answer")
    transcript = folder / "decoded.json"
    transcript.write_text(json.dumps([original, first, follow_up, second], indent=2), encoding="utf-8")
    print(json.dumps({"transcript": str(transcript), "before": first["fields"]["state"],
                      "after": second["fields"]["state"]}))


if __name__ == "__main__":
    main()
