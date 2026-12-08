"""Run a negotiated conversation with only WAV traffic between the endpoints."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
import wave

from awlp.lexicon import FIELD, Lexicon
from awlp.logic_dialogue import Initiator, needed_atoms
from awlp.logic_exchange import LEXICAL_ACTION
from awlp.logic_syntax import question
from awlp.meow_compact import RATE, SHORT, read_compact, write_compact

HERE = Path(__file__).resolve().parent
WORDS = HERE / "everyday-lexicon.json"


def ask_peer(peer: subprocess.Popen, client: Initiator, packet: dict, folder: Path, index: int) -> tuple:
    ask = folder / f"{index:02d}-A.wav"
    reply = folder / f"{index:02d}-B.wav"
    write_compact(packet, ask, profile=SHORT)
    assert peer.stdin is not None and peer.stdout is not None
    peer.stdin.write(json.dumps({"input": str(ask), "output": str(reply)}) + "\n")
    peer.stdin.flush()
    status = peer.stdout.readline()
    if not status or not json.loads(status).get("ok"):
        raise ValueError(f"receiver could not process the recording: {status}")
    decoded = client.receive(read_compact(reply, profile=SHORT))
    return ask, reply, decoded


def join_audio(files: list[Path], target: Path) -> None:
    gap = bytes(RATE // 3 * 2)
    with wave.open(str(target), "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", ""))
        for index, path in enumerate(files):
            if index:
                output.writeframesraw(gap)
            with wave.open(str(path), "rb") as source:
                while chunk := source.readframes(RATE):
                    output.writeframesraw(chunk)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--deny", action="store_true", help="hold evidence that entry is disallowed")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="dialogue-", dir=args.out)).resolve()
    words = Lexicon.read(WORDS)
    client = Initiator(words, "A")
    private = {("authorized", "lab"): not args.deny}
    formula = question("可达(destination=lab, start=hub) and 准入(lab) and not 关闭(lab)",
                       0, lexicon=words)["fields"]["value"]
    cli = [sys.executable, "-m", "awlp.meow", "listen-dialogue",
           "--lexicon", str(WORDS), "--knowledge", str(HERE / "knowledge.json")]
    with subprocess.Popen(cli, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as peer:
        exchange = []
        exchange.append(ask_peer(peer, client, client.hello(), folder, 1))
        exchange.append(ask_peer(peer, client, client.ask(formula), folder, 2))
        last = exchange[-1][2]
        needed = sorted(needed_atoms(last), key=repr)
        premises = [list(atom) if private[atom] else ["not", list(atom)] for atom in needed if atom in private]
        if not premises:
            raise ValueError("the receiver did not ask for any clue the sender has")
        exchange.append(ask_peer(peer, client, client.supply(premises), folder, 3))
        exchange.append(ask_peer(peer, client, client.close(), folder, 4))
        assert peer.stdin is not None
        peer.stdin.close()
        if peer.wait(timeout=15):
            raise ValueError("receiver exited unexpectedly")
    turns = []
    for ask, reply, decoded in exchange:
        with wave.open(str(ask), "rb") as wave_in, wave.open(str(reply), "rb") as wave_out:
            turns.append({"question": read_compact(ask, profile=SHORT), "reply": decoded,
                          "question_seconds": wave_in.getnframes() / RATE,
                          "reply_seconds": wave_out.getnframes() / RATE})
    expected = ["ready", "unknown", "false" if args.deny else "true", "closed"]
    if [turn["reply"]["fields"]["state"] for turn in turns] != expected:
        raise ValueError("unexpected dialogue outcomes")
    (folder / "decoded.json").write_text(json.dumps(turns, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    follow_up = turns[2]["question"]
    full = {**follow_up, "fields": {
        "action": LEXICAL_ACTION, "context": follow_up["fields"]["context"], FIELD: words.fingerprint,
        "value": {**turns[1]["question"]["fields"]["value"], "with": follow_up["fields"]["value"]},
    }}
    baseline = folder / "standalone-repeat.wav"
    write_compact(full, baseline, profile=SHORT)
    if read_compact(baseline, profile=SHORT) != full:
        raise ValueError("the standalone comparison did not round trip")
    with wave.open(str(baseline), "rb") as wav:
        timing = {"standalone_repeat_seconds": wav.getnframes() / RATE,
                  "dialogue_followup_seconds": turns[2]["question_seconds"]}
    (folder / "timing.json").write_text(json.dumps(timing, indent=2) + "\n", encoding="utf-8")
    join_audio([path for ask, reply, _ in exchange for path in (ask, reply)], folder / "dialogue.wav")
    print(json.dumps({"folder": str(folder), "states": expected}))


if __name__ == "__main__":
    main()
