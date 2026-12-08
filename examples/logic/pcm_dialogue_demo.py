"""Exercise two independent endpoints with continuous PCM pipes in both directions."""
import argparse
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import mkdtemp
from threading import Thread
from time import perf_counter
from typing import BinaryIO
import wave

import numpy as np

from awlp.lexicon import Lexicon
from awlp.logic_dialogue import Initiator, needed_atoms
from awlp.logic_syntax import question
from awlp.meow_compact import COMPACT_PROFILES, PROTECTED, RATE, SHORT, CapturedFrame, MeowProfile, compact_pcm, header_slots
from awlp.meow_input import iter_pcm

HERE = Path(__file__).resolve().parent
WORDS = HERE / "everyday-lexicon.json"


class Recording:
    def __init__(self, reader: BinaryIO) -> None:
        self.reader = reader
        self.pcm = bytearray()

    def read(self, size: int) -> bytes:
        data = self.reader.read1(size)
        self.pcm.extend(data)
        return data


def write_recording(path: Path, pcm: bytes | bytearray) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        wav.writeframes(pcm)


def collect(source: Recording, responses: Queue) -> None:
    try:
        for frame in iter_pcm(source, RATE):
            responses.put(frame)
    except (OSError, ValueError) as exc:
        responses.put(exc)
    finally:
        responses.put(None)


def run(folder: Path, deny: bool, word_ids: bool = False, *, profile: MeowProfile = SHORT,
        clock_ppm: int = 0, dense_logic: bool = False) -> dict:
    words = Lexicon.read(WORDS)
    client = Initiator(words, "A")
    private = {("authorized", "lab"): not deny}
    formula = question("可达(destination=lab, start=hub) and 准入(lab) and not 关闭(lab)",
                       0, lexicon=words)["fields"]["value"]
    command = [sys.executable, "-m", "awlp.meow", "respond-live",
               "--lexicon", str(WORDS), "--knowledge", str(HERE / "knowledge.json")]
    if word_ids:
        command.append("--word-ids")
    if dense_logic:
        command.append("--dense-logic")
    sent = bytearray()
    transcript = []
    started = perf_counter()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as peer:
        assert peer.stdin is not None and peer.stdout is not None
        source = Recording(peer.stdout)
        responses = Queue()
        worker = Thread(target=collect, args=(source, responses), daemon=True)
        worker.start()

        def exchange(message: dict, carrier: MeowProfile = profile, erase_slots: int = 0) -> dict:
            pcm = bytearray().join(compact_pcm(message, profile=carrier, word_ids=word_ids,
                                               dense_logic=dense_logic))
            if erase_slots:
                start = header_slots(carrier) * carrier.slot * 2
                length = erase_slots * carrier.slot * 2
                pcm[start:start + length] = bytes(length)
            if clock_ppm:
                samples = np.frombuffer(pcm, dtype="<i2")
                positions = np.arange(0, samples.size - 1, 1 + clock_ppm / 1_000_000)
                drifted = np.rint(np.interp(positions, np.arange(samples.size), samples)).astype("<i2")
                pcm = drifted.tobytes() + bytes(2 * (RATE // 4))
            sent.extend(pcm)
            peer.stdin.write(pcm)
            peer.stdin.flush()
            frame = responses.get(timeout=15)
            if isinstance(frame, Exception):
                raise frame
            if not isinstance(frame, CapturedFrame) or peer.poll() is not None:
                raise ValueError("the peer did not return a frame with the input pipe open")
            reply = client.receive(frame.message)
            transcript.append({"sent": message, "reply": reply, "carrier": frame.carrier,
                               "erased_slots": erase_slots, "before_eof": True})
            return reply

        try:
            exchange(client.hello())
            unknown = exchange(client.ask(formula))
            needed = sorted(needed_atoms(unknown), key=repr)
            premises = [list(atom) if private[atom] else ["not", list(atom)]
                        for atom in needed if atom in private]
            if not premises:
                raise ValueError("the peer did not request the private clue")
            exchange(client.supply(premises), PROTECTED, erase_slots=6)
            exchange(client.close())
        finally:
            peer.stdin.close()
            try:
                peer.wait(timeout=15)
            except subprocess.TimeoutExpired:
                peer.kill()
                peer.wait()
            worker.join(timeout=5)
        if peer.returncode or worker.is_alive():
            raise ValueError("peer shutdown did not complete")
    states = [entry["reply"]["fields"]["state"] for entry in transcript]
    if states != ["ready", "unknown", "false" if deny else "true", "closed"]:
        raise ValueError("unexpected logic outcome")
    write_recording(folder / "agent-a.wav", sent)
    write_recording(folder / "agent-b.wav", source.pcm)
    return {"transport": "PCM16LE pipes", "word_ids": word_ids, "dense_logic": dense_logic, "tx_clock_ppm": clock_ppm,
            "states": states, "turns": transcript,
            "wall_seconds": round(perf_counter() - started, 3),
            "audio_seconds": {"a": len(sent) / (2 * RATE), "b": len(source.pcm) / (2 * RATE)}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--deny", action="store_true")
    parser.add_argument("--word-ids", action="store_true")
    parser.add_argument("--dense-logic", action="store_true")
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    parser.add_argument("--clock-ppm", type=int, default=0, help="simulate clock error on A-to-B PCM")
    args = parser.parse_args()
    if not -200 <= args.clock_ppm <= 200:
        parser.error("--clock-ppm must be between -200 and 200")
    args.out.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="pcm-dialogue-", dir=args.out)).resolve()
    report = run(folder, args.deny, args.word_ids, profile=COMPACT_PROFILES[args.carrier],
                 clock_ppm=args.clock_ppm, dense_logic=args.dense_logic)
    transcript = folder / "decoded.json"
    transcript.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(transcript)}))


if __name__ == "__main__":
    main()
