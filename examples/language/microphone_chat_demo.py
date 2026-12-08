"""Exercise the live microphone CLI over simulated PortAudio devices and real cat PCM."""

import argparse
import json
from pathlib import Path
import platform
import random
import sys
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

from awlp import __version__
from awlp.chat_compact import SHARED_PROTOCOL
from awlp.meow_compact import COMPACT_PROFILES, RATE
from awlp.meow_input import write_pcm

from live_chat_demo import relay_chat, verify_chat_history, worker as model_worker
from natural_session_demo import save


MIC = 3
SPEAKER = 4
TURNAROUND = 0.05


class SimulatedAudio:
    """Make the CLI's speaker and microphone communicate through binary standard IO."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.guards: list[float] = []
        self.input_open = False
        self.paused_at: float | None = None
        self.speaker_open = False
        self.reads = 0
        self.output_bytes = 0
        self.output_checks = 0

    def check_output(self, *, device: int, channels: int, dtype: str, samplerate: int) -> None:
        if (device, channels, dtype, samplerate) != (SPEAKER, 1, "int16", RATE):
            raise ValueError("unexpected simulated speaker capability check")
        self.output_checks += 1

    def microphone(self, *, device: int, channels: int, dtype: str, samplerate: int, blocksize: int):
        if (device, channels, dtype, samplerate) != (MIC, 1, "int16", RATE) or blocksize <= 0:
            raise ValueError("unexpected simulated microphone parameters")
        runtime = self

        class Microphone:
            def __enter__(self):
                if runtime.input_open:
                    raise ValueError("simulated microphone was opened twice")
                runtime.input_open = True
                runtime.events.append("input-open")
                return self

            def __exit__(self, *_):
                runtime.input_open = False
                runtime.events.append("input-close")

            def stop(self):
                if not runtime.input_open or runtime.paused_at is not None or runtime.speaker_open:
                    raise ValueError("unexpected simulated microphone pause")
                runtime.paused_at = monotonic()
                runtime.events.append("pause")

            def start(self):
                if runtime.paused_at is None or runtime.speaker_open:
                    raise ValueError("simulated microphone resumed before playback drained")
                runtime.paused_at = None
                runtime.events.append("resume")

            def read(self, frames: int) -> tuple[bytes, bool]:
                if not runtime.input_open or runtime.paused_at is not None or runtime.speaker_open:
                    raise ValueError("simulated microphone was read while paused")
                runtime.reads += 1
                data = sys.stdin.buffer.read1(frames * 2)
                if not data:
                    raise EOFError("simulated microphone PCM input closed")
                if len(data) % 2:
                    final = sys.stdin.buffer.read(1)
                    if not final:
                        raise ValueError("simulated microphone received half a sample")
                    data += final
                return data, False

        return Microphone()

    def speaker(self, *, device: int, channels: int, dtype: str, samplerate: int):
        if (device, channels, dtype, samplerate) != (SPEAKER, 1, "int16", RATE):
            raise ValueError("unexpected simulated speaker parameters")
        runtime = self

        class Speaker:
            def __enter__(self):
                if not runtime.input_open or runtime.paused_at is None or runtime.speaker_open:
                    raise ValueError("simulated speaker started while the microphone was active")
                runtime.guards.append(monotonic() - runtime.paused_at)
                runtime.speaker_open = True
                runtime.events.append("play")
                return self

            def __exit__(self, *_):
                runtime.speaker_open = False
                runtime.events.append("drain")

            def write(self, block: bytes) -> bool:
                if not runtime.speaker_open or runtime.paused_at is None:
                    raise ValueError("simulated speaker wrote while the microphone was active")
                write_pcm((block,), sys.stdout.buffer)
                runtime.output_bytes += len(block)
                return False

        return Speaker()

    def report(self) -> dict:
        cycles = len(self.guards)
        if (not cycles or self.reads <= 0 or self.output_bytes <= 0 or self.output_checks != 1 or self.input_open
                or self.paused_at is not None or self.speaker_open
                or self.events != ["input-open", *(["pause", "play", "drain", "resume"] * cycles), "input-close"]):
            raise ValueError("simulated audio devices did not complete every half-duplex switch")
        if min(self.guards) + 0.002 < TURNAROUND:
            raise ValueError("simulated speaker missed the requested turnaround guard")
        return {"events": self.events, "playback_turns": cycles, "capture_reads": self.reads,
                "minimum_guard_seconds": round(min(self.guards), 6), "output_bytes": self.output_bytes,
                "output_sample_rate": RATE}


def microphone_worker(log: Path, argv: list[str]) -> None:
    audio = SimulatedAudio()
    devices = SimpleNamespace(RawInputStream=audio.microphone, RawOutputStream=audio.speaker,
                              check_output_settings=audio.check_output, PortAudioError=OSError)
    with patch.dict(sys.modules, sounddevice=devices):
        model_worker(argv)
    save(log, audio.report())


def compare(folder: Path, *, seed: int, carrier: str) -> dict:
    rng = random.Random(seed)
    route = f"walk_{rng.randrange(10_000_000):07d}"
    dry = ["not", ["wet", route]]
    cases = {}
    for known in (False, True):
        expected = "true" if known else "unknown"
        trial = f"trial_{rng.getrandbits(48):012x}"
        commands, reports, device_logs = [], [], []
        for role in ("start", "answer"):
            local = folder / trial / role
            local.mkdir(parents=True, exist_ok=True)
            start = role == "start"
            facts = [{"id": "route-wetness", "literal": dry}] if start else (
                [{"id": "route-survey", "literal": ["intact", route]}] if known else [])
            inputs = save(local / "knowledge.json", {"facts": facts})
            report, devices = local / "report.json", local / "devices.json"
            intent = f"Find out if recent rain makes it unsafe to walk {route}" if start else "Check the received route"
            command = [sys.executable, str(Path(__file__).resolve()), "--worker", str(devices), "chat", role,
                       "--intent", intent, "--knowledge", str(inputs), "--report", str(report), "--carrier", carrier,
                       "--max-turns", "3", "--mic", "--device", str(MIC), "--speaker", str(SPEAKER),
                       "--rate", str(RATE), "--turnaround", str(TURNAROUND)]
            if start:
                command.append("--shared-definitions")
            commands.append(command)
            reports.append(report)
            device_logs.append(devices)
        sender, receiver, audio = relay_chat(*commands, reports, timeout=240)
        verify_chat_history(sender)
        verify_chat_history(receiver)
        history = sender["history"]
        mirrored = [{**turn, "speaker": "peer" if turn["speaker"] == "self" else "self"} for turn in history]
        if (sender["protocol"] != SHARED_PROTOCOL or receiver["protocol"] != SHARED_PROTOCOL
                or sender["catalog"] != receiver["catalog"] or receiver["history"] != mirrored
                or [turn["act"]["act"] for turn in history] != ["define", "ask", "ask"]
                or history[1]["act"] != {"act": "ask", "ask": ["wet", route]}
                or history[1]["outcome"] != {"state": "false", "value": {"state": "false", "refute": ["route-wetness"]}}
                or history[2]["act"] != {"act": "ask", "ask": ["rain_passage"], "with": [dry]}):
            raise ValueError("simulated microphone dialogue did not transfer the shared definition and premise")
        outcome = {"state": expected, "value": {"state": expected}}
        if known:
            outcome["value"]["support"] = ["premise:0", "route-survey"]
        else:
            outcome["value"]["need"] = [["intact", route]]
        if history[2]["outcome"] != outcome:
            raise ValueError("receiver-only evidence did not produce the expected result over PCM")
        hardware = {role: json.loads(log.read_text(encoding="utf-8")) for role, log in zip(
            ("start", "answer"), device_logs, strict=True)}
        for role, direction in (("start", "a_to_b"), ("answer", "b_to_a")):
            capture, recorded = audio[direction], hardware[role]
            if (capture["frames"] != 5 or recorded["playback_turns"] != capture["frames"]
                    or recorded["output_bytes"] != round(capture["seconds"] * RATE * 2)):
                raise ValueError("device switches or playback bytes differed from the decoded stream")
        cases[expected] = {"trial": trial, "history": history, "audio": audio, "devices": hardware}
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "device_backend": "simulated PortAudio over unpaced PCM pipes", "model": "local HTTP-interface substitute",
            "protocol": SHARED_PROTOCOL, "carrier": carrier, "seed": seed, "route": route,
            "turnaround_seconds": TURNAROUND, "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261127)
    parser.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    print(save(args.out / "results.json", compare(args.out, seed=args.seed, carrier=args.carrier)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        microphone_worker(Path(sys.argv[2]), sys.argv[3:])
    else:
        main()
