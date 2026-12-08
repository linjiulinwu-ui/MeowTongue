"""Keep airspeed and ground speed distinct in a compound cat-call question."""

from datetime import date
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, action_lexicon, noun_lexicon
from examples.language.compound_logic_demo import encode
from examples.language.open_witness_demo import save
from examples.language.qualified_exchange_demo import receive

WORK = ROOT / "runs/language-dev95"
RESULT = ROOT / "experiments/results/measurement-composition-dev95.json"


def main() -> None:
    nouns = noun_lexicon.Nouns.from_json(json.loads((WORK / "cat-nouns.json").read_bytes()))
    actions = action_lexicon.Actions.from_json(json.loads((WORK / "cat-actions.json").read_bytes()))
    air = nouns.lookup("空速").sense
    ground = nouns.lookup("地速").sense
    fine = actions.lookup("作细幅调整").sense
    reading_a, reading_b, action = "同一次记录甲", "同一次记录乙", "模拟仪表本次微调"
    air_type, ground_type = ["instance_of", reading_a, air], ["instance_of", reading_b, ground]
    measured = [["measured", reading_a, "速度", 120, "公里每时"], ["measured", reading_b, "速度", 100, "公里每时"]]
    action_type, actual = ["instance_of", action, fine], ["happens", action]
    basis = [["has_step", "本次模拟校验方案", action], ["derived_from", "本次模拟校验方案", reading_a]]
    clause = [air_type, ground_type, *measured, action_type, actual, *basis]
    question = {"act": "ask", "ask": ["and", *clause]}
    worlds = {
        "matching-measurements-and-action": (clause, "true"),
        "swapped-reference-frames": ([["instance_of", reading_a, ground], ["instance_of", reading_b, air], *clause[2:]], "unknown"),
        "only-scheduled": ([*clause[:5], ["scheduled_for", action, 100], *basis], "unknown"),
        "other-reading-supports-adjustment": ([*clause[:-1], ["derived_from", "本次模拟校验方案", reading_b]], "unknown"),
        "airspeed-measurement-refuted": ([air_type, ground_type, ["not", measured[0]], *clause[3:]], "false"),
        "airspeed-measurement-disputed": ([*clause, ["not", measured[0]]], "both"),
    }
    folder = WORK / "measurement-composition"
    folder.mkdir(parents=True, exist_ok=True)
    body, audio = folder / "question.json", folder / "question.wav"
    save(body, question)
    recorded = encode(body, audio, 9510, None)
    trials = {}
    for name, (literals, expected) in worlds.items():
        facts = [{"id": f"record:{index}", "literal": literal} for index, literal in enumerate(literals, 1)]
        reply = receive(audio, name, facts, expected, work=folder)
        if reply["decoded"]["fields"]["context"] != recorded["decoded"]["id"]:
            raise ValueError("the response was linked to a different question")
        trials[name] = {"expected": expected, "receiver_facts": facts, "reply": reply}
    save(RESULT, {"version": __version__, "date": date.today().isoformat(), "seed": None, "model_tokens": None,
                  "model": "independent local AWLP reference receiver", "command": ["python", "examples/language/measurement_composition_demo.py"],
                  "words": {"空速": air, "地速": ground, "作细幅调整": fine}, "question": recorded, "trials": trials})
    print(f"Decoded one scoped measurement question and {len(trials)} evidence replies.")


if __name__ == "__main__":
    main()
