"""Rebuild all recorded frames and check their payloads and WAV hashes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "experiments/results/ai-cat-exchange-dev113.json"
EXCHANGE = ROOT / "examples/language/agent_audio_exchange.py"


def run(output: Path) -> None:
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=True)
    for frame in evidence["frames"]:
        ident = frame["id"]
        payload = output / f"{ident}.json"
        audio = output / f"{ident}.wav"
        payload.write_text(json.dumps(frame["payload"], ensure_ascii=False), encoding="utf-8")
        command = [sys.executable, "-X", "utf8", str(EXCHANGE), "send", str(payload), str(audio), "--id", str(ident)]
        if frame["context"] is not None:
            command.extend(["--context", str(frame["context"])])
        metrics = json.loads(subprocess.check_output(command))
        received = json.loads(subprocess.check_output([sys.executable, "-X", "utf8", str(EXCHANGE), "receive", str(audio)]))
        if received != {key: frame[key] for key in ("id", "context", "payload")}:
            raise ValueError(f"WAV {ident}: recovered a different payload")
        if any(metrics[key] != frame["metrics"][key] for key in metrics):
            raise ValueError(f"WAV {ident}: transport metrics changed")
        if sha256(audio.read_bytes()).hexdigest() != frame["wav_sha256"]:
            raise ValueError(f"WAV {ident}: SHA-256 differs from the archived exchange")
    print(f"Replayed {len(evidence['frames'])} AWLP WAVs and verified payloads, metrics and hashes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/ai-cat-exchange/replay")
    run(parser.parse_args().out)
