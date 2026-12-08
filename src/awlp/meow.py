"""A three-meow question/reply profile for aligned WAV files."""
import argparse
from contextlib import ExitStack, closing, nullcontext
from functools import partial
from importlib.resources import files
from io import FileIO
import json
from math import isfinite
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
from tempfile import mkdtemp
from typing import Literal
import wave

import numpy as np
from numpy.typing import NDArray

from .modem import PCM, write_wav

Kind = Literal["ask", "reply"]
KINDS: tuple[Kind, ...] = ("ask", "reply")
COLORS = ("blue", "green", "amber", "violet")
RATE = 24000
NOTE = RATE * 134 // 100
FRAME = 3 * NOTE


def _read_voice(index: int) -> PCM:
    """Read one prepared recording at its original length."""
    asset = files("awlp").joinpath("assets", f"meow-{index}.wav")
    with asset.open("rb") as stream, wave.open(stream) as source:
        return np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")


def _voice(index: int) -> PCM:
    """Pad one call for the original four-symbol carrier."""
    pcm = _read_voice(index)
    return np.pad(pcm, (0, NOTE - len(pcm)))


def _features(samples: PCM) -> NDArray[np.float64]:
    """Compare the recorded calls by their spectra over time."""
    width = RATE // 20
    starts = np.arange(12) * (RATE // 10) + RATE // 40
    parts = samples[starts[:, None] + np.arange(width)]
    spectra = np.abs(np.fft.rfft(parts * np.hanning(width), n=2048))[:, 12:385]
    return spectra / max(np.linalg.norm(spectra), 1)


VOICES = tuple(_voice(i) for i in range(len(COLORS)))
REFERENCES = np.stack([_features(voice) for voice in VOICES])


def sing_symbols(symbols: tuple[int, ...]) -> PCM:
    """Render aligned acoustic symbols using the shared recordings."""
    return np.concatenate([VOICES[i] for i in symbols])


def hear_symbols(samples: PCM) -> tuple[int, ...]:
    """Recognize each recorded call in an aligned sequence."""
    if samples.ndim != 1 or not samples.size or samples.size % NOTE:
        raise ValueError("expected an aligned sequence of meows")
    symbols = []
    for note in samples.reshape(-1, NOTE):
        scores = np.sum(REFERENCES * _features(note), axis=(1, 2))
        ranked = np.argsort(scores)
        best, runner_up = ranked[-2:][::-1]
        if scores[best] < .75 or scores[best] - scores[runner_up] < .10:
            raise ValueError("could not distinguish a meow")
        symbols.append(int(best))
    return tuple(symbols)


def sing(kind: Kind, color: str) -> PCM:
    """Encode the turn, its color, and a check meow."""
    turn, value = KINDS.index(kind), COLORS.index(color)
    return sing_symbols((turn, value, (2 * turn + value + 1) % 4))


def hear(samples: PCM) -> tuple[Kind, str]:
    """Recover a turn from three meows, rejecting ambiguous or invalid frames."""
    if samples.shape != (FRAME,):
        raise ValueError("expected one aligned three-meow phrase")
    turn, value, check = hear_symbols(samples)
    if turn >= len(KINDS) or check != (2 * turn + value + 1) % 4:
        raise ValueError("invalid turn or check meow")
    return KINDS[turn], COLORS[value]


def read_phrase(path: Path, *, lengths: tuple[int, ...] = (FRAME,)) -> PCM:
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, RATE):
            raise ValueError("expected mono 24 kHz PCM16 WAV")
        frames = source.getnframes()
        if frames not in lengths:
            raise ValueError("unexpected phrase duration")
        pcm = np.frombuffer(source.readframes(frames), dtype="<i2")
        if pcm.size != frames:
            raise ValueError("truncated phrase")
        return pcm


def _answer(question: Path, answer: Path) -> str:
    kind, color = hear(read_phrase(question))
    if kind != "ask":
        raise ValueError("the responder expects a question")
    # The mock agent likes green and proposes it when asked about blue.
    choice = "green" if color == "blue" else color
    write_wav(answer, sing("reply", choice), rate=RATE)
    return color


