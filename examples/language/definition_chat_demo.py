"""Verify that a PCM-only peer learns and reuses a new word during a conversation."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from awlp import __version__, codec, logic, open_language
from awlp.cat_voice import _profile
from awlp.chat_compact import SHARED_PROTOCOL
from awlp.live_chat import chat_pcm
from experiments.language_progress import audit_current
from examples.language.live_chat_demo import relay_chat, verify_chat_history
from examples.language.natural_session_demo import save

WORK = ROOT / "runs/language-dev85/definition-chat"
REPORT = ROOT / "experiments/results/definition-chat-dev85.json"
CASES = {"01-15", "07-15", "08-15"}
ALIAS = "本轮登记的样本"
DERIVED = "已识别定义样本"


def worker(role: str, config: Path, report: Path) -> None:
    local = json.loads(config.read_bytes())
    start = role == "a"
    domains = local["domains"]

    def select(history: list[dict], catalog: dict) -> dict | None:
        if start and not history:
            return local["declaration"]
        if len(history) == 1 and not start:
            if history[-1]["outcome"]["state"] != "definition-checked":
                raise ValueError("the other peer's definition was not acknowledged")
            learned = catalog["definitions"][-1]["name"]
            if local.get("chain"):
                return {"act": "define", "define": [{
                    "name": DERIVED, "params": ["?slot"],
                    "body": ["exists.open", "?w", ["identifies", "?slot", "?w"], [learned, "?w"]],
                }]}
            return {"act": "ask", "ask": [learned, local["sample"]]}
        if len(history) == 2 and start:
            previous = history[-1]["act"]
            if previous["act"] == "ask":
                return {"act": "ask", "ask": previous["ask"]}
            return {"act": "ask", "ask": [previous["define"][0]["name"], ALIAS]}
        return None

    world = logic.Language({"domains": domains, "facts": local.get("facts", [])}, lexicon=open_language.lexicon())
    source = getattr(sys.stdin.buffer, "raw", sys.stdin.buffer)
    result = chat_pcm(lambda _: None, world, source, sys.stdout.buffer, starts=start,
                      profile=_profile("brief-meow"), max_turns=4, public_domains=domains,
                      shared_definitions=start, select_shared=select)
    save(report, result)


def run_world(item: tuple[dict, str, dict, bool], *, work: Path = WORK) -> tuple[str, dict]:
    case, label, trial, chain = item
    ident = case["id"]
    folder = work / ident / label
    folder.mkdir(parents=True, exist_ok=True)
    question = case["shared_question"]
    sample = question["ask"][1]
    facts = trial["facts"]
    if chain:
        facts = [*facts, {"id": "receiver-alias", "literal": ["identifies", ALIAS, sample]}]
    sources = (save(folder / "a.json", {"domains": case["domains"], "declaration": case["statement"]}),
               save(folder / "b.json", {"domains": case["domains"], "sample": sample, "facts": facts, "chain": chain}))
    reports = [folder / f"{role}-report.json" for role in ("a", "b")]
    cmd = [sys.executable, str(Path(__file__).resolve()), "--worker"]
    start = [*cmd, "a", str(sources[0]), str(reports[0])]
    peer = [*cmd, "b", str(sources[1]), str(reports[1])]
    left, right, audio = relay_chat(start, peer, reports, timeout=150, capture_folder=folder)
    for endpoint in (left, right):
        verify_chat_history(endpoint)
        if endpoint["protocol"] != SHARED_PROTOCOL:
            raise ValueError("the peers did not negotiate the shared catalog")
    history = left["history"]
    mirrored = [{**entry, "speaker": "peer" if entry["speaker"] == "self" else "self"} for entry in right["history"]]
    expected = {"act": "ask", "ask": [DERIVED, ALIAS]} if chain else question
    if (history != mirrored or left["catalog"] != right["catalog"] or len(history) != 3
            or history[0]["act"] != case["statement"] or history[2]["act"] != expected
            or history[2]["outcome"]["state"] != trial["expected"]):
        raise ValueError(f"the learned definition did not determine the receiver result: {ident} {label}")
    if not chain and history[1]["outcome"]["state"] != "unknown":
        raise ValueError("the sender had facts reserved for the other peer")
    if not chain and history[2]["outcome"]["value"] != trial["reply"]["value"]:
        raise ValueError("the receiver reported different evidence after adopting the new word")
    for direction, endpoint in (("a_to_b", left), ("b_to_a", right)):
        audio[direction]["canonical_packet_bytes"] = sum(len(codec.encode(event["message"])) for event in endpoint["wire"]
                                                         if event["direction"] == "send")
    return f"{ident}/{label}", {"id": ident, "label": label, "text": case["text"], "chain": chain,
                                  "history": history, "catalog": left["catalog"], "audio": audio, "wire": left["wire"]}


def main() -> None:
    audit = audit_current()
    cases = [row for row in audit["requalified"] if row["id"] in CASES]
    worlds = []
    for case in cases:
        for state in ("true", "false", "both", "unknown"):
            label, trial = next((name, data) for name, data in case["trials"].items() if data["expected"] == state)
            worlds.append((case, label, trial, False))
    first = next(row for row in cases if row["id"] == "01-15")
    worlds.append((first, "transitive-open-witness", first["trials"]["qualifying-loan"], True))
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run_world, worlds))
    save(REPORT, {"version": __version__, "date": date.today().isoformat(), "seed": None,
                  "model": "independent deterministic AWLP reference policies", "model_tokens": None,
                  "command": ["python", "examples/language/definition_chat_demo.py"],
                  "corpus_sha256": audit["frozen_corpus_sha256"], "sessions": results})
    print(f"Reconstructed {len(results)} PCM-only shared-definition sessions.")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        worker(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        main()
