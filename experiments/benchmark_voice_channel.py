"""Compare AWLP readers on the same recorded-cat audio after controlled channel changes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np

from awlp import __version__, codec
from awlp.meow_compact import RATE, RHYTHM, read_compact, scan_compact, write_compact
from awlp.meow_live import LiveDecoder
from awlp.modem import write_wav


RESULTS = Path(__file__).resolve().parent / "results"
LEADING = 8723
STEP_AT = round(5.73 * RATE)
STEP_SAMPLES = RATE // 50
OUTPUT_RATE = 16_000
STREAM_CONDITIONS = {"opus-8k", "insert20ms"}


def read_json(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def corpus() -> list[tuple[str, dict, dict]]:
    opening = read_json("compact-open-dev32.json")["matched_frames"]
    turns = read_json("compact-turns-dev31.json")["matched_frames"]
    correction, = [row["message"] for row in turns if row["endpoint"] == "initiator" and row["turn"] == 6]
    grounded = read_json("referents-dev29.json")["grounded_clip"]["message"]
    sentence = read_json("han-text-dev28.json")["cases"][1]["message"]
    return [("hello", opening[0]["message"], {"compact_open": True}),
            ("ready", opening[1]["message"], {"compact_open": True}),
            ("correction", correction, {"compact_turns": True}),
            ("grounded", grounded, {}), ("conditional-text", sentence, {"han_text": True})]


def opus(source: Path, target: Path, ffmpeg: str, bps: int) -> None:
    media = target.with_suffix(".opus")
    prefix = [ffmpeg, "-v", "error", "-y"]
    subprocess.run([*prefix, "-i", str(source), "-ac", "1", "-ar", str(OUTPUT_RATE), "-c:a", "libopus",
                    "-application", "voip", "-b:a", str(bps), "-vbr", "on", str(media)], check=True)
    subprocess.run([*prefix, "-i", str(media), "-ar", str(OUTPUT_RATE), "-ac", "1", "-c:a", "pcm_s16le",
                    str(target)], check=True)


def generate(root: Path, ffmpeg: str) -> list[dict]:
    jobs = []
    for name, packet, options in corpus():
        clean_path = root / f"{name}-original.wav"
        write_compact(packet, clean_path, profile=RHYTHM, dense_logic=True, **options)
        with wave.open(str(clean_path), "rb") as source:
            clean = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2").astype(float)
        times = np.arange(clean.size) / RATE
        knots = np.arange(0, times[-1] + .5, .25)
        gain = np.interp(times, knots, np.resize([.20, 1., .45, 1.6], knots.size))
        padded, adjusted = (np.pad(data, (LEADING, RATE)) for data in (clean, clean * gain))
        dropped = np.concatenate((padded[:STEP_AT], padded[STEP_AT + STEP_SAMPLES:]))
        inserted = np.concatenate((padded[:STEP_AT], np.zeros(STEP_SAMPLES), padded[STEP_AT:]))
        muted = padded.copy()
        muted[STEP_AT:STEP_AT + STEP_SAMPLES] = 0
        conditions = {"padded": padded, "gain": adjusted, "mute20ms": muted, "drop20ms": dropped,
                      "insert20ms": inserted}
        for label, audio in conditions.items():
            write_wav(root / f"{name}-{label}.wav", np.rint(np.clip(audio, -32768, 32767)).astype("<i2"), rate=RATE)
        for label, bps in (("opus-12k", 12000), ("opus-8k", 8000)):
            opus(root / f"{name}-gain.wav", root / f"{name}-{label}.wav", ffmpeg, bps)
        for label in (*conditions, "opus-12k", "opus-8k"):
            jobs.append({"name": name, "condition": label, "path": str(root / f"{name}-{label}.wav"), "message": packet})
    return jobs


def evaluate(jobs: list[dict]) -> dict:
    results = []
    for job in jobs:
        path = Path(job["path"])
        exact = codec.encode(job["message"])
        try:
            direct = [read_compact(path, profile=RHYTHM)]
        except ValueError:
            direct = []
        scan = [frame.message for frame in scan_compact(path)]
        received = {"direct": direct, "scan": scan}
        if job["condition"] in STREAM_CONDITIONS:
            heard = []
            with wave.open(str(path), "rb") as source:
                receiver = LiveDecoder(source.getframerate())
                while block := source.readframes(8192):
                    heard.extend(receiver.feed(np.frombuffer(block, dtype="<i2")))
            heard.extend(receiver.finish())
            received["live"] = [frame.message for frame in heard]
        scores = {}
        for mode, messages in received.items():
            if messages and [codec.encode(message) for message in messages] != [exact]:
                raise ValueError(f"{mode} emitted an altered or duplicate packet for {path.name}")
            scores[mode] = bool(messages)
        results.append({"name": job["name"], "condition": job["condition"], **scores})
    return {"version": __version__, "trials": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--reference-python", type=Path, help="Python executable with the older AWLP installed")
    parser.add_argument("--evaluate", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.evaluate:
        print(json.dumps(evaluate(json.loads(args.evaluate.read_text(encoding="utf-8")))))
        return
    if not args.audio_dir or not args.out:
        parser.error("--audio-dir and --out are required")
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    directory = args.audio_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    jobs = generate(directory, ffmpeg)
    work = directory / "voice-cases.json"
    work.write_text(json.dumps(jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = {"ffmpeg": subprocess.check_output([ffmpeg, "-version"], text=True, encoding="utf-8").splitlines()[0],
              "parameters": {"carrier": "rhythmic-meow", "input_rate": RATE, "codec_pcm_rate": OUTPUT_RATE,
                             "leading_samples": LEADING, "timing_step_at": STEP_AT,
                             "timing_step_samples": STEP_SAMPLES, "gain_grid_seconds": .25,
                             "gain_cycle": [.20, 1., .45, 1.6], "opus_application": "voip", "opus_vbr": True},
              "current": evaluate(jobs)}
    if args.reference_python:
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        report["reference"] = json.loads(subprocess.check_output(
            [str(args.reference_python), str(Path(__file__).resolve()), "--evaluate", str(work)],
            env=environment, encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
