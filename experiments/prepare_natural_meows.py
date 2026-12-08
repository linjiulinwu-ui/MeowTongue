"""Rebuild the additional natural-speed calls from the archived source audio."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from prepare_meow_assets import RATE, denoise, read_recording, save_clip

SOURCES = (
    ("impatient-cat.ogg", "5591a74b3dd34e1444ea1786718de2f6acc580b1e816f028c3bc6165560b2fcc",
     (125, 6300), ((3.55, 4.43), (5.60, 6.15)), ((4, 4.615, 5.555), (5, 6.185, 7.205))),
    ("female-cat.ogg", "2bd3c189bcd8f668fb5a32a97dc6f222882be06ca3a8a9e03b5a895844aa088a",
     (215, 5900), ((1.08, 1.26), (1.45, 1.72)), ((6, 0., .993),)),
    ("young-cat.ogg", "dfe040906e879e92ea0521717a304786e0694a47b436c8faf7e773aa46b5bbf2",
     (400, 5900), ((.86, 1.14),), ((7, .095, .81),)),
)


def prepare(source: Path, destination: Path) -> list[dict]:
    destination.mkdir(parents=True, exist_ok=True)
    results = []
    for name, digest, edges, quiet, clips in SOURCES:
        path = source / name
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"unexpected SHA-256 for {name}")
        pcm = read_recording(path)
        cleaned = denoise(pcm, quiet, edges=edges, order=3)
        start, end = quiet[-1]
        interval = slice(round(start * RATE), round(end * RATE))
        noise_change = 20 * np.log10(np.linalg.norm(cleaned[interval]) / np.linalg.norm(pcm[interval]))
        results.append({"source": name, "source_sha256": digest, "band_hz": edges,
                        "measurement_seconds": [start, end], "noise_rms_change_db": round(float(noise_change), 2),
                        "clips": [{**save_clip(cleaned, left, right, destination / f"meow-{index}.wav"),
                                   "source_seconds": [left, right]} for index, left, right in clips]})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).parent / "assets")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.out), indent=2))


if __name__ == "__main__":
    main()
