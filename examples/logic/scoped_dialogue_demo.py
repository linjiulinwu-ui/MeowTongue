"""Establish a scope once and exchange evidence over independent PCM endpoints."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from queue import Queue
from threading import Thread

from awlp.codec import Message, encode
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic_dialogue import BINDINGS_DELTA, Initiator, needed_atoms
from awlp.meow_compact import RATE, RHYTHM, CapturedFrame, compact_pcm, read_compact

from pcm_dialogue_demo import HERE, WORDS, Recording, collect, write_recording


def run(folder: Path, mismatch: bool, delta: bool = False) -> dict:
    words = Lexicon.read(WORDS)
    public = IntentLanguage.read(words, HERE / "public-language.json")
    domains = {"places": public.domains["places"]}
    a = Initiator(words, "A", domains=domains)
    remote_domains = {"places": domains["places"][:-1]} if mismatch else domains
    knowledge = folder / "peer-knowledge.json"
    knowledge.write_text(json.dumps({"domains": remote_domains, "facts": [
        {"id": "f1", "literal": ["located", "sample", "lab"]},
        {"id": "f2", "literal": ["closed", "east_lab"]},
    ]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    questions = [
        "样品在哪里，并且那里没有关闭吗？",
        "有没有地点关闭了？",
    ]
    queries = [public.packet(public.propose(text), index)["fields"]["value"]
               for index, text in enumerate(questions)]
    command = [sys.executable, "-m", "awlp.meow", "respond-live", "--lexicon", str(WORDS),
               "--knowledge", str(knowledge), "--dense-logic", "--compact-bindings"]
    transcript = []
    dialogue = bytearray()
    silence = bytes(2 * (RATE // 3))
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as peer:
        assert peer.stdin is not None and peer.stdout is not None
        recording = Recording(peer.stdout)
        answers = Queue()
        receiver = Thread(target=collect, args=(recording, answers), daemon=True)
        receiver.start()

        def exchange(message: Message) -> Message:
            sent = bytearray().join(compact_pcm(message, profile=RHYTHM, dense_logic=True))
            offset = len(recording.pcm)
            peer.stdin.write(sent)
            peer.stdin.flush()
            heard = answers.get(timeout=15)
            if isinstance(heard, Exception):
                raise heard
            if not isinstance(heard, CapturedFrame) or peer.poll() is not None:
                raise ValueError("independent peer did not answer before EOF")
            answer = a.receive(heard.message)
            incoming = recording.pcm[offset:]
            dialogue.extend(sent + silence + incoming + silence)
            turn = {"sent": message, "reply": heard.message,
                    "sent_seconds": len(sent) / (2 * RATE), "reply_seconds": len(incoming) / (2 * RATE)}
            if heard.message["fields"].get("state") == BINDINGS_DELTA:
                full = bytearray().join(compact_pcm(answer, profile=RHYTHM, dense_logic=True, compact_bindings=True))
                baseline = folder / "update-full.wav"
                write_recording(baseline, full)
                if encode(read_compact(baseline, profile=RHYTHM)) != encode(answer):
                    raise ValueError("the full-table baseline changed the reconstructed reply")
                turn.update(result=answer, full_reply_seconds=len(full) / (2 * RATE))
                write_recording(folder / "update.wav", incoming)
            transcript.append(turn)
            return answer

        try:
            first = exchange(a.hello())
            if mismatch:
                if first["kind"] != "error" or first["fields"].get("detail") != "domain-mismatch":
                    raise ValueError("peer accepted the wrong domain")
            else:
                if first["fields"].get("state") != "ready":
                    raise ValueError("peer did not confirm the scope")
                asked = exchange(a.ask(queries[0]))
                if ("closed", "lab") not in needed_atoms(asked):
                    raise ValueError("peer did not ask about the missing local clue")
                filled = exchange(a.supply([["not", ["closed", "lab"]]], delta=delta))
                verified = {row["bind"]["?q_place"] for row in filled["fields"]["value"]["rows"]
                            if row["state"] == "true"}
                if verified != {"lab"} or exchange(a.ask(queries[1]))["fields"].get("state") != "true":
                    raise ValueError("peer returned unexpected evidence")
                if exchange(a.close())["fields"].get("state") != "closed":
                    raise ValueError("peer did not close the dialogue")
        finally:
            peer.stdin.close()
            try:
                peer.wait(timeout=10)
            except subprocess.TimeoutExpired:
                peer.kill()
                peer.wait()
            receiver.join(timeout=5)
        if peer.returncode or receiver.is_alive():
            raise ValueError("peer shutdown did not complete")
    write_recording(folder / "dialogue.wav", dialogue)
    return {"carrier": "rhythmic-meow", "mismatched_domain": mismatch, "binding_deltas": delta,
            "questions": questions, "transport": "PCM16LE pipes", "turns": transcript}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--mismatch", action="store_true")
    parser.add_argument("--delta", action="store_true", help="request just the result rows changed by new evidence")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="scoped-dialogue-", dir=args.out)).resolve()
    result = folder / "decoded.json"
    result.write_text(json.dumps(run(folder, args.mismatch, args.delta), ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print(json.dumps({"report": str(result)}))


if __name__ == "__main__":
    main()