def _duet(color: str, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    run = Path(mkdtemp(prefix="duet-", dir=destination)).resolve()
    question, answer = run / "question.wav", run / "answer.wav"
    write_wav(question, sing("ask", color), rate=RATE)
    # Only the question WAV and an output path cross into the responding process.
    result = subprocess.check_output(
        [sys.executable, "-m", "awlp.meow", "reply", str(question), str(answer)],
        stdin=subprocess.DEVNULL,
    )
    kind, choice = hear(read_phrase(answer))
    if kind != "reply":
        raise ValueError("the asker expects a reply")
    rest = np.zeros(RATE // 3, dtype="<i2")
    duet = run / "duet.wav"
    write_wav(duet, np.concatenate((read_phrase(question), rest, read_phrase(answer))), rate=RATE)
    print(json.dumps({"A_asked": color, "B_heard": json.loads(result)["heard"],
                      "A_heard": choice, "audio": str(duet)}))


def main() -> None:
    from .meow_compact import COMPACT_PROFILES, NATURAL_CALLS, brief_voice, gentle_voice, read_compact, write_compact
    from .meow_cue import CUES, PROFILE, read_cue, write_cue
    from .meow_packet import read_packet, write_packet
    from .speech import content, message, model_reply, read_fast, write_fast

    cat_readers = {"cat": read_packet, **{
        name: partial(read_compact, profile=profile) for name, profile in COMPACT_PROFILES.items()
    }}
    cat_writers = {"cat": write_packet, **{
        name: partial(write_compact, profile=profile) for name, profile in COMPACT_PROFILES.items()
    }}
    readers = {"fast": read_fast, **cat_readers}
    writers = {"fast": write_fast, **cat_writers}

    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode")
    duet = modes.add_parser("duet", help="run both processes and save the exchange")
    duet.add_argument("--color", choices=COLORS, default="blue")
    duet.add_argument("--out", type=Path, default=Path("runs"))
    chat = modes.add_parser("chat", help="run a conversation driven by separate private clues")
    chat.add_argument("--sound", choices=("knock", "patter"), default="knock")
    chat.add_argument("--out", type=Path, default=Path("runs"))
    preview = modes.add_parser("preview", help="write a single original-speed meow for listening")
    preview.add_argument("wav", type=Path)
    preview.add_argument("--recording", type=int, choices=range(NATURAL_CALLS), default=3)
    preview.add_argument("--brief", action="store_true", help="preview the 420 ms brief-meow excerpt")
    cue_send = modes.add_parser("cue-send", help="write one shared control cue as a single recorded meow")
    cue_send.add_argument("cue", choices=CUES)
    cue_send.add_argument("wav", type=Path)
    cue_hear = modes.add_parser("cue-hear", help="recognize a shared control cue in an isolated WAV")
    cue_hear.add_argument("wav", type=Path)
    encode = modes.add_parser("encode", help="write any AWLP v1 message as recorded calls")
    encode.add_argument("message", type=Path)
    encode.add_argument("wav", type=Path)
    encode.add_argument("--carrier", choices=cat_writers, default="cat")
    decode = modes.add_parser("decode", help="recover an AWLP v1 message from recorded calls")
    decode.add_argument("wav", type=Path)
    decode.add_argument("--carrier", choices=cat_readers, default="cat")
    scan = modes.add_parser("scan", help="recover compact cat frames from a whole recording")
    scan.add_argument("wav", type=Path)
    scan.add_argument("--srt", type=Path, help="also write approximate subtitles")
    scan.add_argument("--expand-dialogue", action="store_true", help="restore table updates using earlier replies")
    live = modes.add_parser("listen-live", help="decode messages as PCM arrives")
    inputs = live.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--mic", action="store_true", help="use a microphone (audio extra)")
    inputs.add_argument("--pcm", help="read a mono PCM16LE file or '-' for stdin")
    live.add_argument("--rate", type=int, help="input sample rate, default 24000 for raw PCM")
    live.add_argument("--device", help="microphone index or name")
    say = modes.add_parser("say", help="send an arbitrary UTF-8 utterance as audio")
    say.add_argument("wav", type=Path)
    source = say.add_mutually_exclusive_group(required=True)
    source.add_argument("--text")
    source.add_argument("--file", type=Path)
    say.add_argument("--carrier", choices=writers, default="meow",
                     help="meow uses recorded calls (default); fast adds electronic tones")
    hear_text = modes.add_parser("hear-text", help="recover an arbitrary utterance from audio")
    hear_text.add_argument("wav", type=Path)
    hear_text.add_argument("--carrier", choices=readers, default="meow",
                           help="match the sending carrier (default: meow)")
    reply_text = modes.add_parser("reply-text", help="hear arbitrary text, ask a model, and reply in audio")
    reply_text.add_argument("question", type=Path)
    reply_text.add_argument("reply", type=Path)
    reply_text.add_argument("--carrier", choices=readers, default="meow")
    reply_text.add_argument("--instructions", type=Path, help="receiver-local instructions in UTF-8")
    for command in (say, reply_text):
        text_options = command.add_mutually_exclusive_group()
        text_options.add_argument("--compact-text", action="store_true",
                                  help="send shorter lossless frames (dev12 or later receiver required)")
        text_options.add_argument("--han-text", action="store_true",
                                  help="also consider compact Han spelling (dev28 or later receiver required)")
    reason = modes.add_parser("reason", help="hear a logical question and answer from local knowledge")
    reason.add_argument("question", type=Path)
    reason.add_argument("reply", type=Path)
    reason.add_argument("--knowledge", type=Path, required=True)
    reason.add_argument("--carrier", choices=cat_readers, default="cat")
    reason.add_argument("--lexicon", type=Path)
    reason.add_argument("--wordnet", type=Path, help="offline Open English WordNet index")
    dialogue = modes.add_parser("listen-dialogue", help="serve one turn-taking dialogue using WAV paths")
    dialogue.add_argument("--knowledge", type=Path, required=True)
    dialogue.add_argument("--lexicon", type=Path, required=True)
    dialogue.add_argument("--wordnet", type=Path, help="offline Open English WordNet index")
    dialogue.add_argument("--carrier", choices=cat_readers, default="short-meow")
    respond_live = modes.add_parser("respond-live", help="run a negotiated dialogue over PCM pipes")
    respond_live.add_argument("--knowledge", type=Path, required=True)
    respond_live.add_argument("--lexicon", type=Path, required=True)
    respond_live.add_argument("--wordnet", type=Path, help="offline Open English WordNet index")
    respond_live.add_argument("--rate", type=int, help="input PCM rate, output always 24000")
    respond_live.add_argument("--mic", action="store_true", help="use a microphone and a speaker (audio extra)")
    respond_live.add_argument("--device", help="microphone index or name")
    respond_live.add_argument("--speaker", help="speaker index or name")
    respond_live.add_argument("--reply-delay", type=float, help="seconds before microphone-mode playback")
    converse_live = modes.add_parser("converse", help="originate a dialogue from natural-language questions")
    link = converse_live.add_mutually_exclusive_group(required=True)
    link.add_argument("--mic", action="store_true", help="use a microphone and a speaker (audio extra)")
    link.add_argument("--pcm", action="store_true", help="receive from binary stdin and send to binary stdout")
    converse_live.add_argument("--lexicon", type=Path, required=True)
    converse_live.add_argument("--language", type=Path, required=True)
    converse_live.add_argument("--scope", action="append", help="named domain to negotiate (defaults to all)")
    converse_live.add_argument("--script", type=Path, help="UTF-8 command lines (required for --pcm)")
    converse_live.add_argument("--report", type=Path, help="new JSON Lines file for local events")
    converse_live.add_argument("--name", default="A")
    converse_live.add_argument("--carrier", choices=COMPACT_PROFILES, default="rhythmic-meow")
    converse_live.add_argument("--timeout", type=float, default=300, help="reply timeout in seconds (0 waits indefinitely)")
    converse_live.add_argument("--retries", type=int, default=0, help="automatic retransmissions after a reply timeout")
    converse_live.add_argument("--delta", action="store_true", help="request changed rows after supplying evidence")
    converse_live.add_argument("--revision", action="store_true", help="negotiate the /revise premise correction command")
    converse_live.add_argument("--definitions", action="store_true", help="negotiate reusable dialogue definitions")
    converse_live.add_argument("--indexed-definitions", action="store_true",
                              help="negotiate reusable definitions and short predicate references")
    converse_live.add_argument("--compact-turns", action="store_true", help="negotiate shorter dialogue identifiers")
    converse_live.add_argument("--compact-open", action="store_true",
                              help="use a shorter opening when the peer is known to support dev32 or later")
    converse_live.add_argument("--rate", type=int, help="input sample rate; output is always 24000")
    converse_live.add_argument("--device", help="microphone index or name")
    converse_live.add_argument("--speaker", help="speaker index or name")
    ask_logic = modes.add_parser("ask-logic", help="speak a composed logic expression in cat calls")
    ask_logic.add_argument("wav", type=Path)
    ask_logic.add_argument("formula", help="e.g. exists(x, rooms, open(x) and not wet(x))")
    ask_logic.add_argument("--bind", action="append", default=[], metavar="VARIABLE=DOMAIN")
    ask_logic.add_argument("--given", action="append", default=[], metavar="FACT")
    ask_logic.add_argument("--definitions", type=Path, help="JSON definitions whose scope is this question")
    ask_logic.add_argument("--id", type=int)
    ask_logic.add_argument("--context", type=int)
    ask_logic.add_argument("--lexicon", type=Path)
    ask_logic.add_argument("--carrier", choices=COMPACT_PROFILES, default="meow")
    ask_action = modes.add_parser("ask-action", help="request an action with an optional logical condition")
    ask_action.add_argument("wav", type=Path)
    ask_action.add_argument("action", help="versioned receiver action name")
    ask_action.add_argument("arguments", help="JSON object of named arguments")
    ask_action.add_argument("--when", help="closed logic expression the receiver must verify")
    ask_action.add_argument("--id", type=int)
    ask_action.add_argument("--context", type=int)
    ask_action.add_argument("--lexicon", type=Path)
    ask_action.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    propose = modes.add_parser("propose", help="draft an AWLP question from a natural-language question")
    propose.add_argument("text")
    propose.add_argument("--backend", choices=("offline", "llm"), default="offline")
    send_intent = modes.add_parser("send-intent", help="turn a reviewed intent draft into a WAV")
    send_intent.add_argument("draft", type=Path)
    send_intent.add_argument("wav", type=Path)
    send_intent.add_argument("--id", type=int)
    send_intent.add_argument("--carrier", choices=COMPACT_PROFILES, default="short-meow")
    for command in (propose, send_intent):
        command.add_argument("--lexicon", type=Path, required=True)
        command.add_argument("--language", type=Path, required=True, help="public entity IDs and wording")
    for command in (encode, ask_logic, ask_action, send_intent, reason, dialogue, respond_live):
        command.add_argument("--word-ids", action="store_true", help="enable the dev10 public word table")
        command.add_argument("--dense-logic", action="store_true",
                             help="enable shorter logic tokens (dev20 receiver required)")
    for command in (encode, reason, dialogue, respond_live):
        command.add_argument("--compact-bindings", action="store_true",
                             help="shorten logic result tables (dev23 receiver required)")
        command.add_argument("--packed-replies", action="store_true",
                             help="use shorter binary logic replies (dev41 receiver required)")
    for command in (encode, ask_logic, send_intent):
        command.add_argument("--compact-questions", action="store_true",
                             help="shorten names and scopes in logic questions (dev24 receiver required)")
        command.add_argument("--packed-questions", action="store_true",
                             help="use compact binary scoped questions when shorter (dev40 receiver required)")
    modes.add_parser("codebook", help="print the complete codebook as JSON")
    ask = modes.add_parser("ask", help="write a question WAV")
    ask.add_argument("color", choices=COLORS)
    ask.add_argument("wav", type=Path)
    reply = modes.add_parser("reply", help="hear a question WAV and write an answer WAV")
    reply.add_argument("question", type=Path)
    reply.add_argument("answer", type=Path)
    listen = modes.add_parser("listen", help="decode one phrase WAV")
    listen.add_argument("wav", type=Path)
    args = parser.parse_args()

    def logic_writer():
        writer = cat_writers[args.carrier]
        bindings = getattr(args, "compact_bindings", False)
        questions = getattr(args, "compact_questions", False)
        packed_questions = getattr(args, "packed_questions", False)
        packed_replies = getattr(args, "packed_replies", False)
        if args.word_ids or args.dense_logic or bindings or questions or packed_questions or packed_replies:
            if args.carrier not in COMPACT_PROFILES:
                raise ValueError("logic encoding options require a compact cat carrier")
            return partial(writer, word_ids=args.word_ids, dense_logic=args.dense_logic, compact_bindings=bindings,
                           compact_questions=questions, packed_questions=packed_questions,
                           packed_replies=packed_replies)
        return writer

    def text_writer():
        writer = writers[args.carrier]
        if args.compact_text or args.han_text:
            if args.carrier not in COMPACT_PROFILES:
                raise ValueError("--compact-text and --han-text require a compact cat carrier")
            return partial(writer, compact_text=True, han_text=args.han_text)
        return writer

    try:
        if args.mode == "ask":
            write_wav(args.wav, sing("ask", args.color), rate=RATE)
        elif args.mode == "reply":
            print(json.dumps({"heard": _answer(args.question, args.answer)}))
        elif args.mode == "listen":
            kind, color = hear(read_phrase(args.wav))
            print(json.dumps({"kind": kind, "color": color}))
        elif args.mode == "duet":
            _duet(args.color, args.out)
        elif args.mode == "chat":
            from .meow_chat import run

            run(args.sound, args.out)
        elif args.mode == "preview":
            voice = brief_voice if args.brief else gentle_voice
            write_wav(args.wav, voice(args.recording), rate=RATE)
        elif args.mode == "cue-send":
            write_cue(args.cue, args.wav)
        elif args.mode == "cue-hear":
            print(json.dumps({"profile": PROFILE, "cue": read_cue(args.wav)}))
        elif args.mode == "encode":
            logic_writer()(json.loads(args.message.read_text(encoding="utf-8")), args.wav)
        elif args.mode == "decode":
            print(json.dumps(cat_readers[args.carrier](args.wav)))
        elif args.mode == "scan":
            from .meow_scan import export_recording

            export_recording(args.wav, sys.stdout, args.srt, expand_dialogue=args.expand_dialogue)
        elif args.mode == "listen-live":
            from .meow_input import listen_microphone, listen_pcm

            if args.mic:
                listen_microphone(sys.stdout, sys.stderr, args.device, args.rate)
            else:
                if args.device is not None:
                    raise ValueError("--device requires --mic")
                rate = RATE if args.rate is None else args.rate
                if args.pcm == "-":
                    listen_pcm(sys.stdin.buffer, sys.stdout, rate)
                else:
                    with Path(args.pcm).open("rb") as raw:
                        listen_pcm(raw, sys.stdout, rate)
        elif args.mode == "say":
            text = args.text if args.file is None else args.file.read_bytes().decode("utf-8")
            text_writer()(message(text), args.wav)
        elif args.mode in ("hear-text", "reply-text"):
            reader = readers[args.carrier]
            if args.mode == "hear-text":
                print(json.dumps({"text": content(reader(args.wav))}))
            else:
                writer = text_writer()
                instructions = args.instructions.read_text(encoding="utf-8") if args.instructions else ""
                writer(model_reply(reader(args.question), instructions), args.reply)
        elif args.mode in ("reason", "listen-dialogue", "respond-live"):
            from .lexicon import Lexicon
            from .logic import Language
            from .logic_dialogue import serve
            from .logic_exchange import answer
            from .wordnet import WordNet

            lexicon = Lexicon.read(args.lexicon) if args.lexicon else None
            dictionary = closing(WordNet(args.wordnet)) if args.wordnet else nullcontext(None)
            with dictionary as wordnet:
                knowledge = Language(json.loads(args.knowledge.read_text(encoding="utf-8")), lexicon=lexicon,
                                     evidence=wordnet.evidence if wordnet else None)
                if args.mode == "respond-live":
                    from .meow_input import respond_microphone, respond_pcm

                    if args.mic:
                        delay = .35 if args.reply_delay is None else args.reply_delay
                        if not isfinite(delay) or delay < 0:
                            raise ValueError("--reply-delay must be finite and nonnegative")
                        respond_microphone(knowledge, sys.stderr, args.device, args.speaker, args.rate,
                                           word_ids=args.word_ids, dense_logic=args.dense_logic,
                                           compact_bindings=args.compact_bindings, packed_replies=args.packed_replies,
                                           delay=delay)
                    else:
                        if any(value is not None for value in (args.device, args.speaker, args.reply_delay)):
                            raise ValueError("--device, --speaker and --reply-delay require --mic")
                        rate = RATE if args.rate is None else args.rate
                        respond_pcm(sys.stdin.buffer, sys.stdout.buffer, rate, knowledge,
                                    word_ids=args.word_ids, dense_logic=args.dense_logic,
                                    compact_bindings=args.compact_bindings, packed_replies=args.packed_replies)
                else:
                    reader, writer = cat_readers[args.carrier], logic_writer()
                    if args.mode == "listen-dialogue":
                        sys.stdin.reconfigure(encoding="utf-8")
                        serve(knowledge, sys.stdin, sys.stdout, reader, writer)
                    else:
                        writer(answer(reader(args.question), knowledge), args.reply)
        elif args.mode == "converse":
            from .converse import converse, microphone_link, pcm_link
            from .intent import IntentLanguage
            from .lexicon import Lexicon
            from .logic_dialogue import Initiator

            if args.pcm and (args.device is not None or args.speaker is not None or args.script is None):
                raise ValueError("--pcm requires --script and uses no audio devices")
            if not isfinite(args.timeout) or args.timeout < 0:
                raise ValueError("--timeout must be finite and nonnegative")
            if args.retries < 0 or (args.retries and not args.timeout):
                raise ValueError("--retries requires a nonnegative count and a positive --timeout")
            public = IntentLanguage.read(Lexicon.read(args.lexicon), args.language)
            names = args.scope or list(public.domains)
            if set(names) - public.domains.keys():
                raise ValueError("--scope must name domains in the public language file")
            client = Initiator(public.lexicon, args.name, revision=args.revision,
                               compact_turns=args.compact_turns, compact_open=args.compact_open,
                               definitions=args.definitions,
                               indexed_definitions=args.indexed_definitions,
                               domains={name: public.domains[name] for name in names} or None)
            with ExitStack() as stack:
                if args.script is None:
                    sys.stdin.reconfigure(encoding="utf-8")
                    commands = sys.stdin
                    if commands.isatty():
                        print("awlp-meow: type /open, a question, /ask, /define, /ask-defined, /supply, /revise, /retry or /close",
                              file=sys.stderr, flush=True)
                else:
                    commands = stack.enter_context(args.script.open(encoding="utf-8-sig"))
                report = stack.enter_context(args.report.open("x", encoding="utf-8")) if args.report else sys.stderr
                if args.mic:
                    send, receive = stack.enter_context(microphone_link(args.device, args.speaker, args.rate, sys.stderr))
                else:
                    raw = FileIO(sys.stdin.fileno(), "rb", closefd=False)
                    send, receive = pcm_link(raw, sys.stdout.buffer, RATE if args.rate is None else args.rate)
                try:
                    complete = converse(public, client, commands, report, send, receive,
                                        profile=COMPACT_PROFILES[args.carrier], timeout=args.timeout,
                                        delta=args.delta, retries=args.retries)
                except KeyboardInterrupt:
                    return
                if not complete:
                    raise ValueError("commands ended with a reply pending")
        elif args.mode == "ask-logic":
            from .lexicon import Lexicon
            from .logic_syntax import question

            bindings = {}
            for binding in args.bind:
                name, _, domain = binding.partition("=")
                if name in bindings:
                    raise ValueError("duplicate variable binding")
                bindings[name] = domain
            ident = secrets.randbits(32) if args.id is None else args.id
            lexicon = Lexicon.read(args.lexicon) if args.lexicon else None
            definitions = json.loads(args.definitions.read_text(encoding="utf-8-sig")) if args.definitions else None
            if args.definitions and not isinstance(definitions, list):
                raise ValueError("expected a JSON array of definitions")
            packet = question(args.formula, ident, bind=bindings, premises=args.given,
                              context=args.context, lexicon=lexicon, definitions=definitions)
            logic_writer()(packet, args.wav)
        elif args.mode == "ask-action":
            from .action_exchange import request
            from .lexicon import Lexicon
            from .logic_syntax import sentence

            lexicon = Lexicon.read(args.lexicon) if args.lexicon else None
            when = sentence(args.when, lexicon=lexicon) if args.when is not None else None
            ident = secrets.randbits(32) if args.id is None else args.id
            packet = request(args.action, json.loads(args.arguments), ident, when=when,
                             context=args.context, lexicon=lexicon)
            logic_writer()(packet, args.wav)
        elif args.mode in ("propose", "send-intent"):
            from .intent import IntentLanguage
            from .lexicon import Lexicon

            public = IntentLanguage.read(Lexicon.read(args.lexicon), args.language)
            if args.mode == "propose":
                print(json.dumps(public.propose(args.text, backend=args.backend), indent=2))
            else:
                draft = json.loads(args.draft.read_text(encoding="utf-8-sig"))
                ident = secrets.randbits(32) if args.id is None else args.id
                logic_writer()(public.packet(draft, ident), args.wav)
        elif args.mode == "codebook":
            from .meow_codebook import export

            print(json.dumps(export(), indent=2))
        else:
            _duet("blue", Path("runs"))
    except (ValueError, OSError, EOFError, KeyError, wave.Error, sqlite3.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"awlp-meow: {exc}\n")


if __name__ == "__main__":
    main()
