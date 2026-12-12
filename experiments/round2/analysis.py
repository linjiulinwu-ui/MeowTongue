"""Estimate only on assigned, paired primary clusters. Never turn missing invoices into zeros."""
from collections import defaultdict
import math
from statistics import NormalDist
import numpy as np


def wilson(k, n):
    if not n:
        return None
    if not 0 <= k <= n:
        raise ValueError("bad counts")
    z = NormalDist().inv_cdf(.975)
    p = k/n
    c = p + z*z/(2*n)
    d = z*math.sqrt((p*(1-p)+z*z/(4*n))/n)
    return [max(0., (c-d)/(1+z*z/n)), min(1., (c+d)/(1+z*z/n))]


def accuracy(k, n, required):
    ci = wilson(k, n)
    verdict = "INCONCLUSIVE"
    if n == required:
        if k/n >= .9 and ci[0] >= .85:
            verdict = "PASS"
        elif ci[1] < .9:
            verdict = "FAIL"
    return dict(successes=k, assigned=n, required=required, interval=ci, verdict=verdict)


def paired_quality(x, y):
    """Bonferroni exact intervals on two discordant cells give conservative joint 95%."""
    from scipy.stats import beta
    n = len(x)
    if len(y) != n or not n:
        raise ValueError("incomplete pairing")
    def exact(k):
        return (float(beta.ppf(.0125, k, n-k+1)) if k else 0.,
                float(beta.ppf(.9875, k+1, n-k)) if k < n else 1.)
    a = exact(sum(bool(u) and not v for u,v in zip(x,y)))
    b = exact(sum(bool(v) and not u for u,v in zip(x,y)))
    return [a[0]-b[1], a[1]-b[0]]


def invoices(calls):
    if not calls or any(c.get("billing_unknown") or not c.get("usage_complete")
                        or c.get("backend") != "model" for c in calls):
        return None
    return sum(c["input_tokens"] + c["output_tokens"] for c in calls)


def cost(rows):
    k = sum(r["passed"] for r in rows)
    tokens = [r["tokens"] for r in rows]
    if not rows or None in tokens:
        return dict(complete=False, tokens_per_success=None)
    return dict(complete=True, total=sum(tokens), mean=float(np.mean(tokens)),
                median=float(np.median(tokens)), p90=float(np.quantile(tokens, .9)),
                tokens_per_success=sum(tokens)/k if k else None)


def paired(left, right, path, seed=623012, required=240):
    """Call separately per fixed direction. Undefined resamples invalidate the ratio CI."""
    def index(rows):
        mapping = {r["cluster"]: r for r in rows}
        if len(mapping) != len(rows):
            raise ValueError("duplicate cluster, filter world and replicate first")
        return mapping
    a, b = index(left), index(right)
    result = dict(verdict="INCONCLUSIVE", M0=cost(left), J=cost(right), savings_interval=None)
    if not a or a.keys() != b.keys():
        return result
    ids = sorted(a)
    x, y = [[int(group[i]["passed"]) for i in ids] for group in [a,b]]
    low, high = result["quality_interval"] = paired_quality(x, y)
    if not all(result[arm]["tokens_per_success"] for arm in ("M0","J")):
        return result
    rng = np.random.default_rng(seed)
    indices = rng.integers(len(ids), size=(10000,len(ids)), dtype=np.int32)
    np.savez_compressed(path, indices=indices, clusters=ids, seed=seed)
    def sums(values):
        return np.asarray(values, dtype=float)[indices].sum(axis=1)
    cx, cy = [sums([group[i]["tokens"] for i in ids]) for group in [a,b]]
    sx, sy = sums(x), sums(y)
    invalid = int(((sx == 0) | (sy == 0) | (cy == 0)).sum())
    result.update(undefined_resamples=invalid, savings=1-result["M0"]["tokens_per_success"]/result["J"]["tokens_per_success"])
    if invalid:
        return result
    lo, hi = result["savings_interval"] = np.quantile(1-cx*sy/(cy*sx), [.025,.975]).tolist()
    if len(ids) == required:
        if high <= -.05 or hi < .2:
            result["verdict"] = "FAIL"
        elif low > -.05 and lo >= .2 and hi > lo:
            result["verdict"] = "PASS"
    return result


def summarize(rows, out, pilot=False):
    groups = defaultdict(list)
    for r in rows:
        groups[r["pair"],r["arm"]].append(r)
    results = {}
    for (pair,arm), group in groups.items():
        n = len(group)
        details = dict(cost=cost(group), quality=accuracy(sum(t["passed"] for t in group), n, 240),
                       first_pass=sum(t["first_pass"] for t in group))
        for field in ("category", "split"):
            details[field] = {}
            for name in sorted({t[field] for t in group}):
                subset = [t for t in group if t[field] == name]
                k = sum(t["passed"] for t in subset)
                details[field][name] = dict(successes=k, assigned=len(subset), interval=wilson(k,len(subset)))
        probes = [t["probe"] for t in group if "probe" in t]
        if probes:
            details["probe"] = accuracy(sum(p["end_to_end"] for p in probes),len(probes),120)
            details["faithful"] = dict(correct=sum(bool(p["faithful"]) for p in probes),
                                       parseable=sum(p["parseable"] for p in probes))
        results.setdefault(pair,{})[arm] = details
    for pair in ("AB","BA"):
        if pair in results:
            results[pair]["efficiency"] = paired(groups[pair,"M0"],groups[pair,"J"],out/(pair+".npz"))
    ledger = {}
    for name,route in (("H1",["M0","quality"]),("H2",["M0","probe"]),("H3",["efficiency"])):
        verdicts = []
        for pair in ("AB","BA"):
            group = results.get(pair,{})
            for key in route:
                group = group.get(key,{})
            verdicts.append(group.get("verdict","INCONCLUSIVE"))
        verdict = "PASS" if set(verdicts)=={"PASS"} else "FAIL" if "FAIL" in verdicts else "INCONCLUSIVE"
        if any(t.get("invalid") for t in rows):
            verdict = "INVALID"
        ledger[name] = "NOT_TESTED" if pilot else verdict
    return dict(groups=results, verdicts=ledger)
