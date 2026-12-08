"""Run two independent AWLP endpoints using recorded calls by default."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from time import perf_counter
import wave
import webbrowser

import numpy as np

from .codec import encode
from .demo_report import render
from .meow_compact import COMPACT_PROFILES, _alphabet
from .modem import PCM, demodulate, noisy, write_wav
from .station import CARRIERS


def station(*args: object) -> dict:
    command = [sys.executable, "-m", "awlp.station", *map(str, args)]
    return json.loads(subprocess.check_output(command, stdin=subprocess.DEVNULL))


def _pcm(path: Path) -> tuple[PCM, int]:
    with wave.open(str(path), "rb") as source:
        count = source.getnframes()
        if (source.getnchannels(), source.getsampwidth()) != (1, 2) or not count:
            raise ValueError("demo expects nonempty mono PCM16")
        raw = source.readframes(count)
        if len(raw) != count * 2:
            raise ValueError("truncated demo WAV")
        return np.frombuffer(raw, dtype="<i2"), source.getframerate()


def _wire(samples: PCM, canonical: bytes, carrier: str) -> dict:
    if carrier == "fsk":
        decoded = demodulate(samples)
        if decoded != canonical:
            raise ValueError("transmitter WAV differs from its AWLP frame")
        symbols = np.unpackbits(np.frombuffer(decoded, dtype=np.uint8)).tolist()
        width = 1
    else:
        profile = COMPACT_PROFILES[carrier]
        slots, _ = _alphabet(profile)
        window = profile.analysis_samples
        by_samples = {slot[:window].tobytes(): index for index, slot in enumerate(slots)}
        symbols = []
        start = 0
        while start < samples.size:
            symbol = by_samples[samples[start:start + window].tobytes()]
            length = profile.call_samples(symbol)
            if not np.array_equal(samples[start:start + length], slots[symbol, :length]):
                raise ValueError("transmitter WAV contains an incomplete or modified call")
            symbols.append(symbol)
            start += length
        width = 6
    return {"canonical_hex": canonical.hex(" "), "symbols": symbols, "symbol_width": width}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--x", type=int, default=32)
    parser.add_argument("--y", type=int, default=56)
    parser.add_argument("--confidence", type=float, default=.93)
    parser.add_argument("--snr", type=float, help="request channel SNR in dB before PCM clipping")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--backend", choices=["mock", "llm"], default="mock")
    parser.add_argument("--carrier", choices=CARRIERS, default="brief-meow",
                        help="original-speed brief meows by default; fsk is the electronic reference")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    run = Path(mkdtemp(prefix="exchange-", dir=args.out)).resolve()
    tx, rx, ack = (run / name for name in ("sent.wav", "received.wav", "reply.wav"))
    start = perf_counter()
    mode = ("--carrier", args.carrier)
    sent = station("send", tx, "--x", args.x, "--y", args.y, "--confidence", args.confidence, *mode)
    samples, rate = _pcm(tx)
    received = samples if args.snr is None else noisy(samples, args.snr, np.random.default_rng(args.seed))
    write_wav(rx, received, rate=rate)
    decoded = reply = None
    problem = ""
    try:
        decoded = station("receive", rx, "--reply", ack, "--backend", args.backend, *mode)
        reply = station("receive", ack, *mode)
    except subprocess.CalledProcessError as exc:
        problem = f"收发端未完成交换（退出码 {exc.returncode}）。"
    elapsed = perf_counter() - start
    success = decoded == sent and reply is not None and reply["fields"].get("context") == sent["id"]
    returned = None
    if reply is not None:
        returned, reply_rate = _pcm(ack)
        if reply_rate != rate:
            raise ValueError("reply used a different sample rate from the requested carrier")
    raw = encode(sent)
    result = {"success": success, "carrier": args.carrier, "backend": args.backend, "original": sent,
              "decoded": decoded, "reply": reply, "verdict": reply["fields"].get("state") if reply else None,
              "diagnostic": problem, "channel": {"snr_db": args.snr, "seed": args.seed},
              "metrics": {"json_bytes": len(json.dumps(sent, separators=(",", ":"), ensure_ascii=False).encode()),
                          "canonical_bytes": len(raw), "sample_rate_hz": rate,
                          "request_audio_seconds": samples.size / rate,
                          "reply_audio_seconds": returned.size / rate if returned is not None else None,
                          "wall_seconds": round(elapsed, 6)},
              "wire": _wire(samples, raw, args.carrier)}
    structured = run / "report.json"
    structured.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = run / "index.html"
    report.write_text(render(result, received, returned), encoding="utf-8")
    print(json.dumps(dict(success=success, report=str(report), json_report=str(structured),
                          carrier=args.carrier, reply=reply)))
    if not args.no_browser:
        webbrowser.open(report.as_uri())
    if not success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
