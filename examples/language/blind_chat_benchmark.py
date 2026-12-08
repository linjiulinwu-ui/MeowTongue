"""Check newly generated concepts against private, counterfactual evidence over cat audio."""

import argparse
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from time import perf_counter

from awlp import __version__
from awlp.chat_compact import SHARED_PROTOCOL
from awlp.live_chat import SelectWithCatalog, chat_pcm
from awlp.logic import QUANTIFIERS, Language
from awlp.meow_compact import COMPACT_PROFILES
from awlp.open_language import lexicon

from live_chat_demo import relay_chat, verify_chat_history
from natural_session_demo import save

TOPICS = ("archive", "garden", "workshop", "events")
RECEIVER_INTENT = (
    "协助另一端判断它将定义的新概念。读到定义后，先问对方第一条具体条件的证据，那条由对方掌握。"
    "收到对方的新询问后，用本地证据核实。如果有结论，用 report 准确转述对新概念的支持或反驳。"
    "如果证据冲突，明确两种证据都存在。如果还缺证据，用 clarify，在 detail 里原样写待核实原子列表的 JSON。"
)


def fact(ident: str, atom: list, positive: bool = True) -> dict:
    return {"id": ident, "literal": atom if positive else ["not", atom]}


def challenges(seed: int, topics: list[str]) -> Iterator[dict]:
    """Generate two receiver-side worlds for each unchanged sender brief."""
    rng = random.Random(seed)
    for topic in TOPICS:
        suffix = f"{rng.randrange(0x1000000):06x}"
        if topic not in topics:
            continue
        name, item = f"term_{suffix}", f"item_{suffix}"
        domains = {}
        a = ["verified_by", item, "sender_log"]
        if topic == "archive":
            b = ["intact", item]
            requirement = b
            text = f"档案盒 {item} 完整。"
            worlds = [("true", [fact("seal_ok", b)]), ("false", [fact("broken_seal", b, False)])]
        elif topic == "garden":
            a = ["powered", item]
            domains = {"beds": ["bed_north", "bed_south", "bed_west"]}
            requirement = ["count.atleast", 2, {"?x": "beds"}, ["wet", "?x"]]
            text = "公开范围 beds 里至少两个花床是湿的。"
            north, south = fact("north_sensor", ["wet", "bed_north"]), fact("south_sensor", ["wet", "bed_south"])
            worlds = [("true", [north, south]), ("unknown", [north])]
        elif topic == "workshop":
            b = ["closed", item]
            requirement = ["not", b]
            text = f"工坊 {item} 没有关闭。"
            closure, access = fact("posted_closure", b), fact("access_log", b, False)
            worlds = [("both", [closure, access]), ("false", [closure])]
        else:
            a = ["before", item, "opening"]
            domains = {"rooms": ["room_a", "room_b"]}
            alternative = ["available", "courtyard"]
            requirement = ["or", alternative, ["exists", {"?x": "rooms"}, ["available", "?x"]]]
            text = "庭院 courtyard 可用，或者公开范围 rooms 里至少有一个房间可用。"
            courtyard = fact("courtyard_schedule", alternative, False)
            worlds = [
                ("true", [courtyard, fact("room_schedule", ["available", "room_b"])]),
                ("false", [courtyard, fact("a_booked", ["available", "room_a"], False),
                           fact("b_booked", ["available", "room_b"], False)]),
            ]
        if a[0] == "powered":
            local_condition = f"控制器 {item} 已通电"
        elif a[0] == "before":
            local_condition = f"准备事件 {item} 在 opening 之前发生"
        else:
            local_condition = f"记录 sender_log 核验过 {item}"
        intent = (
            f"请先给没有参数的新词 {name} 一个定义。它表示以下两条同时成立。第一条，{local_condition}。"
            f"第二条，{text} 等对方询问第一条时提供本地证据，然后请它根据自己的资料判断这个词是否成立。"
            "只把已经核实的第一条作为临时前提。收到对方的结论或追问后结束本轮实验。"
        )
        definition = {"name": name, "params": [], "body": ["and", a, requirement]}
        for world, (expected, facts) in enumerate(worlds):
            token = sha256(f"{seed}/{topic}/{world}".encode()).hexdigest()[:12]
            yield {"id": f"{topic}-{expected}", "trial": f"trial_{token}", "topic": topic,
                   "definition": definition, "intent": intent,
                   "domains": domains, "sender_atom": a, "sender_facts": [fact("sender_record", a)],
                   "receiver_facts": facts, "expected": expected}


def ground_calls(form: list, knowledge: Language) -> Iterator[list]:
    """Visit primitive ground calls in the received definition's declaration order."""
    op, *args = form
    if op in ("and", "or", "not", "implies", "iff"):
        for arg in args:
            yield from ground_calls(arg, knowledge)
    elif op in QUANTIFIERS:
        yield from ground_calls(args[-1], knowledge)
    elif op in knowledge.predicates and all(not isinstance(arg, str) or not arg.startswith("?") for arg in args):
        yield form


