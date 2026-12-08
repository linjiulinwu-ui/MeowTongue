"""Originate a dialogue over a microphone or a duplex PCM connection."""
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
import json
from queue import Empty, Queue
from threading import Thread
from time import monotonic
from typing import BinaryIO, TextIO

from .codec import Message
from .intent import IntentLanguage, Referents
from .logic_dialogue import ASK, ASK_DEFINED, ASK_INDEXED, DEFINE, Initiator
from .meow_compact import RATE, CapturedFrame, MeowProfile, compact_pcm
from .meow_input import _audio_input, _mic_frames, _speaker_rate, iter_pcm, play_microphone_turn, write_pcm

Send = Callable[[Iterable[bytes]], None]
Receive = Callable[[float | None], CapturedFrame | None]


def pcm_link(source: BinaryIO, sink: BinaryIO, rate: int) -> tuple[Send, Receive]:
    """Connect to an independent peer through binary standard input and output."""
    replies: Queue[CapturedFrame | Exception | None] = Queue(maxsize=16)

    def collect() -> None:
        try:
            for frame in iter_pcm(source, rate):
                replies.put(frame)
        except (OSError, ValueError) as exc:
            replies.put(exc)
        else:
            replies.put(None)

    def receive(deadline: float | None) -> CapturedFrame | None:
        timeout = None if deadline is None else max(0, deadline - monotonic())
        try:
            item = replies.get(timeout=timeout)
        except Empty:
            return None
        if isinstance(item, Exception):
            raise item
        if item is None:
            raise EOFError("peer PCM input closed before replying")
        return item

    Thread(target=collect, daemon=True).start()
    return lambda blocks: write_pcm(blocks, sink), receive


@contextmanager
def microphone_link(device: str | None, speaker: str | None, rate: int | None, diagnostics: TextIO, *,
                    turnaround: float = 0, auto_output_rate: bool = False) -> Iterator[tuple[Send, Receive]]:
    with _audio_input(device, rate) as (sd, mic, decoder, block_size):
        buffered: deque[CapturedFrame] = deque()
        output_rate = _speaker_rate(sd, speaker) if auto_output_rate else RATE

        def send(blocks: Iterable[bytes]) -> None:
            buffered.clear()
            play_microphone_turn(sd, mic, decoder, speaker, blocks, diagnostics,
                                 delay=turnaround, output_rate=output_rate)

        def receive(deadline: float | None) -> CapturedFrame | None:
            while not buffered:
                if deadline is not None and monotonic() >= deadline:
                    return None
                buffered.extend(_mic_frames(mic, decoder, block_size, diagnostics))
            return buffered.popleft()

        yield send, receive


def converse(public: IntentLanguage, client: Initiator, commands: TextIO, output: TextIO,
             send: Send, receive: Receive, *, profile: MeowProfile, timeout: float,
             delta: bool = False, retries: int = 0) -> bool:
    """Send typed questions and explicit controls, holding an exact request after a timeout."""
    if type(retries) is not int or retries < 0 or (retries and timeout <= 0):
        raise ValueError("automatic retries require a nonnegative count and a positive timeout")

    def event(kind: str, **fields: object) -> None:
        print(json.dumps({"event": kind, **fields}), file=output, flush=True)

    def exchange(packet: Message) -> tuple[Message, Message] | None:
        for attempt in range(retries + 1):
            if attempt:
                event("retry", request=packet["id"], attempt=attempt + 1)
            event("send", message=packet)
            send(compact_pcm(packet, profile=profile, dense_logic=True, compact_turns=client.compact_turns,
                             compact_open=client.compact_open))
            deadline = monotonic() + timeout if timeout else None
            while deadline is None or monotonic() < deadline:
                heard = receive(deadline)
                if heard is None:
                    break
                try:
                    reply = client.receive(heard.message)
                except (ValueError, KeyError, TypeError):
                    continue
                return reply, heard.message
            event("timeout", request=packet["id"])
        return None

    pending: Message | None = None
    last_query: dict | None = None
    previous: dict | None = None
    referents: Referents = {}
    for raw in commands:
        command = raw.strip()
        if not command:
            continue
        try:
            if pending is not None:
                if command != "/retry":
                    raise ValueError("a reply is pending; use /retry")
            elif command == "/open":
                pending = client.hello()
            elif command == "/close":
                pending = client.close()
            elif command.startswith("/supply "):
                premises = json.loads(command.split(maxsplit=1)[1])
                if not isinstance(premises, list) or not premises:
                    raise ValueError("/supply expects a nonempty JSON array of facts")
                pending = client.supply(premises, delta=delta)
            elif command.startswith("/revise "):
                revision = json.loads(command.split(maxsplit=1)[1])
                if (not isinstance(revision, dict) or "remove" not in revision or revision.keys() - {"remove", "add"}
                        or not isinstance(revision.get("add", []), list)):
                    raise ValueError("/revise expects a remove list and an optional add list")
                pending = client.revise(revision["remove"], add=revision.get("add"))
            elif command.startswith("/define "):
                definitions = json.loads(command.split(maxsplit=1)[1])
                if not isinstance(definitions, list) or not definitions:
                    raise ValueError("/define expects a nonempty JSON array of definitions")
                pending = client.define(definitions)
            elif command.startswith(("/ask ", "/ask-defined ")):
                verb, body = command.split(maxsplit=1)
                question = json.loads(body)
                if not isinstance(question, dict) or "ask" not in question or question.keys() - {"ask", "bind", "with", "define"}:
                    raise ValueError(f"{verb} expects a JSON logic question")
                pending = client.ask(question) if verb == "/ask" else client.ask_defined(question)
            elif command.startswith("/"):
                raise ValueError("use /open, /define, /ask, /ask-defined, /supply, /revise, /retry or /close")
            else:
                draft = public.propose(command, referents=referents, previous=previous)
                if draft["status"] == "clarify":
                    event("clarify", question=draft["question"], options=draft["options"])
                    continue
                question = public.packet(draft, 0)["fields"]["value"]
                pending = client.ask(question)
        except (ValueError, KeyError) as exc:
            event("command-error", detail=str(exc))
            continue

        result = exchange(pending)
        if result is None:
            continue
        reply, wire_reply = result
        previous = None
        details: dict[str, object] = {"wire_message": wire_reply} if reply != wire_reply else {}
        if pending["kind"] == "request" and reply["kind"] == "ack":
            action = pending["fields"]["action"]
            if action == DEFINE:
                last_query = None
                referents = {}
            elif action in (ASK, ASK_DEFINED, ASK_INDEXED):
                last_query = pending["fields"]["value"]
                if action == ASK and reply["fields"]["state"] != "bindings":
                    previous = last_query
            if last_query is not None:
                try:
                    referents = public.dialogue_referents(last_query, reply["fields"]["value"])
                except ValueError as exc:
                    referents = {}
                    details["referent_error"] = str(exc)
        event("reply", message=reply, **details)
        pending = None
    return pending is None
