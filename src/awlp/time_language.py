"""Ground relative calendar expressions into the existing finite-domain language."""

import argparse
from datetime import datetime, time, timedelta
import json
from pathlib import Path
import re

from .open_language import packet

TIME_DOMAIN = "calendar_instants"
TIME_VAR = "?instant"
KINDS = {"schedule": "scheduled_for", "occurrence": "occurs_at"}
DAY_WORDS = {"前天": -2, "昨天": -1, "今天": 0, "明天": 1, "后天": 2}
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})\Z")
_EPOCH = datetime.fromisoformat("1970-01-01T00:00:00+00:00")


def _local(value: str) -> datetime:
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value) or value.endswith("-00:00"):
        raise ValueError("time must have an explicit UTC offset, e.g. 2026-12-02T22:00:00+08:00")
    if not value.endswith("Z") and (int(value[-5:-3]) >= 24 or int(value[-2:]) >= 60):
        raise ValueError("invalid UTC offset")
    return datetime.fromisoformat(value)


def _tick(value: datetime) -> int:
    delta = value - _EPOCH
    return delta.days * 86400 + delta.seconds


def instant(value: str) -> int:
    """Convert a timestamp with an explicit offset to an integer UTC second."""
    return _tick(_local(value))


def day_window(reference: str, day: int | str) -> tuple[int, int]:
    """Return the half-open day at the sender's declared fixed civil offset."""
    reference_time = _local(reference)
    if isinstance(day, str):
        if day not in DAY_WORDS:
            raise ValueError("unknown relative-day word")
        day = DAY_WORDS[day]
    if type(day) is not int:
        raise ValueError("relative day must be an integer")
    try:
        start = datetime.combine(reference_time.date() + timedelta(days=day), time(), reference_time.tzinfo)
        stop = start + timedelta(days=1)
    except OverflowError as exc:
        raise ValueError("relative day lies outside the supported calendar") from exc
    return _tick(start), _tick(stop)


def relative_query(event: str, *, reference: str, day: int | str, candidates: list[str],
                   kind: str = "schedule", mode: str = "when") -> tuple[dict, dict]:
    """Compile a calendar query over its declared candidate instants.

    'when' returns supported, refuted or unresolved candidates within the day.
    'whether' asks if the event matches at least one candidate within the day.
    'none' asks if every candidate in that scope is ruled out. The latter does
    not assert completeness beyond the supplied domain.
    """
    if not isinstance(event, str) or not event.strip() or event.startswith("?"):
        raise ValueError("an explicitly identified event is required")
    if kind not in KINDS or mode not in ("when", "whether", "none"):
        raise ValueError("unknown temporal query kind or mode")
    if not isinstance(candidates, list):
        raise ValueError("candidate instants must be a list")
    start, stop = day_window(reference, day)
    ticks = {instant(value) for value in candidates}
    # Keep out-of-window values out of result rows and canonicalize equivalent representations.
    domain = {TIME_DOMAIN: sorted(tick for tick in ticks if start <= tick < stop)}
    variables = {TIME_VAR: TIME_DOMAIN}
    atom = [KINDS[kind], event, TIME_VAR]
    if mode == "when":
        body = {"act": "ask", "ask": atom, "bind": variables}
    else:
        formula = ["exists", variables, atom]
        body = {"act": "ask", "ask": ["not", formula] if mode == "none" else formula}
    packet(body, 0, domains=domain)
    return body, domain


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--day", required=True, help="relative-day word or an integer offset from the reference")
    parser.add_argument("--candidates", type=Path, required=True, help="JSON list of published candidate instants")
    parser.add_argument("--kind", choices=KINDS, default="schedule")
    parser.add_argument("--mode", choices=("when", "whether", "none"), default="when")
    parser.add_argument("--out", type=Path, required=True, help="write the speech act")
    parser.add_argument("--domains-out", type=Path, required=True, help="write the matching public domains")
    args = parser.parse_args(argv)
    try:
        day = int(args.day) if re.fullmatch(r"[+-]?[0-9]+", args.day) else args.day
        body, domains = relative_query(args.event, reference=args.reference, day=day,
                                       candidates=json.loads(args.candidates.read_text(encoding="utf-8")),
                                       kind=args.kind, mode=args.mode)
        for output, value in ((args.out, body), (args.domains_out, domains)):
            output.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
