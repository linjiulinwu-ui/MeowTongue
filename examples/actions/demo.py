"""Send one booking request to independent WAV receivers with different evidence."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.action_exchange import request
from awlp.logic_syntax import sentence
from awlp.meow_compact import COMPACT_PROFILES, read_compact, write_compact

ROOT = Path(__file__).resolve().parent
BOOK = "room.reserve/1"
REQUEST = request(BOOK, {"room": "studio", "hour": 17}, 430,
                  when=sentence("quiet(studio) and not occupied(studio)"))


def exchange(sent: Path, heard: Path, knowledge: Path, ledger: Path, carrier: str) -> tuple[dict, list[list]]:
    subprocess.run([sys.executable, str(ROOT / "reservation.py"), str(sent), str(heard), "--knowledge",
                    str(knowledge), "--ledger", str(ledger), "--carrier", carrier], check=True)
    decoded = read_compact(heard, profile=COMPACT_PROFILES[carrier])
    with closing(sqlite3.connect(ledger)) as db:
        items = db.execute("SELECT room, hour, request_id FROM reservations ORDER BY room, hour").fetchall()
    return decoded, [list(row) for row in items]


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wav:
        return round(wav.getnframes() / wav.getframerate(), 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="actions-", dir=args.out)).resolve()
    sent = folder / "request.wav"
    generic = folder / "request-generic.wav"
    profile = COMPACT_PROFILES[args.carrier]
    write_compact(REQUEST, generic, profile=profile, symbolic=False)
    write_compact(REQUEST, sent, profile=profile)
    if read_compact(generic, profile=profile) != REQUEST:
        raise ValueError("generic WAV did not reproduce the canonical request")

    replies = {}
    trials = (("open", "available", "open"), ("replay", "available", "open"),
              ("conflicting", "conflicting", "conflicting"), ("missing", "missing", "missing"),
              ("denied", "denied", "denied"))
    for name, knowledge, state in trials:
        heard = folder / f"{name}.wav"
        reply, rows = exchange(sent, heard, ROOT / f"{knowledge}.json", folder / f"{state}.db", args.carrier)
        if reply["fields"].get("context") != REQUEST["id"]:
            raise ValueError("reply did not reference the request")
        replies[name] = {"reply": reply, "calendar": rows, "seconds": duration(heard)}
    pairs = {name: (value["reply"]["fields"]["state"], value["calendar"]) for name, value in replies.items()}
    if (pairs != {"open": ("applied", [["studio", 17, 430]]), "replay": ("applied", [["studio", 17, 430]]),
                  "conflicting": ("blocked", []), "missing": ("blocked", []), "denied": ("blocked", [])}
            or replies["open"]["reply"] != replies["replay"]["reply"]):
        raise ValueError("WAV exchange did not produce the expected durable effects")
    for name, check, evidence in (("conflicting", "requested", "both"), ("missing", "requested", "unknown"),
                                 ("denied", "local", "false")):
        actual = replies[name]["reply"]["fields"]["value"]
        if actual["check"] != check or actual["evidence"]["state"] != evidence:
            raise ValueError("WAV exchange did not preserve the reason an action was blocked")
    result = {"carrier": args.carrier, "request": REQUEST, "request_seconds": duration(sent),
              "generic_request_seconds": duration(generic), "cases": replies}
    (folder / "decoded.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"transcript": str(folder / "decoded.json"), "request_seconds": result["request_seconds"],
                      "outcomes": {name: item[0] for name, item in pairs.items()}}))


if __name__ == "__main__":
    main()
