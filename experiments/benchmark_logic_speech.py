"""Compare the same logical questions carried as logic or Chinese text."""
import argparse
import json
from pathlib import Path
import tempfile
import wave

from awlp.logic import Language
from awlp.logic_exchange import answer
from awlp.logic_syntax import question
from awlp.meow_compact import read_compact, write_compact
from awlp.speech import message


def measure(packet: dict, path: Path, *, symbolic: bool = True) -> dict:
    write_compact(packet, path, symbolic=symbolic)
    received = read_compact(path)
    if received != packet:
        raise ValueError("message changed over audio")
    with wave.open(str(path), "rb") as wav:
        return {"samples": wav.getnframes(), "seconds": wav.getnframes() / wav.getframerate()}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=root / "examples/logic/language_cases.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(dir=args.out.parent) as directory:
        path = Path(directory) / "sample.wav"
        for index, case in enumerate(cases, 1):
            packet = question(case["formula"], index, premises=case.get("given"))
            text = message(case["zh"])
            text["id"] = index
            request = measure(packet, path)
            reply = answer(read_compact(path), Language(case["knowledge"]))
            state = reply["fields"].get("state")
            if state != case["state"]:
                raise ValueError(f"{case['name']}: expected {case['state']}, got {state}")
            reply["id"] = index + len(cases)
            results.append({"case": case["name"], "state": state, "symbolic": request,
                            "ordinary_awlp": measure(packet, path, symbolic=False),
                            "chinese": measure(text, path),
                            "symbolic_reply": measure(reply, path),
                            "ordinary_awlp_reply": measure(reply, path, symbolic=False)})
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
