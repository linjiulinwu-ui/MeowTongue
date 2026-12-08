"""Run both production dialogue commands with PCM as their only shared input."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from threading import Thread
from typing import Literal
import wave
import zlib

from awlp.codec import encode
from awlp import __version__, logic_packed_reply
from awlp.logic_dialogue import (
    ASK, ASK_DEFINED, ASK_INDEXED, COMPACT_OPEN_FIELD, COMPACT_TURN_FIELD, DEFINE, DEFINITION_REF,
    DEFINITIONS_FIELD, INDEXED_DEFINITIONS_FIELD, REVISE, REVISION_FIELD, expand_calls,
)
from awlp.meow_compact import BINDINGS_RAW, BINDINGS_ZLIB, COMPACT_PROFILES, RATE, _payload, compact_pcm, scan_compact
from awlp.meow_input import write_pcm
from awlp.meow_scan import cue

from pcm_dialogue_demo import HERE, WORDS, write_recording

SCRIPT = """/open
样品在实验室吗？
样品在哪里，并且那里没有关闭吗？
/supply [["not", ["closed", "lab"]]]
有没有地点关闭了？
/close
"""
REFERENT_SCRIPT = """/open
样品在哪里？
那里没有关闭吗？
谁拥有样品？
这个人拥有样品吗？
玛雅拥有样品吗？
它在西实验室吗？
/close
"""
REVISION_SCRIPT = """/open
获准进入西实验室，并且西实验室关闭了吗？
/supply [["authorized", "lab"]]
/revise {"remove":[["authorized","lab"]]}
/supply [["authorized", "lab"]]
/revise {"remove":[["authorized","lab"]],"add":[["not",["authorized","lab"]]]}
西实验室关闭了吗？
/close
"""
ASSUMPTION_SCRIPT = """/open
样品在哪里？
假设获准进入那里，并且文件夹在那里，能从调度中心到那里吗？
能从调度中心到西实验室吗？
/close
"""
FOLLOW_UP_SCRIPT = """/open
西实验室没有关闭吗？
那东实验室呢？
实验室呢？
What about the corridor?
/close
"""
SHARED_QUERIES = [
    {"ask": ["可交接", "lab"]},
    {"ask": ["and", ["closed", "lab"], ["可进入", "lab"]]},
    {"ask": ["可进入", "lab"]},
]


DefinitionMode = Literal["shared", "repeat", "indexed"]


def definition_commands(mode: DefinitionMode, declarations: list) -> str:
    lines = ["/open"]
    if mode != "repeat":
        lines.append("/define " + json.dumps(declarations, ensure_ascii=False))
    for index, query in enumerate(SHARED_QUERIES):
        command = "/ask" if mode == "repeat" else "/ask-defined"
        payload = {**query, "define": declarations} if mode == "repeat" else query
        lines.append(command + " " + json.dumps(payload, ensure_ascii=False))
        if index == 0:
            lines.append('/supply [["authorized", "lab"]]')
    return "\n".join([*lines, "/close", ""])


def run(folder: Path, carrier: str, *, referents: bool = False, revision: bool = False, assumptions: bool = False,
        compact_turns: bool = False, compact_open: bool = False, definitions: bool = False,
        definition_mode: DefinitionMode | None = None, packed_replies: bool = False, follow_ups: bool = False) -> dict:
    script = folder / "commands.txt"
    if definition_mode:
        declarations = json.loads((HERE / "definitions.json").read_text(encoding="utf-8"))
        scenario = definition_mode
        commands = definition_commands(definition_mode, declarations)
        knowledge = HERE / "definition_knowledge.json"
    elif definitions:
        declarations = json.loads((HERE / "definitions.json").read_text(encoding="utf-8"))
        drafted = json.dumps({"ask": ["可交接", "lab"], "define": declarations}, ensure_ascii=False)
        scenario = "definitions"
        commands = f'/open\n/ask {drafted}\n/supply [["authorized", "lab"]]\n/close\n'
        knowledge = HERE / "definition_knowledge.json"
    elif revision:
        scenario, commands = "revision", REVISION_SCRIPT
        knowledge = HERE / "revision_knowledge.json"
    elif assumptions:
        scenario, commands = "assumptions", ASSUMPTION_SCRIPT
        knowledge = HERE / "assumption_knowledge.json"
    elif follow_ups:
        scenario, commands = "follow-ups", FOLLOW_UP_SCRIPT
        knowledge = HERE / "scope-knowledge.json"
    elif referents:
        scenario, commands = "referents", REFERENT_SCRIPT
        knowledge = HERE / "referent_knowledge.json"
    else:
        scenario, commands = "evidence", SCRIPT
        knowledge = HERE / "console_knowledge.json"
    script.write_text(commands, encoding="utf-8")
    report = folder / "events.jsonl"
    base = [sys.executable, "-m", "awlp.meow"]
    initiator = [*base, "converse", "--pcm", "--script", str(script), "--report", str(report),
                 "--lexicon", str(WORDS), "--language", str(HERE / "public-language.json"),
                 "--scope", "places", "--carrier", carrier, "--timeout", "40", "--delta"]
    if referents:
        initiator.extend(("--scope", "actors"))
    if definitions or definition_mode:
        initiator.extend(("--scope", "items"))
    if definition_mode == "shared":
        initiator.append("--definitions")
    if definition_mode == "indexed":
        initiator.append("--indexed-definitions")
    if revision:
        initiator.append("--revision")
    if compact_turns:
        initiator.append("--compact-turns")
    if compact_open:
        initiator.append("--compact-open")
    responder = [*base, "respond-live", "--lexicon", str(WORDS),
                 "--knowledge", str(knowledge), "--dense-logic", "--compact-bindings"]
    if packed_replies:
        responder.append("--packed-replies")
    sent, returned = bytearray(), bytearray()
    errors = []

    def route(outgoing, incoming, recorded):
        try:
            with outgoing, incoming:
                while block := outgoing.read1(8192):
                    recorded.extend(block)
                    write_pcm((block,), incoming)
        except OSError as exc:
            errors.append(str(exc))

    with subprocess.Popen(initiator, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as a, \
            subprocess.Popen(responder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as b:
        workers = (Thread(target=route, args=(a.stdout, b.stdin, sent), daemon=True),
                   Thread(target=route, args=(b.stdout, a.stdin, returned), daemon=True))
        for worker in workers:
            worker.start()
        try:
            a.wait(timeout=100)
            b.wait(timeout=30)
        finally:
            for child in (a, b):
                if child.poll() is None:
                    child.kill()
                    child.wait()
            for worker in workers:
                worker.join(timeout=5)
        if a.returncode or b.returncode or errors or any(worker.is_alive() for worker in workers):
            raise ValueError(f"console endpoints did not complete: {a.returncode}, {b.returncode}, {errors}")

    events = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    requests = [event["message"] for event in events if event["event"] == "send"]
    replies = [event for event in events if event["event"] == "reply"]
    states = [event["message"]["fields"]["state"] for event in replies]
    shared_states = ["ready", "defined", "unknown", "true", "false", "unknown", "closed"]
    expected = {"shared": shared_states, "indexed": shared_states,
                "repeat": ["ready", "unknown", "true", "false", "unknown", "closed"],
                "definitions": ["ready", "unknown", "true", "closed"],
                "revision": ["ready", "unknown", "true", "unknown", "true", "false", "true", "closed"],
                "assumptions": ["ready", "bindings", "true", "unknown", "closed"],
                "follow-ups": ["ready", "false", "true", "true", "closed"],
                "referents": ["ready", "bindings", "true", "bindings", "true", "true", "closed"],
                "evidence": ["ready", "bindings", "bindings", "true", "closed"]}[scenario]
    if states != expected:
        raise ValueError("unexpected reply states")
    if (replies[0]["message"]["fields"].get(COMPACT_TURN_FIELD) == 1) != compact_turns:
        raise ValueError("unexpected compact-turn negotiation")
    if (replies[0]["message"]["fields"].get(COMPACT_OPEN_FIELD) == 1) != compact_open:
        raise ValueError("unexpected compact-open negotiation")
    clarified = [event for event in events if event["event"] == "clarify"]
    if len(clarified) != (1 if scenario in ("referents", "evidence", "follow-ups") else 0) or any(
        event["event"] in ("timeout", "command-error") or "referent_error" in event for event in events
    ):
        raise ValueError("ambiguity or command recovery failed")
    if definition_mode:
        first_question = 1 if definition_mode == "repeat" else 2
        if (replies[first_question]["message"]["fields"]["value"]["need"] != [["authorized", "lab"]]
                or replies[first_question + 1]["message"]["fields"]["value"]["support"] != ["f1", "f2", "premise:0"]):
            raise ValueError("definition or evidence changed during the exchange")
        if definition_mode != "repeat":
            approval = replies[1]["message"]
            action = ASK_INDEXED if definition_mode == "indexed" else ASK_DEFINED
            questions = [item["fields"] for item in requests if item["fields"].get("action") == action]
            names = tuple(item["name"] for item in declarations)
            restored = [{**fields["value"], "ask": expand_calls(fields["value"]["ask"], names)} for fields in questions]
            if (replies[0]["message"]["fields"].get(DEFINITIONS_FIELD) != 1
                    or (replies[0]["message"]["fields"].get(INDEXED_DEFINITIONS_FIELD) == 1) != (definition_mode == "indexed")
                    or requests[1]["fields"].get("action") != DEFINE
                    or requests[1]["fields"]["value"] != declarations
                    or restored != SHARED_QUERIES
                    or any(fields[DEFINITION_REF] != approval["id"] for fields in questions)):
                raise ValueError("question references did not resolve to the confirmed declarations")
        elif [item["fields"]["value"] for item in requests if item["fields"].get("action") == ASK] != [
            {**query, "define": declarations} for query in SHARED_QUERIES
        ]:
            raise ValueError("baseline did not send the same definitions with each question")
    elif definitions:
        if (requests[1]["fields"]["value"]["define"] != declarations
                or replies[1]["message"]["fields"]["value"]["need"] != [["authorized", "lab"]]
                or replies[2]["message"]["fields"]["value"]["support"] != ["f1", "f2", "premise:0"]):
            raise ValueError("definition or evidence changed during the exchange")
    elif revision:
        confirmed = replies[0]["message"]["fields"].get(REVISION_FIELD)
        expected_revisions = [{"remove": [["authorized", "lab"]], "add": []},
                              {"remove": [["authorized", "lab"]], "add": [["not", ["authorized", "lab"]]]}]
        revisions = [item["fields"]["value"] for item in requests if item["fields"].get("action") == REVISE]
        if (confirmed != 1 or revisions != expected_revisions
                or replies[6]["message"]["fields"]["value"].get("support") != ["private-close"]):
            raise ValueError("the revision exchange did not preserve the responder's private evidence")
    elif assumptions:
        choices = replies[1]["message"]["fields"]["value"]["rows"]
        positive = [row["bind"]["?q_place"] for row in choices if row["state"] == "true"]
        proof = replies[2]["message"]["fields"]["value"]["support"]
        grounded = {"ask": ["reachable", "hub", "lab"]}
        evidence = [["authorized", "lab"], ["located", "folder", "lab"]]
        if (positive != ["lab"] or any(row["state"] != "false" for row in choices if row["state"] != "true")
                or requests[2]["fields"]["value"] != {**grounded, "with": evidence}
                or requests[3]["fields"]["value"] != grounded
                or set(proof) != {"premise:0", "premise:1", "private-open", "private-route"}):
            raise ValueError("assumption grounding, local proof or scope changed")
    elif follow_ups:
        expected_queries = [{"ask": ["not", ["closed", place]]} for place in ("lab", "east_lab", "junction")]
        seen = [item["fields"]["value"] for item in requests if item["fields"].get("action") == ASK]
        grounds = [replies[index]["message"]["fields"]["value"].get(key)
                   for index, key in ((1, "refute"), (2, "support"), (3, "support"))]
        if (seen != expected_queries or grounds != [["f7"], ["f9"], ["f10"]]
                or [option["id"] for option in clarified[0]["options"]] != ["east_lab", "lab"]):
            raise ValueError("follow-up role, negation, proof or clarification changed")
    elif referents:
        if ([option["id"] for option in clarified[0]["options"]] != ["maya", "mei"]
                or requests[2]["fields"]["value"]["ask"] != ["not", ["closed", "lab"]]
                or requests[5]["fields"]["value"]["ask"] != ["located", "sample", "lab"]):
            raise ValueError("the grounded requests or ambiguity candidates differ")
    else:
        updated = replies[2]["message"]["fields"]["value"]["rows"]
        if {row["bind"]["?q_place"] for row in updated if row["state"] == "true"} != {"lab"}:
            raise ValueError("the received evidence did not identify the west lab")
    wire_replies = [event.get("wire_message", event["message"]) for event in replies]
    for name, samples, packets in (
        ("initiator", sent, requests),
        ("responder", returned, wire_replies),
    ):
        audio = folder / f"{name}.wav"
        write_recording(audio, samples)
        captured = list(scan_compact(audio))
        if [encode(frame.message) for frame in captured] != [encode(packet) for packet in packets]:
            raise ValueError(f"{name} recording differs from the decoded events")
        if scenario in ("assumptions", "follow-ups"):
            frame = captured[2]
            start, end = (round(time * RATE) * 2 for time in (frame.start_seconds, frame.end_seconds))
            prefix = "conditional" if assumptions else "follow-up"
            part = "question" if name == "initiator" else "reply"
            clip = folder / f"{prefix}-{part}.wav"
            write_recording(clip, samples[start:end])
            decoded, = scan_compact(clip)
            if encode(decoded.message) != encode(frame.message):
                raise ValueError("isolated conditional clip differs from the captured frame")
            clip.with_suffix(".srt").write_text(cue(1, decoded), encoding="utf-8")
    packed_count = relative_count = 0
    if packed_replies:
        profile = COMPACT_PROFILES[carrier]
        options = {"dense_logic": True, "compact_bindings": True, "packed_replies": True,
                   "compact_turns": compact_turns, "compact_open": compact_open}
        reproduced = b"".join(block for packet in wire_replies for block in compact_pcm(packet, profile=profile, **options))
        if reproduced != returned:
            raise ValueError("responder capture differs from the selected reply formats")
        for packet in wire_replies:
            control, body = _payload(packet, True, profile, False, False, **options)
            if control == BINDINGS_ZLIB:
                body = zlib.decompress(body)
            if control in (BINDINGS_RAW, BINDINGS_ZLIB) and body[0] == logic_packed_reply.MARKER:
                packed_count += 1
                relative_count += bool(body[1] & logic_packed_reply.RELATIVE)
    return {"carrier": carrier, "scenario": scenario, "compact_turns": compact_turns, "compact_open": compact_open,
            "packed_replies": packed_count, "relative_packed_replies": relative_count,
            "reply_states": states, "decoded_recorded_frames": len(requests) + len(replies),
            "clarification_transmitted": False, "events": events}


def compare_definitions(folder: Path, carrier: str, *, indexed: bool = False, packed_replies: bool = False) -> dict:
    modes = ("shared", "indexed" if indexed else "repeat")
    comparison = {}
    for mode in modes:
        path = folder / mode
        path.mkdir()
        result = run(path, carrier, compact_open=True, compact_turns=True,
                     definition_mode=mode, packed_replies=packed_replies)
        requests = [event["message"] for event in result["events"] if event["event"] == "send"]
        replies = [event["message"]["fields"].get("value") for event in result["events"]
                   if event["event"] == "reply" and event["message"]["fields"]["state"] not in ("ready", "defined", "closed")]
        with wave.open(str(path / "initiator.wav"), "rb") as wav:
            captured = wav.readframes(wav.getnframes())
            initiator_samples = wav.getnframes()
        with wave.open(str(path / "responder.wav"), "rb") as wav:
            responder_samples = wav.getnframes()
        frames = []
        offset = 0
        for index, packet in enumerate(requests):
            blocks = compact_pcm(packet, profile=COMPACT_PROFILES[carrier], dense_logic=True,
                                 compact_open=True, compact_turns=index > 0)
            pcm = b"".join(blocks)
            if captured[offset:offset + len(pcm)] != pcm:
                raise ValueError("initiator recording differs from the exact emitted waveform")
            offset += len(pcm)
            action = packet["fields"].get("action")
            frames.append({"action": action, "samples": len(pcm) // 2})
            if action in (ASK, ASK_DEFINED, ASK_INDEXED) and not (path / "first-question.wav").exists():
                clip = path / "first-question.wav"
                write_recording(clip, pcm)
                decoded, = scan_compact(clip)
                if encode(decoded.message) != encode(packet):
                    raise ValueError("standalone question capture differs")
                clip.with_suffix(".srt").write_text(cue(1, decoded), encoding="utf-8")
                if action == ASK_INDEXED:
                    fields = decoded.message["fields"]
                    declarations, = [request["fields"]["value"] for request in requests
                                     if request["fields"].get("action") == DEFINE]
                    names = tuple(item["name"] for item in declarations)
                    resolved = {**fields["value"], "ask": expand_calls(fields["value"]["ask"], names)}
                    readable = replace(decoded, message={**decoded.message, "fields": {**fields, "value": resolved}})
                    (path / "first-question-resolved.srt").write_text(cue(1, readable), encoding="utf-8")
        if offset != len(captured):
            raise ValueError("initiator recording has unexpected samples")
        result["initiator_frames"] = frames
        result["logic_results"] = replies
        result["query_seconds"] = sum(row["samples"] for row in frames
                                      if row["action"] in (ASK, ASK_DEFINED, ASK_INDEXED)) / RATE
        result["total_audio_seconds"] = (initiator_samples + responder_samples) / RATE
        comparison[mode] = result
    if comparison[modes[0]]["logic_results"] != comparison[modes[1]]["logic_results"]:
        raise ValueError("baseline and shared-definition logic results differ")
    return {"version": __version__, "pcm_rate": RATE, "carrier": carrier, **comparison}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--carrier", default="rhythmic-meow")
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument("--referents", action="store_true", help="exercise references to previous turns")
    scenario.add_argument("--revision", action="store_true", help="withdraw and correct evidence")
    scenario.add_argument("--assumptions", action="store_true", help="ground and compose temporary premises")
    scenario.add_argument("--follow-ups", action="store_true", help="restore the predicate in short follow-up questions")
    scenario.add_argument("--definitions", action="store_true", help="define words and supply a missing fact")
    scenario.add_argument("--compare-shared-definitions", action="store_true",
                          help="measure the same questions with shared or resent definitions")
    scenario.add_argument("--compare-indexed-definitions", action="store_true",
                          help="measure the same shared questions with names or definition indices")
    parser.add_argument("--compact-turns", action="store_true", help="negotiate shorter dialogue identifiers")
    parser.add_argument("--compact-open", action="store_true", help="use compact announcements at session opening")
    parser.add_argument("--packed-replies", action="store_true", help="use packed logic evidence when shorter")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="console-dialogue-", dir=args.out)).resolve()
    result = folder / "decoded.json"
    if args.compare_shared_definitions or args.compare_indexed_definitions:
        report = compare_definitions(folder, args.carrier, indexed=args.compare_indexed_definitions,
                                     packed_replies=args.packed_replies)
    else:
        report = run(folder, args.carrier, referents=args.referents, revision=args.revision, assumptions=args.assumptions,
                     compact_turns=args.compact_turns, compact_open=args.compact_open, definitions=args.definitions,
                     packed_replies=args.packed_replies, follow_ups=args.follow_ups)
    result.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(result)}))


if __name__ == "__main__":
    main()
