"""A receiver-owned booking catalogue with a simulated room calendar."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from awlp.action_exchange import Action, Arguments, Responder
from awlp.logic import Language
from awlp.meow_compact import COMPACT_PROFILES, read_compact, write_compact

BOOK = "room.reserve/1"


def guard(args: Arguments) -> list:
    return ["and", ["bookable", args["room"]], ["le", 9, args["hour"]], ["lt", args["hour"], 19]]


def reserve(db: sqlite3.Connection, args: Arguments, ident: int) -> dict | None:
    room, hour = args["room"], args["hour"]
    cursor = db.execute("INSERT INTO reservations VALUES (?, ?, ?) ON CONFLICT(room, hour) DO NOTHING",
                        (room, hour, ident))
    if cursor.rowcount == 0:
        return None
    return {"room": room, "hour": hour, "reservation": ident}


def receiver(knowledge: Path, ledger: Path) -> Responder:
    local = Language(json.loads(knowledge.read_text(encoding="utf-8")))
    with closing(sqlite3.connect(ledger)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS reservations "
                   "(room TEXT NOT NULL, hour INTEGER NOT NULL, request_id INTEGER NOT NULL, PRIMARY KEY(room, hour))")
    return Responder(local, {BOOK: Action({"room": str, "hour": int}, guard, reserve)}, ledger)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("reply", type=Path)
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    args = parser.parse_args()
    profile = COMPACT_PROFILES[args.carrier]
    message = read_compact(args.request, profile=profile)
    reply = receiver(args.knowledge, args.ledger).receive(message)
    write_compact(reply, args.reply, profile=profile)


if __name__ == "__main__":
    main()
