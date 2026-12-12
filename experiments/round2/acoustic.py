"""R2 development channel measurements. No playback or capture in this module."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
from time import perf_counter
import wave

import numpy as np

from awlp import cat_voice, codec, modem
from awlp.meow_compact import (BRIEF, COMPACT_PROFILES, RATE, _alphabet, header_slots,
                               recognize_slot, scan_compact)

PROFILES = ("brief-meow", "protected-brief-meow")
SEED = 623071
IR = {"light": [(384, .18), (960, .07)],
      "medium": [(720, .38), (2112, .22), (4272, .14)],
      "heavy": [(1440, .67), (3552, .52), (6096, .42), (8400, .35)]}
GRID = {"clean": [0], "snr_db": [30, 20, 10, 0], "gain_db": [-12, -6, 0, 6],
        "echo": list(IR), "clock_ppm": [-500, -200, -100, 0, 100, 200, 500],
        "roundtrip_hz": [44100, 48000], "prefix": [6789], "preamble_mute": [2],
        "slot_mute": [1], "insert": [480], "delete": [480]}


def digest(data):
    return sha256(data).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def packets(seed, count, prefix):
    rng = random.Random(seed)
    for i, ident in enumerate(rng.sample(range(1024, 65536), count)):
        values = {key: bool(rng.randrange(2)) for key in ("wet", "open", "warm")[:1+i % 3]}
        yield {"version": 1, "kind": "fact", "id": ident,
               "fields": {"context": rng.randrange(1024, 65536),
                          "subject": f"{prefix}{i:02}", "value": values}}


def encode(packet, carrier, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    score = cat_voice.compile_score(packet, carrier=carrier)
    score.write(path)
    raw = codec.encode(packet)
    with wave.open(str(path), "rb") as wav:
        samples = wav.getnframes()
    app = {k: v for k, v in packet["fields"].items() if k != "context"}
    return {"packet": packet, "carrier": carrier, "symbols": len(score.symbols),
            "seconds": samples / RATE, "wav_bytes": path.stat().st_size,
            "wav_sha256": digest(path.read_bytes()), "frame_sha256": digest(raw),
            "frame_bytes": len(raw), "app_bytes": len(json.dumps(app, sort_keys=True,
            ensure_ascii=False, separators=(",", ":")).encode())}


def read_pcm(path):
    with wave.open(str(path), "rb") as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")


def resample(x, scale):
    return np.interp(np.arange(round(len(x)*scale)) / scale, np.arange(len(x)), x)


def degrade(samples, carrier, factor, value, seed):
    x = samples.astype(float)
    pos = header_slots(COMPACT_PROFILES[carrier]) * BRIEF.slot
    meta = {}
    if factor == "snr_db":
        sigma = np.sqrt(np.mean(x*x) * 10**(-value/10))
        noise = np.random.default_rng(seed).normal(0, sigma, len(x))
        meta.update(seed=seed, sigma=sigma, noise_sha256=digest(noise.astype("<f8").tobytes()))
        x += noise
    elif factor == "echo":
        ir = np.zeros(IR[value][-1][0]+1, dtype="<f8")
        ir[0] = 1
        for delay, gain in IR[value]:
            ir[delay] = gain
            x[delay:] += samples[:-delay] * gain
        meta.update(ir_sha256=digest(ir.tobytes()))
    elif factor == "gain_db":
        x *= 10**(value/20)
    elif factor == "roundtrip_hz":
        x = resample(resample(x, value/RATE), RATE/value)
    elif factor == "clock_ppm":
        x = resample(x, 1+value/1e6)
    elif factor == "prefix":
        x = np.pad(x, (value, 0))
    elif factor == "preamble_mute":
        x[:BRIEF.slot*value] = 0
    elif factor == "slot_mute":
        x[pos:pos+BRIEF.slot*value] = 0
    elif factor == "delete":
        x = np.concatenate((x[:pos], x[pos+value:]))
    elif factor == "insert":
        x = np.concatenate((x[:pos], np.zeros(value), x[pos:]))
    elif factor != "clean":
        raise ValueError(factor)
    x = np.rint(x)
    meta["clipped"] = int(np.count_nonzero((x < -32768) | (x > 32767)))
    return np.clip(x, -32768, 32767).astype("<i2"), meta


def scan(path):
    start = perf_counter()
    frames = [asdict(frame) for frame in scan_compact(path)]
    return {"frames": frames, "offline_scan_seconds": perf_counter()-start}


def aligned(samples, carrier, symbols):
    """Known TX grid diagnostics only. No missing symbols excluded from SER."""
    p = COMPACT_PROFILES[carrier]
    refs = _alphabet(p)[1]
    missing = wrong = bits = 0
    for i, symbol in enumerate(symbols):
        try:
            got = recognize_slot(samples[i*p.slot:(i+1)*p.slot], p, refs)
        except ValueError:
            got = None
        if got is None:
            missing += 1
        elif got != symbol:
            wrong += 1
            bits += (got ^ symbol).bit_count()
    return {"symbol_errors": missing+wrong, "erasures": missing, "symbols": len(symbols),
            "bit_errors": bits, "decided_bits": (len(symbols)-missing)*6}


def digital(out):
    root = out / "digital"
    root.mkdir(parents=True, exist_ok=True)
    rows, sources = [], []
    for i, packet in enumerate(packets(SEED, 3, "D")):
        for carrier in PROFILES:
            path = root / f"{i}-{carrier}.wav"
            source = encode(packet, carrier, path)
            fsk = modem.modulate(codec.encode(packet))
            source.update(fsk_seconds=len(fsk)/modem.RATE, fsk_pcm_bytes=fsk.nbytes,
                          file=path.name)
            sources.append(source)
            samples = read_pcm(path)
            symbols = cat_voice.compile_score(packet, carrier=carrier).symbols
            for factor, values in GRID.items():
                for value in values:
                    received, meta = degrade(samples, carrier, factor, value, SEED+len(rows))
                    trial = root / f"{len(rows):04}.wav"
                    modem.write_wav(trial, received, rate=RATE)
                    result = scan(trial)
                    valid = [f["carrier"] == carrier and codec.encode(f["message"]) == codec.encode(packet)
                             for f in result["frames"]]
                    diag = None if factor in ("clock_ppm", "delete", "insert") else aligned(
                        received[value:] if factor == "prefix" else received, carrier, symbols)
                    row = dict(source=path.name, file=trial.name, wav_sha256=digest(trial.read_bytes()),
                               carrier=carrier, factor=factor, value=value, seconds=len(received)/RATE,
                               layer="digital_reference" if factor == "clean" else "simulated_channel",
                               exact=any(valid), wrong=valid.count(False), duplicate=max(0,sum(valid)-1),
                               alignment_diagnostic=diag, **result, **meta)
                    rows.append(row)
                    with (root / "progress.jsonl").open("w" if len(rows)==1 else "a") as stream:
                        stream.write(json.dumps(row)+"\n")
    summary = {}
    for layer in ("digital_reference", "simulated_channel"):
        group = [r for r in rows if r["layer"] == layer]
        summary[layer] = dict(exact=sum(r["exact"] for r in group), total=len(group),
                              wrong=sum(r["wrong"] for r in group))
    return dict(version="R2-dev", seed=SEED, model="reference codec", date=datetime.now(timezone.utc).isoformat(),
                command=f"python -m experiments.round2.acoustic {out.as_posix()!r}",
                grid=GRID, ir_taps=IR, rate=RATE, numpy=np.__version__,
                algorithms="PCG64 Gaussian RMS whole frame, float64 LE hashes, sparse FIR truncated, "
                "linear interpolation at n/scale, first body slot edits, nearest even PCM16 saturation",
                sources=sources, trials=rows, summary=summary)


def run(out: Path):
    data = digital(out)
    from .acoustic_capture import plan
    data["summary"]["physical_air"] = plan(out / "air")
    dump(out / "acoustic.json", data)
    return data["summary"]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(json.dumps(run(parser.parse_args().out), indent=2))