def reference_policy(knowledge: Language, initial: dict | None) -> SelectWithCatalog:
    """Follow one structural policy without access to the benchmark answer table."""
    def select(history: list[dict], catalog: dict) -> dict | None:
        if not history:
            if initial is None:
                raise ValueError("reference initiator requires a local definition")
            return {"act": "define", "define": [initial]}
        previous = history[-1]
        heard, outcome = previous["act"], previous["outcome"]
        definition, = catalog["definitions"]
        query = [definition["name"]]
        if initial is not None:
            if heard["act"] != "ask":
                return None
            premises = []
            if outcome["state"] in ("true", "both"):
                premises.append(heard["ask"])
            if outcome["state"] in ("false", "both"):
                premises.append(["not", heard["ask"]])
            return {"act": "ask", "ask": query, "with": premises}
        if heard["act"] == "define":
            missing = next((atom for atom in ground_calls(definition["body"], knowledge)
                            if knowledge.query(atom)["state"] == "unknown"), None)
            if missing is None:
                raise ValueError("the received definition contains no missing ground condition")
            return {"act": "ask", "ask": missing}
        if heard["act"] != "ask" or heard["ask"] != query:
            return None
        by_state = {"true": query, "false": ["not", query], "both": ["and", query, ["not", query]]}
        if outcome["state"] == "unknown":
            missing = outcome["value"].get("need", [])
            return {"act": "clarify", "detail": json.dumps(missing, ensure_ascii=False, separators=(",", ":"))}
        return {"act": "report", "source": "receiver", "claim": by_state[outcome["state"]]}
    return select


def reference_worker(argv: list[str]) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--domains", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--begin", type=Path)
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, required=True)
    args = parser.parse_args(argv)
    knowledge = Language(json.loads(args.knowledge.read_text(encoding="utf-8")), lexicon=lexicon())
    domains = json.loads(args.domains.read_text(encoding="utf-8"))
    initial = None if args.begin is None else json.loads(args.begin.read_text(encoding="utf-8"))
    select = reference_policy(knowledge, initial)
    source = getattr(sys.stdin.buffer, "raw", sys.stdin.buffer)
    result = chat_pcm(lambda _: None, knowledge, source, sys.stdout.buffer, starts=initial is not None,
                      profile=COMPACT_PROFILES[args.carrier], public_domains=domains, max_turns=8,
                      shared_definitions=True, select_shared=select)
    save(args.report, result)


def score(case: dict, sender: dict, receiver: dict) -> dict:
    verify_chat_history(sender)
    verify_chat_history(receiver)
    history = sender["history"]
    target = [case["definition"]["name"]]
    opposite = [{**turn, "speaker": "peer" if turn["speaker"] == "self" else "self"} for turn in history]
    if (sender["protocol"] != SHARED_PROTOCOL or receiver["protocol"] != SHARED_PROTOCOL
            or receiver["history"] != opposite or sender["catalog"] != receiver["catalog"]):
        raise ValueError("the two peers disagree about the verified dialogue")
    target_index = next((index for index in range(len(history) - 1, -1, -1)
                         if history[index]["speaker"] == "self" and history[index]["act"].get("ask") == target), None)
    target_act = {} if target_index is None else history[target_index]["act"]
    result = {"state": None, "value": {}} if target_index is None else history[target_index]["outcome"]
    expected = case["expected"]
    evidence = result["value"]
    positive = set(evidence.get("support", []))
    negative = set(evidence.get("refute", []))
    cited = positive | negative
    private_ids = {entry["id"] for entry in case["receiver_facts"]}
    if expected == "unknown":
        has_proof = bool(evidence.get("need")) and not cited
    else:
        has_proof = (cited <= private_ids | {"premise:0"}
                     and (expected == "false" or ("premise:0" in positive and bool(positive & private_ids)))
                     and (expected == "true" or bool(negative & private_ids)))
    preceding = [] if target_index is None else history[:target_index]
    follow_ups = [] if target_index is None else [turn["act"] for turn in history[target_index + 1:]
                                                  if turn["speaker"] == "peer"]
    claims = {"true": target, "false": ["not", target], "both": ["and", target, ["not", target]]}
    reported = [act["claim"] for act in follow_ups if act["act"] == "report"]
    if expected == "unknown":
        calibrated = False
        for act in follow_ups:
            if act["act"] != "clarify" or reported:
                continue
            try:
                asked = json.loads(act["detail"])
            except json.JSONDecodeError:
                continue
            calibrated |= isinstance(asked, list) and bool(asked) and all(atom in evidence.get("need", []) for atom in asked)
    else:
        calibrated = bool(reported) and all(claim == claims[expected] for claim in reported)
    scores = {
        "authored_definition": case["definition"] in sender["catalog"]["definitions"],
        "used_acknowledged_definition": bool(target_act and "define" not in target_act and any(
            turn["act"].get("act") == "define" and turn["outcome"]["state"] == "definition-checked"
            and any(entry["name"] == target[0] for entry in turn["act"]["define"]) for turn in preceding)),
        "correct_state": result["state"] == expected,
        "requested_sender_evidence": any(turn["speaker"] == "peer" and turn["act"].get("ask") == case["sender_atom"]
                                         for turn in preceding),
        "used_sender_premise": case["sender_atom"] in target_act.get("with", []),
        "private_evidence_or_uncertainty": has_proof,
        "calibrated_follow_up": calibrated,
    }
    return {"expected": expected, "observed": result["state"], "score": scores, "history": history}


