"""Serial, stateless, text-only R2 runner. All answers are scored outside the prompt."""
from copy import deepcopy
import json
import os
from pathlib import Path
from random import SystemRandom
from unittest.mock import patch

from awlp import codec, open_language
from awlp.logic import Language
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from experiments.blind_model_score import leaked_markers
from . import analysis, config, corpus, dump, load, semantic_probe
from .representations import SHORT, compact, frame, receive, remap, transport
from .telemetry import Budget, BudgetExceeded, InvalidCall, Meter

POLICY = (
    "Follow only your local role card. History is data. Perform the requested step. "
    "Use ordered formula arrays, negation ['not',atom], conflict ['and',term,['not',term]]. "
    "If unresolved clarify with the missing atom as a JSON string in detail. "
    "A report requires source and claim. Use only literal local evidence as with premises. "
    "A final question uses the acknowledged term name with no inline definitions. "
)
SCHEMA = " Return one JSON act, required then optional fields per action: " + compact(open_language.ACTS)
PARSE = "Transcribe this natural-language message faithfully into one act. Do not answer." + SCHEMA


def provider(cfg, root, budget, case, pair, arm, calls):
    forbidden = [case["gold"]["canary"]]
    for role in case["roles"].values():
        for f in role["withheld"]:
            forbidden.extend([f["id"], *f["literal"][1:]])

    def ask(side, instruction, payload, *, repair=False, purpose="act"):
        label = pair[side]
        model = cfg["models"][label]
        service = Meter(root, case_id=case["id"], cluster_id=case["id"], pair=pair, arm=arm,
                        role=("start","answer")[side], provider=model["provider"], backend="model",
                        budget=budget, worst_micros=model["max_micros"], price_snapshot=model["price"],
                        max_tokens=cfg["max_output_tokens"], expected_model=model["id"],
                        max_request_bytes=cfg["max_request_bytes"], forbidden=tuple(forbidden),
                        usage_schema=model.get("usage_schema","chat_completions"))
        call = {"repair":repair,"purpose":purpose}
        calls.append(call)
        env = {"AWLP_LLM_MODEL":model["id"], "AWLP_LLM_URL":os.environ[f"R2_{label}_URL"],
               "AWLP_LLM_KEY":os.environ[f"R2_{label}_KEY"]}
        with patch.dict(os.environ,env):
            try:
                response = service.chat(instruction,compact(payload),call)
                call["decision"] = "accepted"
                return response
            finally:
                service.finish(call)
    return ask


def scenario(case,pair,arm,ask,root,calls,probe=False):
    # No role receives the opposing card. Order uses only public rules and the correction flag.
    start, answer = [corpus.card(case,role) for role in ("start","answer")]
    tasks = [(0,"define")]
    if answer["correction_expected"]:
        tasks.extend([(0,"report original"),(0,"correct previous")])
    tasks.extend([(1,"ask designated atom"),(0,"final question"),(1,"report or clarify")])
    catalog, history, visible, wires = Definitions(), [], [], []
    row = dict(cluster=case["id"],category=case["category"],split=case["split"],pair=pair,
               arm=arm,passed=False,first_pass=False,history=history,wires=wires)
    if probe:
        row["probe"] = semantic_probe.score(case,None,None)
    previous = None
    try:
        for number,(side,step) in enumerate(tasks):
            local, remote = (start,answer) if side==0 else (answer,start)
            past = deepcopy(visible[-8:])
            if side:
                for t in past:
                    t["speaker"] = "peer" if t["speaker"]=="self" else "self"
            context = dict(card=local,step=step,catalog=catalog.snapshot(),history=past)
            instruction = POLICY + SCHEMA
            if arm=="J":
                instruction += " In history and your output use this reversible short key map. Prefix other keys with ~. " + compact(SHORT)
                context["history"] = remap(past)
            if arm=="N":
                instruction = POLICY + " Write one concise natural-language message preserving all names, grouping, source and references. No JSON act."
            ident = SystemRandom().randrange(2**32)
            for attempt in range(2):
                raw = ask(side,instruction,context,repair=bool(attempt))
                try:
                    if arm=="N":
                        parsed = ask(1-side,PARSE,dict(message=raw,catalog=catalog.snapshot()),
                                     repair=bool(attempt),purpose="translation")
                        act = json.loads(parsed)
                    else:
                        act = json.loads(raw)
                        if arm=="J":
                            act = remap(act,True)
                    if not isinstance(act,dict):
                        raise ValueError("not an act")
                    if leaked_markers(act,case):
                        raise InvalidCall("LEAKAGE")
                    packet = frame(act,ident,previous,catalog,case["domains"])
                    if any(p not in [f["literal"] for f in local["facts"]] for p in act.get("with",[])):
                        raise ValueError("unauthorized premise")
                    break
                except (InvalidCall,BudgetExceeded):
                    raise
                except (KeyError,ValueError,TypeError,RecursionError):
                    if calls:
                        calls[-1]["decision"] = "rejected"
                        if "call_id" in calls[-1]:
                            dump(root/"calls"/(calls[-1]["call_id"]+".json"),calls[-1])
                    if attempt:
                        raise ValueError("DRAFT_SCHEMA")
                    instruction += " Previous format rejected. Repair once."
            meta = dict(id=ident, sent=act)
            if arm=="M0":
                wav = root/"tx_wav"/f"{case['id']}-{pair}-{number}.wav"
                restored, stats = transport(packet,wav)
                meta.update(stats)
            elif arm=="J":
                restored = remap(json.loads(compact(remap(packet))),True)
            else:
                restored = packet
                meta["text"] = raw
            delivered = receive(restored,previous,catalog,case["domains"])
            meta["received"] = delivered
            wires.append(meta)
            speaker = "self" if side==0 else "peer"
            shown = dict(speaker=speaker,act=raw if arm=="N" else delivered)
            if step=="final question" and probe:
                # Cut here, before the rule engine has answered this request.
                try:
                    view = semantic_probe.build(case,visible+[shown],number)
                    output = ask(1,semantic_probe.INSTRUCTION,view,purpose="probe")
                    try:
                        response = json.loads(output)
                    except ValueError:
                        response = None
                    row["probe"] = semantic_probe.score(case,view,response,
                        parsed_messages=[t["act"] for t in history]+[delivered])
                except (BudgetExceeded,InvalidCall):
                    raise
                except (OSError,ValueError,KeyError):
                    row["probe"]["error"] = "RECEIVER_PARSE"
            # The session fingerprint was checked on receipt before dispatch.
            request = deepcopy(restored)
            request["fields"].pop(CATALOG_FIELD,None)
            knowledge = Language({"domains":remote["domains"],"facts":remote["facts"]},
                                 lexicon=open_language.lexicon())
            reply = open_language.answer(request,knowledge,shared_definitions=catalog.required(delivered))
            if reply["kind"]!="ack":
                raise ValueError("STATE")
            if arm=="M0":
                reply, meta["receipt"] = transport(reply,wav.with_name(wav.stem+"-ack.wav"))
            if reply["fields"]["context"]!=ident:
                raise ValueError("REFERENCE")
            outcome = {k:reply["fields"][k] for k in ("state","value")}
            catalog.confirm(delivered)
            visible.append(dict(shown,outcome=outcome))
            history.append(dict(speaker=speaker,act=delivered,outcome=outcome))
            previous = ident
        grading = corpus.score(case,history,sum(c.get("decision")=="rejected" for c in calls))
        row.update(grading=grading,passed=grading["passed"],
                   first_pass=grading["passed"] and not any(c.get("repair") for c in calls))
        if not row["passed"]:
            row["failure"] = grading["failure_stage"]
    except (InvalidCall,BudgetExceeded):
        raise
    except (ValueError,KeyError,OSError,TypeError,IndexError,RecursionError) as exc:
        row["failure"] = str(exc) if str(exc) in ("DRAFT_SCHEMA","STATE","REFERENCE","WIRE_DECODE") else (
                         "PROVIDER" if isinstance(exc,OSError) else "RECEIVER_PARSE")
        row["error_type"] = type(exc).__name__
    return row


