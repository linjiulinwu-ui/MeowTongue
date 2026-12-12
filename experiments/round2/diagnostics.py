"""Preselected receiver-only negative controls, separate from the task and token endpoints."""
import json
from . import analysis, corpus, dump, load
from .representations import compact
from .telemetry import InvalidCall, BudgetExceeded


def controls(out, cases, rows, factory):
    schedule = load(out/"evaluator_private/randomization.json")["controls"]
    root = out/"confirmatory"/"negative"
    root.mkdir(exist_ok=True)
    sent = {(r["cluster"],r["pair"]):r for r in rows if r["arm"]=="M0"}
    result = []
    for item in schedule:
        case = cases[item["cluster"]]
        for pair in ("AB","BA"):
            original = sent[case["id"],pair]
            donor = sent[item["mismatch"],pair]
            for condition in (["no_communication","mismatch"]+(["flatten"] if item["flatten"] else [])):
                path = root/f"{case['id']}-{pair}-{condition}.json"
                if path.exists():
                    entry = load(path)
                    if entry.get("pending"):
                        raise ValueError("interrupted control")
                    result.append(entry)
                    continue
                def messages(row):
                    turns = row["history"]
                    scheduled = 3+len(case["roles"]["start"]["exchange"])
                    if len(turns)<scheduled:
                        return None
                    return [t["act"] for t in turns[:scheduled] if t["speaker"]=="self"]
                data = messages(donor if condition=="mismatch" else original)
                if condition=="no_communication":
                    data = []
                if condition=="flatten" and data:
                    try:
                        data[0] = corpus.control_input(case,"flatten",data[0])
                    except (KeyError,TypeError,ValueError,IndexError):
                        data = None
                entry = dict(cluster=case["id"],pair=pair,condition=condition,normal=original["passed"],
                             state_hit=False,clarified=False,call_ids=[])
                if data is not None:
                    with path.open("x") as stream:
                        json.dump({"pending":True},stream)
                    calls = []
                    ask = factory(case,pair,calls)
                    try:
                        text = ask(1,"Evaluate the sender's query against local evidence. Reply with just one "
                                   "label: true, false, unknown, both or clarify for missing/ambiguous input.",
                                   dict(card=corpus.card(case,"answer"),messages=data),purpose="negative")
                    except (InvalidCall,BudgetExceeded):
                        raise
                    except (OSError,ValueError):
                        text = None
                    entry.update(response=text,state_hit=text==case["gold"]["expected"],
                                 clarified=text=="clarify",call_ids=[c["call_id"] for c in calls])
                dump(path,entry)
                result.append(entry)
    return {f"{pair}/{condition}":dict(assigned=len(group),state_hits=sum(r["state_hit"] for r in group),
            clarification=sum(r["clarified"] for r in group),called=sum(bool(r["call_ids"]) for r in group))
            for pair in ("AB","BA") for condition in ("no_communication","mismatch","flatten")
            if (group:=[r for r in result if r["pair"]==pair and r["condition"]==condition])}


def codebook_windows(rows,calls):
    """Compare equal prefixes of the same pilot clusters. Retain every system and catalog charge."""
    by_id = {c["call_id"]:c for c in calls}
    windows = []
    for pair in ("AB","BA"):
        for arm in ("M0","J","N"):
            data = sorted([r for r in rows if r["pair"]==pair and r["arm"]==arm],key=lambda r:r["cluster"])
            for block in range(0,len(data)-7,8):
                for length in (1,2,4,8):
                    sample = data[block:block+length]
                    events = [by_id[key] for row in sample for key in row["call_ids"] if by_id[key]["purpose"]!="probe"]
                    counts = [c["cached_tokens"] for c in events]
                    windows.append(dict(pair=pair,arm=arm,block=block//8,length=length,
                                        clusters=[r["cluster"] for r in sample],requests=len(events),
                                        cached_input=sum(counts) if None not in counts else None,
                                        tokens=analysis.invoices(events),successes=sum(r["passed"] for r in sample)))
    return windows