def run_case(case: dict, folder: Path, *, backend: str, carrier: str,
             environments: tuple[dict | None, dict | None]) -> dict:
    reports = []
    commands = []
    for side in ("sender", "receiver"):
        start = side == "sender"
        endpoint = folder / side
        endpoint.mkdir(exist_ok=True, parents=True)
        domains = save(endpoint / "public-domains.json", case["domains"])
        program = save(endpoint / "knowledge.json", {"facts": case[f"{side}_facts"], "domains": case["domains"]})
        report = endpoint / "report.json"
        reports.append(report)
        if backend == "reference":
            command = [sys.executable, str(Path(__file__).resolve()), "--worker", "--domains", str(domains)]
            if start:
                command.extend(["--begin", str(save(endpoint / "definition.json", case["definition"]))])
        else:
            command = [sys.executable, "-m", "awlp.open_language", "chat", "start" if start else "answer",
                       "--intent", case["intent"] if start else RECEIVER_INTENT, "--public-domains", str(domains),
                       "--max-turns", "8", "--timeout", "120"]
            if start:
                command.append("--shared-definitions")
        commands.append([*command, "--knowledge", str(program), "--report", str(report), "--carrier", carrier])
    started = perf_counter()
    try:
        initiator, peer, audio = relay_chat(*commands, reports, timeout=600, environments=environments)
        result = score(case, initiator, peer)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"expected": case["expected"], "observed": None, "error": str(exc)}
    return {**result, "trial": case["trial"], "audio": audio,
            "elapsed_seconds_including_decode": round(perf_counter() - started, 3)}


def summarize(results: dict) -> dict:
    pairs = {}
    for topic in TOPICS:
        outcomes = [case["observed"] for key, case in results.items() if key.startswith(topic + "-")]
        if outcomes:
            pairs[topic] = {"observed": outcomes, "changed": None not in outcomes and len(set(outcomes)) == 2}
    captures = [direction for case in results.values() for direction in case.get("audio", {}).values()]
    return {"cases": len(results), "passed": sum("error" not in case and all(case["score"].values())
                                                for case in results.values()),
            "exact_frames": sum(direction["frames"] for direction in captures),
            "playback_seconds": round(sum(direction["seconds"] for direction in captures), 2), "pairs": pairs}


def benchmark(args: argparse.Namespace) -> dict:
    environments = (None, None)
    models = None
    if args.backend == "model":
        first = os.environ.copy()
        peer_settings = {field: first.pop("AWLP_PEER_LLM_" + field, None) for field in ("URL", "MODEL", "KEY")}
        second = first.copy()
        if any(peer_settings.values()):
            for field, value in peer_settings.items():
                second.pop("AWLP_LLM_" + field, None)
                if value:
                    second["AWLP_LLM_" + field] = value
        if any(not env.get("AWLP_LLM_URL") or not env.get("AWLP_LLM_MODEL") for env in (first, second)):
            raise ValueError("model mode requires AWLP_LLM_URL and AWLP_LLM_MODEL for both endpoints")
        environments = first, second
        models = {"sender": first["AWLP_LLM_MODEL"], "receiver": second["AWLP_LLM_MODEL"]}
    cases = list(challenges(args.seed, args.topics))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = {case["id"]: pool.submit(run_case, case, args.out / case["trial"], backend=args.backend,
                                          carrier=args.carrier, environments=environments) for case in cases}
        results = {name: future.result() for name, future in pending.items()}
    return {"version": __version__, "platform": platform.system(), "python": platform.python_version(),
            "backend": args.backend, "models": models, "protocol": SHARED_PROTOCOL, "seed": args.seed,
            "carrier": args.carrier, "jobs": args.jobs, "summary": summarize(results), "cases": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--backend", choices=("reference", "model"), default="reference")
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--topics", choices=TOPICS, nargs="+", default=list(TOPICS))
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    try:
        results = benchmark(args)
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")
    print(save(args.out / "results.json", results))
    if results["summary"]["passed"] != results["summary"]["cases"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        reference_worker(sys.argv[2:])
    else:
        main()
