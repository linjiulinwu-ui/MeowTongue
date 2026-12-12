"""Standalone blind receiver. Deploy only this file and the public AWLP package."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json

from pathlib import Path
import re
import shutil
from time import perf_counter
import wave

import numpy as np

from awlp.meow_compact import RATE, scan_compact


def file_hash(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def normalize(raw, derived):
    """Stream mono/stereo integer PCM16 at native rate into a separate mono file."""
    with wave.open(str(raw), "rb") as src, wave.open(str(derived), "wb") as dst:
        rate, channels = src.getframerate(), src.getnchannels()
        n = src.getnframes()
        if channels not in (1, 2) or src.getsampwidth()!=2 or not n or rate < 8000:
            raise ValueError("use native PCM16 mono/stereo >= 8 kHz")
        dst.setparams((1, 2, RATE, 0, "NONE", ""))
        # Interpolate on one global clock. Include a neighbour across each chunk boundary.
        samples = n*RATE//rate
        power = 0.0
        for k in range(0, samples, RATE*10):
            pos = np.arange(k, min(k+RATE*10, samples), dtype=np.float64) * rate/RATE
            start = int(pos[0])
            src.setpos(start)
            count = min(n-start, int(pos[-1])+2-start)
            data = src.readframes(count)
            if len(data)!=count*channels*2:
                raise ValueError("truncated PCM")
            mono = np.frombuffer(data, "<i2").reshape(-1, channels).mean(axis=1)
            signal = np.rint(np.interp(pos-start, np.arange(count), mono))
            power += float(np.sum(signal**2))
            dst.writeframesraw(signal.astype("<i2").tobytes())
    return dict(rate=rate, channels=channels, bits=16, seconds=n/rate,
                derived_rms_relative_full_scale=(power/max(samples,1))**.5/32768,
                chain=f"mean channels, linear interpolation to {RATE}, nearest-even PCM16")


def receive(root, key, source=None, device=None, seconds=None, rate=48000, channels=1):
    if not re.fullmatch("[0-9a-f]{24}", key):
        raise ValueError("opaque window key required")
    folder = root/key
    folder.mkdir(parents=True, exist_ok=False)
    raw = folder/"raw.wav"
    derived = folder/"derived.wav"
    start = datetime.now(timezone.utc).isoformat()
    if source is None:
        import sounddevice as sd
        with sd.RawInputStream(samplerate=rate, channels=channels, dtype="int16", device=device) as stream:
            with wave.open(str(raw), "wb") as wav:
                wav.setparams((channels, 2, rate, 0, "NONE", ""))
                remaining = round(rate*seconds)
                while remaining > 0:
                    count = min(rate, remaining)
                    buf, overflow = stream.read(count)
                    wav.writeframesraw(bytes(buf))
                    if overflow:
                        raise RuntimeError("RX overflow, retain failed recording")
                    remaining -= count
    else:
        shutil.copyfile(source, raw)
        if file_hash(raw) != file_hash(source):
            raise ValueError("source changed during import")
    end = datetime.now(timezone.utc).isoformat()
    meta = normalize(raw, derived)
    t0 = perf_counter()
    frames = [asdict(frame) for frame in scan_compact(derived)]
    result = dict(key=key, offline_scan_seconds=perf_counter()-t0, frames=frames,
                  operation="import" if source else "record", started=start, ended=end,
                  raw_sha256=file_hash(raw), derived_sha256=file_hash(derived), **meta)
    with (folder/"scan.json").open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("key")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source", type=Path)
    mode.add_argument("--record-seconds", type=float)
    p.add_argument("--device", type=int)
    p.add_argument("--rate", type=int, default=48000)
    p.add_argument("--channels", type=int, choices=[1,2], default=1)
    a = p.parse_args()
    record = receive(a.root, a.key, a.source, a.device, a.record_seconds, a.rate, a.channels)
    print(record["key"], record["raw_sha256"])
