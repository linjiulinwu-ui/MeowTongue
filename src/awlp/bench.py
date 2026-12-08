"""Measured A–D experiments with an identical aligned PCM link for all codecs."""
import argparse
import importlib.metadata
import json
import multiprocessing
import platform
import re
import sys
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from statistics import mean
from time import perf_counter_ns, process_time_ns

import msgspec
import numpy as np

from .agents import describe, request, respond
from .codec import decode, encode
from .modem import RATE, WIDTH, demodulate, modulate, noisy


def parse_text(data: bytes) -> dict:
    pattern = r"Protocol 1, request (\d+)\. Please verify the observation at \((-?\d+), (-?\d+)\) with confidence ([\d.]+)\."
    match = re.fullmatch(pattern, data.decode())
    if match is None:
        raise ValueError("unrecognized controlled English")
    ident, x, y, conf = match.groups()
    return request(int(x), int(y), float(conf), int(ident))


def profile(operation: Callable, inputs: list) -> dict:
    start, cpu = perf_counter_ns(), process_time_ns()
    for item in inputs:
        operation(item)
    wall, used = perf_counter_ns() - start, process_time_ns() - cpu
    tracemalloc.start()
    try:
        for item in inputs:
            operation(item)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return dict(calls=len(inputs), wall_ns=wall, cpu_ns=used, peak_traced_bytes=peak)


CODECS = {
    "english": (lambda m: describe(m).encode(), parse_text),
    "json": (lambda m: json.dumps(m, separators=(",", ":")).encode(), json.loads),
    "msgpack": (msgspec.msgpack.encode, msgspec.msgpack.decode),
    "awlp": (encode, decode),
}


def receive_trial(name: str, samples: np.ndarray) -> tuple[dict | None, str | None]:
    """Worker input consists solely of the public format name and received PCM."""
    raw = demodulate(samples)
    try:
        recovered = CODECS[name][1](raw)
        encode(recovered)
        return recovered, respond(recovered)["fields"].get("state")
    except (ValueError, TypeError, KeyError, msgspec.DecodeError):
        return None, None


def experiment(cfg: dict) -> dict:
    with multiprocessing.get_context("spawn").Pool(1) as receiver:
        return measure(cfg, receiver.apply)


def measure(cfg: dict, dispatch: Callable) -> dict:
    n, seed = cfg["trials"], cfg["seed"]
    if n < 1:
        raise ValueError("positive trial count required")
    rng = np.random.default_rng(seed)
    tasks = [request(int(rng.integers(-20, 120)), int(rng.integers(-20, 120)),
                     int(rng.integers(60, 101)) / 100, i) for i in range(n)]
    result = dict(config=cfg, python=sys.version, platform=platform.platform(), cpu=platform.processor(),
                  packages={k: importlib.metadata.version(k) for k in ("numpy", "msgspec")},
                  model="deterministic grid verifier v1", dataset=tasks, A={}, B=[], C={}, D={})
    # Start the receiving process before timing the first trial.
    dispatch(len, ([],))
    for name, (pack, unpack) in CODECS.items():
        frames = [pack(m) for m in tasks]
        assert all(unpack(b) == m for b, m in zip(frames, tasks))
        result["A"][name] = dict(payload_bits=sum(map(len, frames))*8, messages=n)
        result["D"][name] = dict(encode=profile(pack, tasks), decode=profile(unpack, frames),
                                 modulate=profile(modulate, frames),
                                 demodulate=profile(demodulate, [modulate(b) for b in frames]))
        correct, failures, air, wall = 0, 0, [], []
        for i, task in enumerate(tasks):
            f = task["fields"]
            expected = "accepted" if min(f["x"], f["y"]) >= 0 and max(f["x"], f["y"]) <= 99 and f["confidence"] >= .8 else "rejected"
            channel = np.random.default_rng([seed, 1, i])
            start = perf_counter_ns()
            samples = modulate(pack(task))
            air.append(len(samples)/RATE)
            received = noisy(samples, cfg["task_snr_db"], channel)
            recovered, state = dispatch(receive_trial, (name, received))
            correct += int(state == expected and recovered == task)
            failures += int(recovered is None)
            wall.append((perf_counter_ns()-start)/1e6)
        result["C"][name] = dict(correct=correct, decode_errors=failures, trials=n,
                                 mean_request_air_s=mean(air), mean_compute_ms=mean(wall))
    for snr in cfg["snr_db"]:
        errors = bits = failed = 0
        for i, task in enumerate(tasks):
            frame = encode(task)
            channel = np.random.default_rng([seed, 2, i])
            output = demodulate(noisy(modulate(frame), snr, channel))
            count = sum((a ^ b).bit_count() for a, b in zip(frame, output))
            errors += count
            bits += len(frame)*8
            failed += int(count > 0)
        result["B"].append(dict(snr_db=snr, bit_errors=errors, bits=bits, ber=errors/bits,
                                failed_frames=failed, trials=n))
    result["modem"] = dict(rate_hz=RATE, samples_per_symbol=WIDTH, pcm="mono signed 16-bit")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = experiment(json.loads(args.config.read_text(encoding="utf8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
