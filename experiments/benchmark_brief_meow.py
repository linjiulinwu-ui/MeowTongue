"""Measure original-speed short recordings against the full rhythmic carrier."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
import wave

import numpy as np

from awlp import __version__, codec
from awlp.meow_compact import BRIEF, COMPACT_PROFILES, RATE, _alphabet, _payload, read_compact, recognize_slot
from awlp.meow_compact import scan_compact, write_compact
from awlp.meow_live import LiveDecoder
from awlp.modem import noisy, write_wav
from awlp.speech import message

from benchmark_voice_channel import opus, read_json

CARRIERS = ("rhythmic-meow", "brief-meow")
OPTIONS = {"dense_logic": True, "compact_text": True, "han_text": True, "packed_questions": True,
           "packed_replies": True, "compact_open": True, "compact_turns": True}
SEED = 42042
LEAD, TAIL = 8723, RATE // 4


def corpus() -> list[tuple[str, codec.Message]]:
    packed = read_json("packed-questions-dev40.json")["packed"]
    replies = {record["case"]: record["reply"] for record in read_json("packed-replies-dev41.json")["cases"]}
    dialogue = read_json("packed-replies-dialogue-dev41.json")["events"]
    first = dialogue[0]["message"]
    return [
        ("text", {**message("如果窗还开着，稍等一下。夜のラボ。"), "id": 42100}),
        ("ownership", packed[0]["received"]),
        ("bindings", replies["common-items"]),
        ("missing-evidence", replies["incomplete-delivery-count"]),
        ("conflict", replies["conflicting-closure"]),
        ("dialogue-open", first),
    ]


def pcm(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2"), wav.getframerate()


def stress(samples: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    bins = np.fft.rfftfreq(samples.size, 1 / RATE)
    spectrum = np.fft.rfft(samples)
    spectrum[(bins < 300) | (bins > 3400)] = 0
    narrowed = np.rint(np.fft.irfft(spectrum, n=samples.size) * .5).astype("<i2")
    return np.pad(noisy(narrowed, 20, rng), (LEAD, TAIL))


def evaluate(path: Path, carrier: str, packet: codec.Message, *, live: bool) -> dict:
    expected = codec.encode(packet)
    try:
        direct = [read_compact(path, profile=COMPACT_PROFILES[carrier])]
    except ValueError:
        direct = []
    scanned = [(frame.carrier, codec.encode(frame.message)) for frame in scan_compact(path)]
    if scanned and scanned != [(carrier, expected)]:
        raise ValueError(f"{path.name} produced an altered or duplicate scanned frame")
    if direct and [codec.encode(item) for item in direct] != [expected]:
        raise ValueError(f"{path.name} produced an altered result")
    results = {"direct": bool(direct), "scan": bool(scanned)}
    if live:
        signal, rate = pcm(path)
        receiver = LiveDecoder(rate)
        frames = [frame for start in range(0, signal.size, 8192)
                  for frame in receiver.feed(signal[start:start + 8192])]
        frames.extend(receiver.finish())
        streamed = [(frame.carrier, codec.encode(frame.message)) for frame in frames]
        if streamed and streamed != [(carrier, expected)]:
            raise ValueError(f"{path.name} produced an altered or duplicate live frame")
        results["live"] = bool(streamed)
    return results


def symbol_trial(folder: Path, ffmpeg: str) -> dict:
    templates, references = _alphabet(BRIEF)
    order = np.random.default_rng(SEED).permutation(64)
    source, target = folder / "symbols.wav", folder / "symbols-opus8k.wav"
    write_wav(source, templates[order].flatten(), rate=RATE)
    opus(source, target, ffmpeg, 8000)
    signal, rate = pcm(target)
    resampled = np.interp(np.arange(64 * BRIEF.slot) * rate / RATE, np.arange(signal.size), signal)
    correct = rejected = wrong = 0
    for expected, observed in zip(order, resampled.reshape(64, BRIEF.slot), strict=True):
        try:
            verdict = recognize_slot(observed, BRIEF, references)
        except ValueError:
            rejected += 1
        else:
            if verdict == expected:
                correct += 1
            else:
                wrong += 1
    return {"items": 64, "bitrate": 8000, "known_alignment_at_source": True,
            "correct": correct, "rejected": rejected, "wrong": wrong}


def run(root: Path, ffmpeg: str) -> dict:
    lengths, trials = [], []
    for index, (case, packet) in enumerate(corpus()):
        payloads = []
        for carrier in CARRIERS:
            profile = COMPACT_PROFILES[carrier]
            folder = root / carrier / case
            folder.mkdir(parents=True, exist_ok=True)
            clean = folder / "clean.wav"
            write_compact(packet, clean, profile=profile, **OPTIONS)
            samples, rate = pcm(clean)
            body = _payload(packet, True, profile, False, **OPTIONS)
            payloads.append(body)
            lengths.append({"case": case, "carrier": carrier, "seconds": samples.size / rate,
                            "calls": 5 + 4 * ((len(body[1]) + 2) // 3)})
            channel_input = folder / "padded.wav"
            write_wav(channel_input, np.pad(samples, (LEAD, TAIL)), rate=RATE)
            band = folder / "band-noise.wav"
            write_wav(band, stress(samples, np.random.default_rng(SEED + index)), rate=RATE)
            channels = {"clean": clean, "band-noise": band}
            for rate in (8000, 12000):
                key = f"opus{rate // 1000}k"
                output = folder / f"{key}.wav"
                opus(channel_input, output, ffmpeg, rate)
                channels[key] = output
            for condition, path in channels.items():
                heard = evaluate(path, carrier, packet, live=condition in ("clean", "opus8k"))
                if condition == "clean" and not all(heard.values()):
                    raise ValueError(f"clean {carrier} WAV failed for {case}")
                trials.append({"case": case, "carrier": carrier, "condition": condition, **heard})
        if payloads[0] != payloads[1]:
            raise ValueError(f"comparison changed the encoded payload of {case}")
    version = subprocess.check_output([ffmpeg, "-version"], text=True, encoding="utf-8").splitlines()[0]
    return {"version": __version__, "python": platform.python_version(), "platform": platform.system(),
            "ffmpeg": version, "seed": SEED, "conditions": {"band_hz": [300, 3400], "snr_db": 20,
            "padding_samples": [LEAD, TAIL], "opus_bitrates": [8000, 12000]},
            "durations": lengths, "trials": trials, "symbol_trial": symbol_trial(root, ffmpeg)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / "results.json"
    report.write_text(json.dumps(run(args.out, args.ffmpeg), indent=2) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
