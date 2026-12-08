"""Compare scoped Chinese and English questions through independent WAV endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path
import platform
import subprocess
import sys
import wave
import zlib

from awlp import __version__, codec, logic_packed_question
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic_syntax import question
from awlp.meow_compact import QUESTION_RAW, QUESTION_ZLIB, RHYTHM, _payload, compact_pcm, read_compact
from awlp.meow_scan import export_recording

from intent_demo import HERE, LEXICON, VOCABULARY, duration

CARRIER = "rhythmic-meow"
COMMAND = [sys.executable, "-m", "awlp.meow"]
KNOWLEDGE = HERE / "scope-knowledge.json"


@dataclass(frozen=True)
class Case:
    name: str
    zh: str
    en: str
    formula: str
    state: str
    binding: tuple[str, str] | None = None


CASES = (
    Case("one-per-person", "对每个人(@人)：存在物品(@物)：@人拥有@物吗？",
         "For every person (@owner): there exists item (@thing): does @owner own @thing?",
         "forall(q_scope, actors, exists(q_scope2, items, owns(q_scope,q_scope2)))", "true"),
    Case("one-for-everyone", "存在物品(@物)：对每个人(@人)：@人拥有@物吗？",
         "There exists item (@thing): for every person (@owner): does @owner own @thing?",
         "exists(q_scope, items, forall(q_scope2, actors, owns(q_scope2,q_scope)))", "false"),
    Case("exactly-one-each", "对每个人(@人)：恰好一件物品(@物)：@人拥有@物吗？",
         "For every person (@p): exactly one item (@i): does @p own @i?",
         "forall(q_scope, actors, exactly(1, q_scope2, items, owns(q_scope,q_scope2)))", "true"),
    Case("place-guard", "对每个地点(@地)：如果@地关闭了，那么样品在@地吗？",
         "For every place (@p): if @p is closed, then the sample is in @p?",
         "forall(q_scope, places, implies(closed(q_scope),located(sample,q_scope)))", "true"),
    Case("delivery", "存在人(@人)：对每个物品(@物)：@人把@物交给小梅了吗？",
         "There exists person (@p): for every item (@i): did @p deliver @i to Mei?",
         "exists(q_scope, actors, forall(q_scope2, items, deliver(q_scope,q_scope2,mei)))", "true"),
    Case("not-every-person", "并非对每个人(@人)：@人拥有样品吗？",
         "It is not the case that for every person (@p): does @p own the sample?",
         "not forall(q_scope, actors, owns(q_scope,sample))", "true"),
    Case("common-items", "对每个人(@人)：@人拥有哪件物品？",
         "For every person (@p): does @p own which item?",
         "forall(q_scope, actors, owns(q_scope,q_item))", "bindings", ("q_item", "items")),
    Case("task-guard", "对每个任务(@任务)：如果@任务依赖审阅，那么审阅在@任务之前完成吗？",
         "For every task (@t): if @t depends on the review, then the review finishes before @t starts?",
         "forall(q_scope, tasks, implies(depends_on(q_scope,review),before(review,q_scope)))", "true"),
    Case("incomplete-delivery-count", "至少两名人员(@人)：@人把文件夹交给小梅了吗？",
         "At least two people (@p): did @p deliver the folder to Mei?",
         "atleast(2,q_scope,actors,deliver(q_scope,folder,mei))", "unknown"),
)


def exchange(case: Case, ident: int, root: Path, language: IntentLanguage, packed: bool, *,
             packed_replies: bool = False, knowledge: Path = KNOWLEDGE) -> dict:
    public = ["--lexicon", str(LEXICON), "--language", str(VOCABULARY)]
    folder = root / case.name
    folder.mkdir()
    proposals = [json.loads(subprocess.check_output([*COMMAND, "propose", text, *public]))
                 for text in (case.zh, case.en)]
    expected = question(case.formula, ident, bind=dict([case.binding]) if case.binding else None,
                        lexicon=language.lexicon)["fields"]["value"]
    frames = [language.packet(draft, ident) for draft in proposals]
    if codec.encode(frames[0]) != codec.encode(frames[1]) or frames[0]["fields"]["value"] != expected:
        raise ValueError(f"unexpected bilingual draft for {case.name}")

    draft = folder / "draft.json"
    draft.write_text(json.dumps(proposals[0], ensure_ascii=False) + "\n", encoding="utf-8")
    inbound, outbound = folder / "question.wav", folder / "answer.wav"
    options = ["--carrier", CARRIER, "--dense-logic"]
    mode = "--packed-questions" if packed else "--compact-questions"
    subprocess.run([*COMMAND, "send-intent", str(draft), str(inbound), "--id", str(ident),
                    *public, *options, mode], check=True)
    heard = read_compact(inbound, profile=RHYTHM)
    if codec.encode(heard) != codec.encode(frames[0]):
        raise ValueError(f"question waveform changed the meaning for {case.name}")
    pcm_options = {"dense_logic": True, "compact_questions": not packed, "packed_questions": packed}
    control, data = _payload(heard, True, RHYTHM, False, False, **pcm_options)
    body = zlib.decompress(data) if control == QUESTION_ZLIB else data
    used_packed = control in (QUESTION_RAW, QUESTION_ZLIB) and body[0] == logic_packed_question.MARKER
    with wave.open(str(inbound), "rb") as wav:
        if wav.readframes(wav.getnframes()) != b"".join(compact_pcm(heard, profile=RHYTHM, **pcm_options)):
            raise ValueError("measured WAV differs from the selected payload")
    calls = 5 + 4 * ((len(data) + 2) // 3)
    reply_mode = "--packed-replies" if packed_replies else "--compact-bindings"
    subprocess.run([*COMMAND, "reason", str(inbound), str(outbound), "--lexicon", str(LEXICON),
                    "--knowledge", str(knowledge), *options, reply_mode], check=True)
    reply = read_compact(outbound, profile=RHYTHM)
    fields = reply["fields"]
    if reply["kind"] != "ack" or fields.get("context") != ident or fields.get("state") != case.state:
        raise ValueError(f"independent receiver answered unexpectedly for {case.name}: {fields}")
    if case.binding and {row["bind"]["?q_item"]: row["state"] for row in fields["value"]["rows"]} != {
        "sample": "false", "folder": "false",
    }:
        raise ValueError("a private item was reported as shared")
    for path in (inbound, outbound):
        with path.with_suffix(".jsonl").open("w", encoding="utf-8") as transcript:
            export_recording(path, transcript, path.with_suffix(".srt"))
    return {"case": case.name, "input": {"zh": case.zh, "en": case.en}, "drafts_match": True,
            "received": heard, "reply": reply,
            "encoding": {"packed_selected": used_packed, "body_bytes": len(data), "calls": calls},
            "seconds": {"question": duration(inbound), "answer": duration(outbound)}}


def run(folder: Path, *, packed: bool = False, packed_replies: bool = False) -> dict:
    language = IntentLanguage.read(Lexicon.read(LEXICON), VOCABULARY)
    with ThreadPoolExecutor(max_workers=3) as workers:
        pending = [workers.submit(exchange, entry, ident, folder, language, packed, packed_replies=packed_replies)
                   for ident, entry in enumerate(CASES, 3901)]
        cases = [job.result() for job in pending]
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "carrier": CARRIER, "cases": cases}


def compare(folder: Path) -> dict:
    legacy, packed = folder / "legacy", folder / "packed"
    legacy.mkdir()
    packed.mkdir()
    baseline = run(legacy)["cases"]
    candidates = run(packed, packed=True)["cases"]
    for a, b in zip(baseline, candidates, strict=True):
        if (codec.encode(a["received"]) != codec.encode(b["received"])
                or a["reply"]["fields"] != b["reply"]["fields"]
                or a["encoding"]["packed_selected"] or not b["encoding"]["packed_selected"]):
            raise ValueError(f"packed transport comparison differed for {a['case']}")
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "carrier": CARRIER, "legacy": baseline, "packed": candidates}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--packed-questions", action="store_true")
    modes.add_argument("--compare-packed-questions", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / "decoded.json"
    result = compare(args.out) if args.compare_packed_questions else run(args.out, packed=args.packed_questions)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
