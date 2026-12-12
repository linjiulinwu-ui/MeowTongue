"""Run seeded blind AWLP trials through two independent recorded-cat PCM endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import mkdtemp
from time import monotonic
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awlp import __version__
from awlp.meow_compact import COMPACT_PROFILES, RATE
from experiments.blind_model_cases import build_cases
from experiments.blind_model_costs import compare_costs
from experiments.blind_model_score import leaked_markers, score
from experiments.blind_model_worker import SUBSTITUTE_MODEL, SUBSTITUTE_URL, run_worker, write_json

_ROLES = ("start", "answer")
_STATES = ("true", "false", "unknown", "both")
_PROVIDER_FIELDS = ("URL", "MODEL", "KEY")
_PROVIDER_GROUPS = ("AWLP_LLM_", "AWLP_PEER_LLM_")


def provider_settings(backend: str, environment: dict) -> dict:
    """Build isolated environment variables and user-visible model names for both workers."""
    if backend not in ("model", "substitute"):
        raise ValueError("unsupported backend")
    common = {key: value for key, value in environment.items()
              if not key.upper().startswith((*_PROVIDER_GROUPS, "R2_"))
              and not key.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD"))}
    common.setdefault("OPENBLAS_NUM_THREADS", "1")
    common.setdefault("PYTHONUTF8", "1")
    settings = []
    for prefix in _PROVIDER_GROUPS:
        if backend == "substitute":
            values = {"URL": SUBSTITUTE_URL, "MODEL": SUBSTITUTE_MODEL, "KEY": ""}
        else:
            values = {field: environment.get(prefix + field, "").strip() for field in _PROVIDER_FIELDS}
            missing = [prefix + field for field in ("URL", "MODEL") if not values[field]]
            if missing:
                raise ValueError("configure " + " and ".join(missing) + " for real models, or use --backend substitute")
            try:
                url = urlsplit(values["URL"])
                secure = url.scheme == "https" or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})
                if not (url.hostname and secure and not (url.username or url.password or url.fragment or url.query)):
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"{prefix}URL requires a valid HTTPS or loopback HTTP chat-completions URL") from exc
        settings.append(values)
    return {role: {"model": fields["MODEL"], "env": {**common, **{
        "AWLP_LLM_" + field: value for field, value in fields.items() if value}}}
            for role, fields in zip(_ROLES, settings, strict=True)}


def _metrics(path: Path) -> dict:
    if not path.exists():
        return {"calls": [], "rejected_outputs": 0}
    return json.loads(path.read_text(encoding="utf-8"))


def _usage(metrics: dict) -> tuple[dict | None, dict]:
    calls = [call for phase in metrics.values() for call in phase["calls"]]
    counts = [call["usage"] for call in calls if call["usage"] is not None]
    coverage = {"requests": len(calls), "with_usage": len(counts)}
    coverage.update(known_lower_bound_tokens=sum(item["total_tokens"] for item in counts) if counts else None,
                    billing_unknown=sum(bool(call.get("billing_unknown")) for call in calls),
                    complete=bool(calls) and len(counts) == len(calls))
    if coverage["billing_unknown"]:
        coverage["complete"] = False
    if not coverage["complete"]:
        return None, coverage
    return {name: sum(count[name] for count in counts) for name in counts[0]}, coverage


def _run_case(case: dict, directory: Path, args: argparse.Namespace, settings: dict, relay, verify) -> dict:
    began = monotonic()
    reports, telemetry, endpoints = [], [], []
    for role in _ROLES:
        folder = directory / case["id"] / role
        folder.mkdir(parents=True)
        card = folder / "card.json"
        write_json(card, {"domains": case["domains"], **case["roles"][role]})
        reports.append(folder / "report.json")
        telemetry.append(folder / "metrics.json")
        endpoints.append([sys.executable, str(Path(__file__).resolve()), "--worker", "--role", role,
                          "--card", str(card), "--report", str(reports[-1]), "--metrics", str(telemetry[-1]),
                          "--backend", args.backend, "--carrier", args.carrier, "--timeout", str(args.timeout)])
    row = {"trial": case, "pcm_verified": False, "passed": False}
    try:
        start, answer, audio = relay(*endpoints, reports, timeout=args.timeout * 5,
                                     capture_folder=directory / case["id"],
                                     environments=tuple(settings[role]["env"] for role in _ROLES))
        for report in (start, answer):
            verify(report)
        row.update(pcm_verified=True, audio=audio, endpoints={"start": start, "answer": answer})
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        row["error"] = "PCM session timed out" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
    metrics = {role: _metrics(path) for role, path in zip(_ROLES, telemetry, strict=True)}
    # A worker killed after HTTP completion may have a stale metrics checkpoint.
    snapshots = [json.loads(path.read_text(encoding="utf-8")) for path in (directory / "calls").glob("*.json")
                 if path.name.startswith(case["id"] + "-")]
    for call in snapshots:
        phase = metrics[call["role"]]
        calls = phase["calls"]
        if all(item.get("call_id") != call["call_id"] for item in calls):
            if calls and calls[-1]["decision"] == "pending":
                calls.pop()
            calls.append(call)
            phase["rejected_outputs"] = sum(item["decision"] == "rejected" for item in calls)
    row["model_calls"] = metrics
    row["invalid"] = any(call.get("verdict") == "INVALID" for call in snapshots)
    tokens, row["usage_coverage"] = _usage(metrics)
    row["model_tokens"] = tokens
    row["rejected_outputs"] = sum(metric["rejected_outputs"] for metric in metrics.values())
    row["session_wall_seconds"] = monotonic() - began
    if row["pcm_verified"]:
        grading = score(case, start["history"], row["rejected_outputs"])
        wire_markers = leaked_markers([start["wire"], answer["wire"]], case)
        grading["unauthorized_markers"] = sorted(set(grading["unauthorized_markers"]) | set(wire_markers))
        grading["checks"]["no_unauthorized_evidence"] = not grading["unauthorized_markers"]
        row["invalid"] = row["invalid"] or bool(grading["unauthorized_markers"])
        grading["passed"] = not row["invalid"] and all(grading["checks"].values())
        row.update(score=grading, passed=grading["passed"], costs=compare_costs(start, audio, args.carrier, tokens))
    row["trial_wall_seconds"] = monotonic() - began
    return row


def summarize(rows: list[dict]) -> dict:
    summaries = {state: {"trials": 0, "passed": 0} for state in _STATES}
    costs: dict[str, dict] = {}
    scored = [row for row in rows if "score" in row]
    for row in rows:
        state = summaries[row["trial"]["gold"]["expected"]]
        state["trials"] += 1
        state["passed"] += row["passed"]
        for name, cost in row.get("costs", {}).items():
            total = costs.setdefault(name, {"acknowledged_turns": 0, "useful_turns": 0, "serialized_bytes": 0, "audio_seconds": 0.0})
            total["acknowledged_turns"] += cost["effective_semantics"].get(
                "acknowledged_turns", cost["effective_semantics"]["useful_turns"])
            total["useful_turns"] += cost["effective_semantics"]["useful_turns"]
            total["serialized_bytes"] += cost["serialized_bytes"]
            total["audio_seconds"] += cost["audio_seconds"]
    tokens, coverage = _usage({str(index): {"calls": [call for metric in row["model_calls"].values()
                                                      for call in metric["calls"]]}
                               for index, row in enumerate(rows)})
    successes = sum(row["passed"] for row in rows)
    endpoints = {role: _usage({str(i): row["model_calls"][role] for i, row in enumerate(rows)})
                 for role in _ROLES}
    return {"tokens_per_success": tokens["total_tokens"] / successes if tokens and successes else None,
            "endpoint_usage": {role: {"tokens": total, "coverage": covered}
                               for role, (total, covered) in endpoints.items()},
            "trials": len(rows), "pcm_verified": sum(row["pcm_verified"] for row in rows),
            "passed": sum(row["passed"] for row in rows),
            "leakage_checked": len(scored),
            "leaking_trials": sum(not row["score"]["checks"]["no_unauthorized_evidence"] for row in scored),
            "rejected_outputs": sum(row["rejected_outputs"] for row in rows),
            "by_expected_state": summaries, "paired_cost_totals": costs,
            "model_tokens": tokens, "usage_coverage": coverage}


def _print_summary(report: dict, out: Path) -> None:
    summary = report["summary"]
    print(f"{report['backend']}: {summary['passed']}/{summary['trials']} passed, "
          f"{summary['pcm_verified']} PCM verified, {summary['rejected_outputs']} outputs rejected")
    print("expected  passed  trials")
    for state, count in summary["by_expected_state"].items():
        print(f"{state:<9} {count['passed']:>6} {count['trials']:>7}")
    print("representation      turns     bytes   PCM seconds")
    for name, cost in summary["paired_cost_totals"].items():
        print(f"{name:<19} {cost['acknowledged_turns']:>5} {cost['serialized_bytes']:>9} {cost['audio_seconds']:>13.2f}")
    print(f"model tokens: {summary['model_tokens']} ({summary['usage_coverage']})")
    print(f"raw results: {out}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("model", "substitute"), default="model")
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    parser.add_argument("--timeout", type=float, default=120, help="per-turn PCM timeout in seconds")
    if argv[:1] == ["--worker"]:
        parser.add_argument("--role", choices=_ROLES, required=True)
        for path in ("card", "report", "metrics"):
            parser.add_argument("--" + path, type=Path, required=True)
        return run_worker(**{("card_path" if key == "card" else key): value
                             for key, value in vars(parser.parse_args(argv[1:])).items()})
    parser.add_argument("--n", type=int, default=12)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--capture-dir", type=Path, help="New directory for local call bodies, metrics and PCM")
    args = parser.parse_args(argv)
    if args.n < 1 or args.jobs < 1 or not 0 < args.timeout <= 3600:
        parser.error("n and jobs must be positive, timeout must be greater than 0 and at most 3600")
    try:
        settings = provider_settings(args.backend, dict(os.environ))
    except ValueError as exc:
        parser.error(str(exc))
    sys.path.insert(0, str(ROOT / "examples" / "language"))
    from live_chat_demo import relay_chat, verify_chat_history

    version = __version__.rsplit(".", 1)[-1]
    label = "real" if args.backend == "model" else args.backend
    out = args.out or ROOT / "experiments" / "results" / f"blind-models-{label}-{version}.json"
    cases = build_cases(args.seed, args.n)
    began = monotonic()
    work = ROOT / "runs" / "blind-model-dev59"
    work.mkdir(parents=True, exist_ok=True)
    if args.capture_dir:
        capture = args.capture_dir
        if capture.exists():
            parser.error("--capture-dir must be new")
        capture.mkdir(parents=True)
    else:
        capture = Path(mkdtemp(prefix=f"{label}-", dir=work))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = pool.map(lambda case: _run_case(case, capture, args, settings, relay_chat, verify_chat_history), cases)
        rows = []
        for row in results:
            rows.append(row)
            print(f"[{len(rows)}/{len(cases)}] {row['trial']['topic']}: "
                  f"{'pass' if row['passed'] else 'fail'}", file=sys.stderr, flush=True)
    records = [call for row in rows for phase in row["model_calls"].values()
               for call in phase["calls"] if "call_id" in call]
    with (capture / "calls.jsonl").open("w", encoding="utf-8") as stream:
        for call in sorted(records, key=lambda item: item["started_at"]):
            stream.write(json.dumps(call) + "\n")
    report = {"capture_dir": str(capture), "family_status": "family_unverified",
              "views": {"semantic": "legacy_blind_cases", "wire": "AWLP digital PCM",
                        "model": "intent + recent history with rule outcomes + catalog"},
              "version": __version__, "command": ["python", "experiments/run_blind_models.py", *argv],
              "date": datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
              "environment": {"os": platform.platform(), "python": platform.python_version()},
              "backend": args.backend, "models": {role: config["model"] for role, config in settings.items()},
              "seed": args.seed, "n": args.n, "jobs": args.jobs, "timeout_seconds": args.timeout,
              "carrier": args.carrier, "pcm_sample_rate_hz": RATE, "trial_wall_seconds": monotonic() - began,
              "summary": summarize(rows), "cases": rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, report)
    _print_summary(report, out)
    return int(report["summary"]["passed"] != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
