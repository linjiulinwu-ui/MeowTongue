"""Reproducible MeowTongue round-two experiments, separate from the wire protocol."""

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "198b96a07bbdf408b16811eadf572c9dff9f001b"


def digest(data):
    return sha256(data).hexdigest()


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                    + "\n", encoding="utf8", newline="\n")


def load(path):
    return json.loads(path.read_bytes())
