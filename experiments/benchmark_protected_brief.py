"""Compare exact reception after erased and misidentified short cat calls."""

import argparse
import json
from pathlib import Path
import platform
import subprocess

import numpy as np

from awlp import __version__
from awlp.meow_compact import COMPACT_PROFILES, RATE, _alphabet, header_slots, write_compact
from awlp.modem import write_wav

from benchmark_brief_meow import LEAD, OPTIONS, TAIL, corpus, evaluate, pcm
from benchmark_voice_channel import opus

CARRIERS = ("brief-meow", "protected-brief-meow")
CASES = ("ownership", "missing-evidence", "conflict")
REPAIRABLE = ("header-two", "body-six", "body-twelve", "header-and-body", "wrong-call")


def test_recordings(path: Path, carrier: str, packet: dict, ffmpeg: str) -> tuple[dict, list[dict]]:
    profile = COMPACT_PROFILES[carrier]
    path.mkdir(parents=True, exist_ok=True)
    source = path / "clean.wav"
    write_compact(packet, source, profile=profile, **OPTIONS)
    samples, rate = pcm(source)
    calls = samples.reshape(-1, profile.slot)
    clean = {"calls": len(calls), "seconds": samples.size / rate}
    start = header_slots(profile)
    edits = {
        "sync-one": [0],
        "header-two": [2, 4],
        "header-three": [2, 3, 4],
        "body-six": list(range(start, start + 6)),
        "body-twelve": list(range(start, start + 12)),
        "body-thirteen": list(range(start, start + 13)),
        "header-and-body": [2, 4, *range(start, start + 12)],
    }
    recordings = {"clean": source}
    for name, missing in edits.items():
        changed = calls.copy()
        changed[missing] = 0
        path_to_write = path / f"{name}.wav"
        write_wav(path_to_write, changed.flatten(), rate=RATE)
        recordings[name] = path_to_write
    changed = calls.copy()
    slots, _ = _alphabet(profile)
    changed[start] = slots[63] if not np.array_equal(changed[start], slots[63]) else slots[0]
    write_wav(path / "wrong-call.wav", changed.flatten(), rate=RATE)
    recordings["wrong-call"] = path / "wrong-call.wav"
    write_wav(path / "time-removed.wav", np.delete(calls, start, axis=0).flatten(), rate=RATE)
    recordings["time-removed"] = path / "time-removed.wav"

    erased, _ = pcm(recordings["header-and-body"])
    padded = path / "channel-input.wav"
    write_wav(padded, np.pad(erased, (LEAD, TAIL)), rate=RATE)
    compressed = path / "header-and-body-opus8k.wav"
    opus(padded, compressed, ffmpeg, 8000)
    recordings["header-and-body-opus8k"] = compressed
    results = []
    for condition, wav in recordings.items():
        live = condition in ("clean", "header-and-body", "header-and-body-opus8k")
        heard = evaluate(wav, carrier, packet, live=live)
        if condition != "header-and-body-opus8k":
            expected = condition == "clean" or (profile.protected and condition in REPAIRABLE)
            if any(value != expected for value in heard.values()):
                raise ValueError(f"{carrier} received an unexpected {condition} result: {heard}")
        results.append({"condition": condition, "erased_slots": edits.get(condition, []), **heard})
    return clean, results


def run(folder: Path, ffmpeg: str) -> dict:
    cases = []
    for name, packet in corpus():
        if name not in CASES:
            continue
        runs = []
        for carrier in CARRIERS:
            clean, trials = test_recordings(folder / carrier / name, carrier, packet, ffmpeg)
            runs.append({"carrier": carrier, **clean, "trials": trials})
        cases.append({"case": name, "packet": packet, "runs": runs})
    version = subprocess.check_output([ffmpeg, "-version"], text=True, encoding="utf-8").splitlines()[0]
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "ffmpeg": version, "slot_samples": COMPACT_PROFILES[CARRIERS[0]].slot,
            "capture_conditions": {"opus_bitrate": 8000, "opus_input_padding_samples": [LEAD, TAIL]},
            "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / "results.json"
    report.write_text(json.dumps(run(args.out, args.ffmpeg), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
