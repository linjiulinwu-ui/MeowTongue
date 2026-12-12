"""R2 planning and preflight. No secrets are copied to an experiment directory."""
from datetime import datetime, timezone
from importlib.metadata import version
import os
from pathlib import Path
import platform
import random
import subprocess
from urllib.parse import urlsplit

from . import BASELINE, ROOT, dump, digest, load

PAIRS = ("AA","AB","BA","BB")
ARMS = ("M0","J","N")


def plan(config, out):
    # N requires an additional, separately billed interpretation for each act.
    cap = config["max_turns"] * (1+config["repairs"])
    per_cell = cap * 4
    costs = dict(pilot=24*2*per_cell, primary=240*4*per_cell,
                 probes=720, negative_probes=(24+24+3)*2,
                 counterfactual=48*4*per_cell, extra_replicates=24*2*4*per_cell,
                 integration=12*cap)
    rates = [(m or {}).get("max_micros") for m in config["models"].values()]
    core = sum(costs[k] for k in ("pilot","primary","probes","negative_probes"))
    report = dict(sessions=dict(pilot=144,primary=2880,counterfactual=576,extra_replicates=576,
                                integration=12), api_upper=costs, core_api_upper=core,
                  all_api_upper=sum(costs.values()), network_retries=0, max_parallel=1,
                  estimated_cost=None, prices=[(m or {}).get("price") for m in config["models"].values()],
                  core_upper_micros=core*max(rates) if all(rates) else None,
                  currency=config["currency"], budget_micros=config["cap_micros"],
                  pilot_power=None, extensions="deferred")
    if (out/"air/plan.json").exists():
        report["air"] = load(out/"air/plan.json")["summary"]
    return report


def blockers(cfg):
    defaults = load(ROOT/"round2_config.template.json")
    for k in set(defaults)-{"models","currency","cap_micros","max_output_tokens","max_request_bytes"}:
        if cfg[k] != defaults[k]:
            raise ValueError(f"unexpected {k}, create a separate protocol revision")
    if set(defaults) != set(cfg) or set(cfg["models"]) != {"A","B"}:
        raise ValueError("unknown protocol keys")
    reasons = []
    for key in ("cap_micros","max_request_bytes","max_output_tokens"):
        if type(cfg[key]) is not int or cfg[key] <= 0:
            reasons.append("BLOCKED_BUDGET " + key)
    if not cfg["currency"]:
        reasons.append("missing currency")
    families, models = set(), set()
    for label in ("A","B"):
        model = cfg["models"][label] or {}
        required = ("provider","family","id","snapshot","family_evidence","endpoint_sha256","price",
                    "max_micros","enforced_ceiling_evidence","context_limit")
        if set(model) - set(required) - {"usage_schema"}:
            raise ValueError("keep credentials outside the research configuration")
        if (not all(model.get(k) for k in required) or type(model.get("max_micros")) is not int
                or model["max_micros"] <= 0):
            reasons.append("unverified model or rate " + label)
            continue
        models.add(model["id"])
        families.add(model["family"].strip().casefold())
        url = os.getenv("R2_"+label+"_URL","")
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or digest(url.encode()) != model["endpoint_sha256"]
                or not os.getenv("R2_"+label+"_KEY")):
            reasons.append("missing or mismatched endpoint/credentials " + label)
    if len(families) != 2 or len(models) != 2:
        reasons.append("two verified model families required")
    return reasons


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()


def manifest(cfg,out,stage):
    if git("status","--porcelain"):
        raise ValueError("freeze a clean revision")
    files = [out/"corpus.json", *sorted((out/"evaluator_private").glob("*.json")),
             *sorted((out/"role_cards").glob("*/*.jsonl"))]
    if len(files) < 5:
        raise ValueError("prepare before freezing")
    if stage=="confirmatory":
        files += [out/"pilot"/f for f in ("preregistration.json","results.json","trials.jsonl","calls.jsonl")]
    return dict(baseline=BASELINE, commit=git("rev-parse","HEAD"), config=cfg, stage=stage,
                python=platform.python_version(), packages={m:version(m) for m in
                    ("msgspec","numpy","scipy","cryptography")},
                sha256={p.relative_to(out).as_posix():digest(p.read_bytes()) for p in files})


def freeze(cfg,out,stage):
    missing = blockers(cfg)
    if missing:
        raise ValueError("BLOCKED " + ", ".join(missing))
    root = out/stage
    if root.exists():
        raise ValueError("refusing to overwrite a study")
    if stage=="confirmatory":
        pilot = load(out/"pilot/results.json")
        if pilot.get("allocated") != 144 or not pilot.get("ready_for_freeze"):
            raise ValueError("complete pilot with accounting required")
        if load(out/"pilot/preregistration.json")["config"] != cfg:
            raise ValueError("the provider contracts must match the pilot")
    register = manifest(cfg,out,stage)
    pilot = stage=="pilot"
    cases = load(out/"evaluator_private/corpus.json")
    tasks = [[c["id"],p,a] for c in cases if (c["split"]=="pilot")==pilot
             for p in (("AB","BA") if pilot else PAIRS) for a in ARMS]
    seed = cfg["seed"] if pilot else load(out/"evaluator_private/randomization.json")["confirm_seed"]
    random.Random(seed).shuffle(tasks)
    root.mkdir()
    dump(root/"schedule.json",tasks)
    register["schedule_sha256"] = digest((root/"schedule.json").read_bytes())
    dump(root/"preregistration.json",dict(register, frozen=datetime.now(timezone.utc).isoformat()))
    sha = digest((root/"preregistration.json").read_bytes())
    (root/"hashes.sha256").write_text(sha+"  preregistration.json\n")
    return sha


def verify(cfg,out,stage,pin):
    root = out/stage
    if blockers(cfg) or digest((root/"preregistration.json").read_bytes()) != pin:
        raise ValueError("configuration blocked or invalid external freeze digest")
    frozen = load(root/"preregistration.json")
    frozen.pop("frozen")
    if frozen.pop("schedule_sha256") != digest((root/"schedule.json").read_bytes()) or frozen != manifest(cfg,out,stage):
        raise ValueError("study drift")
    return load(root/"schedule.json")
