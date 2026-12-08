"""Use new noun and action senses together in an original-speed cat-call exchange."""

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

WORK = ROOT / "runs/language-dev92"
RESULT = ROOT / "experiments/results/lexical-composition-dev92.json"


def main() -> None:
    nouns = noun_lexicon.Nouns.from_json(json.loads((WORK / "cat-nouns.json").read_bytes()))
    actions = action_lexicon.Actions.from_json(json.loads((WORK / "cat-actions.json").read_bytes()))
    labels = ("溶剂", "溶质", "洗去杂物")
    solvent, solute = (nouns.lookup(label).sense for label in labels[:2])
    wash = actions.lookup(labels[2]).sense
    fluid, dissolved, operation, cup = "清洗液的液态介质", "清洗液中的已溶成分", "本次清洗操作", "所指实验杯"
    medium_fact = ["instance_of", fluid, solvent]
    dissolved_fact = ["instance_of", dissolved, solute]
    action_fact = ["instance_of", operation, wash]
    actual = ["happens", operation]
    uses = [["agent_of", "清洁端", operation], ["patient_of", cup, operation],
            ["instrument_of", "本次使用的清洗液", operation], ["contains", "本次使用的清洗液", fluid],
            ["contains", "本次使用的清洗液", dissolved]]
    proposition = [medium_fact, dissolved_fact, action_fact, actual, *uses]
    question = {"act": "ask", "ask": ["and", *proposition]}
    worlds = {
        "supported": (proposition, "true"),
        "solvent-and-solute-reversed": ([["instance_of", fluid, solute], ["instance_of", dissolved, solvent],
                                         *proposition[2:]], "unknown"),
        "only-a-plan": ([*proposition[:3], ["scheduled_for", operation, 10], *uses], "unknown"),
        "wrong-cup": ([*proposition[:4], uses[0], ["patient_of", "另一只杯子", operation], *uses[2:]], "unknown"),
        "action-refuted": ([*proposition[:2], ["not", action_fact], *proposition[3:]], "false"),
        "action-disputed": ([*proposition, ["not", action_fact]], "both"),
    }
    folder = WORK / "lexical-composition"
    folder.mkdir(parents=True, exist_ok=True)
    body, audio = folder / "question.json", folder / "question.wav"
    save(body, question)
    heard = encode(body, audio, 9210, None)
    trials = {}
    for name, (literals, expected) in worlds.items():
        facts = [{"id": f"proof:{index}", "literal": item} for index, item in enumerate(literals, 1)]
        response = receive(audio, name, facts, expected, work=folder)
        if response["decoded"]["fields"]["context"] != heard["decoded"]["id"]:
            raise ValueError("the reply does not refer to the received question")
        trials[name] = {"expected": expected, "receiver_facts": facts, "reply": response}
    save(RESULT, {"version": __version__, "date": date.today().isoformat(), "seed": None, "model_tokens": None,
                  "model": "independent local AWLP reference receiver", "command": ["python", "examples/language/lexical_composition_demo.py"],
                  "words": dict(zip(labels, (solvent, solute, wash), strict=True)), "question": heard, "trials": trials})
    print(f"Decoded one compound question and {len(trials)} evidence replies.")


if __name__ == "__main__":
    main()