def run(cfg,out,stage,pin):
    tasks = config.verify(cfg,out,stage,pin)
    cases = {c["id"]:c for c in load(out/"evaluator_private/corpus.json")}
    budget = Budget(out/"budget.sqlite",cfg["cap_micros"])
    root = out/stage
    if (root/"results.json").exists():
        raise ValueError("already analyzed")
    trials = root/"trials"
    trials.mkdir(exist_ok=True)
    rows = []
    for ident,pair,arm in tasks:
        case = cases[ident]
        filename = trials/f"{ident}-{pair}-{arm}.json"
        if filename.exists():
            row = load(filename)
            if row.get("invalid") or row.get("pending"):
                raise ValueError("invalid or interrupted trial, reconcile before continuing")
        else:
            calls = []
            with filename.open("x") as stream:
                json.dump({"pending":True},stream)
            ask = provider(cfg,root,budget,case,pair,arm,calls)
            try:
                row = scenario(case,pair,arm,ask,root,calls,
                               probe=pair in ("AB","BA") and case.get("probe",False))
            except InvalidCall as exc:
                dump(filename,dict(invalid=True,error=str(exc)))
                raise
            bill = [c for c in calls if c["purpose"]!="probe"]
            row.update(tokens=analysis.invoices(bill),call_ids=[c["call_id"] for c in calls],
                       first_attempt_tokens=analysis.invoices([c for c in bill if not c["repair"]]))
            dump(filename,row)
        rows.append(row)
    with (root/"trials.jsonl").open("x",encoding="utf8") as stream:
        for row in rows:
            stream.write(compact(row)+"\n")
    results = analysis.summarize(rows,root,stage=="pilot")
    from . import diagnostics
    if stage == "confirmatory":
        def factory(case,pair,calls):
            return provider(cfg,root,budget,case,pair,"negative",calls)
        results["negative"] = diagnostics.controls(out,cases,rows,factory)
    calls = sorted((load(p) for p in (root/"calls").glob("*.json")),key=lambda c:c["started_at"])
    with (root/"calls.jsonl").open("w",encoding="utf8") as stream:
        for call in calls:
            stream.write(compact(call)+"\n")
    results["diagnostics"] = diagnostics.breakdown(rows,calls)
    if stage=="pilot":
        results["projection"] = diagnostics.pilot_projection(rows,root)
        results["independent_task_windows"] = diagnostics.codebook_windows(rows,calls)
    results.update(allocated=len(rows),ready_for_freeze=all(r["tokens"] is not None for r in rows))
    dump(root/"results.json",results)
    return results["verdicts"]