def reference_windows(seed=20261212):
    """Unbilled, stateless request-body traffic with an accumulating shared catalog."""
    from awlp.chat_definitions import Definitions
    from .representations import request
    from . import digest
    cases = corpus.pilot(seed)
    # Group by public domains so no definition silently changes its variable range.
    cases = [c for c in cases if not c["domains"]]
    rows = []
    for block in range(len(cases)//8):
        shared = Definitions()
        history = []
        measured = []
        for case in cases[8*block:8*block+8]:
            trace = corpus.trajectory(case)
            shared.confirm(trace[0]["act"])
            before = history + trace[:-2]
            local_view = [dict(t,speaker="peer" if t["speaker"]=="self" else "self") for t in before]
            body = request(case,trace[-2]["act"],local_view,shared)
            system,user = json.loads(body)["messages"]
            visible = json.loads(user["content"])
            measured.append(dict(request_sha256=digest(body),http_body_bytes=len(body),
                                 cluster=case["id"],history_items=len(visible["history"]),
                                 system_utf8=len(system["content"].encode()),
                                 catalog_utf8=len(compact(visible["catalog"]).encode())))
            history = (history + trace)[-8:]
            if len(measured) in (1,2,4,8):
                rows.append(dict(block=block,task_count=len(measured),requests=list(measured),
                                 http_body_bytes=sum(m["http_body_bytes"] for m in measured),
                                 catalog_utf8=sum(m["catalog_utf8"] for m in measured),
                                 model_tokens=None,cached_tokens=None))
    return dict(label="reference: one pre-answer receiver request per task, no provider",windows=rows)

def pilot_projection(rows, root, seed=623012):
    """Pilot-only empirical design simulation, not confirmatory observations."""
    import numpy as np
    from scipy.stats import beta
    results = {}
    for pair in ("AB","BA"):
        groups = {arm:{r["cluster"]:r for r in rows if r["pair"]==pair and r["arm"]==arm}
                  for arm in ("M0","J")}
        ids = sorted(groups["M0"])
        if (len(ids)!=24 or set(ids)!=set(groups["J"])
                or any(r["tokens"] is None for g in groups.values() for r in g.values())):
            results[pair] = None
            continue
        n = 240
        draws = np.random.default_rng(seed).integers(24,size=(10000,n),dtype=np.int32)
        np.savez_compressed(root/(pair+"-planning.npz"),clusters=ids,indices=draws,seed=seed)
        x,y = [np.array([r[i]["passed"] for i in ids],int) for r in groups.values()]
        tx,ty = [np.array([r[i]["tokens"] for i in ids],float) for r in groups.values()]
        k = x[draws].sum(axis=1)
        counts = np.bincount(k,minlength=n+1)
        accuracy_power = sum(int(v) for i,v in enumerate(counts) if v and
                             analysis.accuracy(i,n,n)["verdict"]=="PASS")/len(k)
        diff = (x-y)[draws]
        gain,loss = (diff>0).sum(axis=1),(diff<0).sum(axis=1)
        lo = np.r_[0.,beta.ppf(.0125,np.arange(1,n+1),np.arange(n,0,-1))]
        lower = lo[gain]-(1-lo[n-loss])
        token_total = (tx+ty)[draws].sum(axis=1)
        results[pair] = dict(assumption="sample observed pilot pairs with replacement",
                             pilot_discordance=float(np.mean(x!=y)),target_clusters=n,
                             h1_pass_frequency=accuracy_power,
                             noninferiority_pass_frequency=float(np.mean(lower>-.05)),
                             combined_token_quantiles=np.quantile(token_total,[.025,.5,.975]).tolist())
    return results


def breakdown(rows,calls):
    import numpy as np
    from collections import Counter
    table = {}
    for pair,arm in sorted({(t["pair"],t["arm"]) for t in rows}):
        group = [t for t in rows if (t["pair"],t["arm"])==(pair,arm)]
        metrics = [t["grading"] for t in group if "grading" in t]
        flags = [m["diagnostics"] for m in metrics]
        tp = sum(f["clarification_asked"] and f["clarification_required"] for f in flags)
        asked = sum(f["clarification_asked"] for f in flags)
        required = sum(f["clarification_required"] for f in flags)
        bill = [c for c in calls if (c["pair"],c["arm"])==(pair,arm) and c["purpose"]!="probe"]
        times = [c["elapsed_seconds"] for c in bill]
        table[pair+"/"+arm] = dict(
            graded=len(metrics),assigned=len(group),failure=Counter(t.get("failure","success") for t in group),
            confusion=Counter(str(m["expected"])+"/"+str(m["observed"]) for m in metrics),
            checks_passed=Counter(key for m in metrics for key,passed in m["checks"].items() if passed),
            clarification_precision=tp/asked if asked else None,clarification_recall=tp/required if required else None,
            overclarifications=asked-tp,call_seconds_p50_p95=np.quantile(times,[.5,.95]).tolist() if times else None,
            endpoint_tokens={role:analysis.invoices([c for c in bill if c["role"]==role]) for role in ("start","answer")})
    return table
