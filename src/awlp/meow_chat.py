"""Conversation about a noise, with two agents exchanging only recorded meows."""
from contextlib import ExitStack
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

import numpy as np

from .meow import NOTE, RATE, hear_symbols, read_phrase
from .meow_compact import gentle_voice
from .modem import PCM, write_wav

Clause = tuple[str, str]
Turn = tuple[Clause, ...]
# Each clause is an act plus an argument from that act's vocabulary.
TEXT = {
    "report": {
        "noise": "窗边刚才有动静。",
        "knock": "只听到一下轻敲，听不出来是不是雨。",
        "patter": "是连续的滴答声，听着像雨。",
        "curtain": "我看到窗帘在动。",
    },
    "ask": {
        "rain": "像下雨吗？",
        "inspect": "要一起过去看看吗？",
        "wind": "你觉得是风吹的吗？",
    },
    "suggest": {
        "inspect": "我们先看看窗户吧。",
        "listen": "那先等一等，听听还会不会响。",
    },
    "confirm": {
        "inspect": "好，我们到窗边看看。",
        "listen": "好，我再听一会儿。",
        "unknown": "我还不知道是不是风。",
    },
}
ACTS = tuple(TEXT)
TERMS = {act: tuple(terms) for act, terms in TEXT.items()}
CHAT_HEADER = 3
CHAT_LENGTHS = (4 * NOTE, 6 * NOTE)


@lru_cache(maxsize=1)
def _chat_voices() -> tuple[PCM, ...]:
    voices = tuple(gentle_voice(index) for index in range(4))
    return tuple(np.pad(voice, (0, NOTE - voice.size)) for voice in voices)


def sing(turn: Turn) -> PCM:
    if len(turn) not in (1, 2):
        raise ValueError("expected one or two clauses")
    symbols = [CHAT_HEADER]
    for act, term in turn:
        symbols.extend((ACTS.index(act), TERMS[act].index(term)))
    symbols.append(sum(symbols) % 4)
    voices = _chat_voices()
    return np.concatenate([voices[index] for index in symbols])


def hear(pcm: PCM) -> Turn:
    if pcm.size not in CHAT_LENGTHS:
        raise ValueError("expected one or two clauses")
    marker, *words, check = hear_symbols(pcm)
    if marker != CHAT_HEADER or check != (marker + sum(words)) % 4:
        raise ValueError("invalid chat header or check meow")
    clauses = []
    for act_index, term_index in zip(words[::2], words[1::2], strict=True):
        act = ACTS[act_index]
        if term_index >= len(TERMS[act]):
            raise ValueError("unknown clause")
        clauses.append((act, TERMS[act][term_index]))
    return tuple(clauses)


def decide(clue: str, heard: Turn) -> Turn:
    """Choose a reply from the received clauses and this agent's private clue."""
    if clue in ("knock", "patter"):
        if not heard:
            return (("report", "noise"),)
        if ("ask", "rain") in heard:
            return (("report", clue),)
        if ("report", "curtain") in heard and ("ask", "inspect") in heard:
            return (("ask", "wind"),)
        for act, term in heard:
            if act == "suggest":
                return (("confirm", term),)
    elif clue == "curtain":
        if ("report", "noise") in heard:
            return (("ask", "rain"),)
        if ("report", "knock") in heard:
            return (("report", clue), ("ask", "inspect"))
        if ("report", "patter") in heard:
            return (("suggest", "listen"),)
        if ("ask", "wind") in heard:
            return (("confirm", "unknown"), ("suggest", "inspect"))
        if any(act == "confirm" for act, _ in heard):
            return ()
    raise ValueError("agent has no reply for this turn")


def worker(clue: str) -> None:
    """Read only audio inputs from the other agent, and write audio replies."""
    for line in sys.stdin:
        paths = json.loads(line)
        heard = hear(read_phrase(Path(paths["input"]), lengths=CHAT_LENGTHS)) if paths["input"] else ()
        response = decide(clue, heard)
        if response:
            write_wav(Path(paths["output"]), sing(response), rate=RATE)
        print(json.dumps({"heard": heard, "replied": bool(response)}), flush=True)


def _timestamp(samples: int) -> str:
    seconds, milliseconds = divmod(samples * 1000 // RATE, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def run(sound: str, destination: Path) -> None:
    """Run two processes and caption each phrase from the receiving process."""
    destination.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="meow-chat-", dir=destination)).resolve()
    incoming = None
    audio = []
    captions = []
    position = 0
    gap = np.zeros(RATE // 3, dtype="<i2")
    with ExitStack() as stack:
        agents = []
        for clue in (sound, "curtain"):
            agent = stack.enter_context(subprocess.Popen(
                [sys.executable, "-m", "awlp.meow_chat", clue],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            ))
            assert agent.stdin is not None
            stack.callback(agent.stdin.close)
            agents.append(agent)
        for index in range(10):
            agent = agents[index % 2]
            outgoing = folder / f"turn-{index + 1:02}.wav"
            assert agent.stdin is not None and agent.stdout is not None
            agent.stdin.write(json.dumps({"input": str(incoming) if incoming else None,
                                          "output": str(outgoing)}) + "\n")
            agent.stdin.flush()
            line = agent.stdout.readline()
            if not line:
                raise ValueError("agent exited before decoding the turn")
            step = json.loads(line)
            if incoming:
                samples = read_phrase(incoming, lengths=CHAT_LENGTHS)
                label = "A" if index % 2 else "B"
                subtitle = "".join(TEXT[act][term] for act, term in step["heard"])
                start, end = _timestamp(position), _timestamp(position + samples.size)
                captions.append(f"{index}\n{start} --> {end}\n{label}  {subtitle}\n")
                audio.extend((samples, gap))
                position += samples.size + gap.size
            if not step["replied"]:
                break
            incoming = outgoing
        else:
            raise ValueError("conversation did not finish")

    track, subtitles = folder / "chat.wav", folder / "decoded.srt"
    write_wav(track, np.concatenate(audio[:-1]), rate=RATE)
    subtitles.write_text("\n".join(captions), encoding="utf-8")
    print(json.dumps({"audio": str(track), "subtitles": str(subtitles), "turns": len(captions)}))


if __name__ == "__main__":
    worker(sys.argv[1])
