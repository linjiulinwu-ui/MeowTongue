"""MeowTongue R2. Run from a source checkout. No paid calls without a pinned freeze."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys

from . import ROOT, config, corpus, dump, load


def main():
    parser = argparse.ArgumentParser(prog="python -m experiments.round2",description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    for action,help_text in (
        ("audit","verify historical evidence and inspect published audio"),
        ("prepare","create new local role cards and evaluator-only corpus"),
        ("run","offline replay, pinned model stage, or physical preflight"),
        ("plan","estimate calls and read measured TX durations without API access"),
        ("freeze","pin a clean, configured pilot or post-pilot confirmation"),
        ("analyze","recount development endpoints from recorded frames"),
        ("report","render development report and acoustic figures")):
        p = commands.add_parser(action,help=help_text)
        p.add_argument("--run",type=Path,default=Path("runs/round2/dev"))
        p.add_argument("--config",type=Path,default=ROOT/"round2_config.template.json")
        if action=="audit":
            p.add_argument("--sdk",action="store_true",help="also run Chromium, Node and emotion checks")
        if action=="freeze":
            p.add_argument("--stage",choices=["pilot","confirmatory"],default="confirmatory")
        if action=="run":
            p.add_argument("--stage",choices=["offline","pilot","confirmatory","acoustic"],required=True)
            p.add_argument("--backend",choices=["model","substitute"])
            p.add_argument("--sha256",help="trusted digest printed by freeze")
            p.add_argument("--resume",action="store_true",help="only unstarted trials in a pinned model stage")
    args = parser.parse_args()
    cfg = load(args.config)
    out = args.run
    out.mkdir(exist_ok=True,parents=True)
    if args.action=="audit":
        from . import spectrum
        for command in (["experiments/verify_meowtongue_evidence.py"],
                        ["-X","utf8","experiments/replay_ai_cat_exchange.py","--out",str(out/"baseline-replay")]):
            subprocess.run([sys.executable,*command],check=True)
        result = spectrum.scan(out)
        spectrum.plot(out)
        if args.sdk:
            spectrum.audit_sdk(out)
        return {"wav_files":len(result["files"])}
    if args.action=="prepare":
        if any((out/f).exists() for f in ("evaluator_private","role_cards","corpus.json","pilot","confirmatory")):
            parser.error("use a fresh directory, never replace an evaluator split")
        data = corpus.prepare(out,cfg["seed"],secrets.randbits(128))
        dump(out/"corpus.json",data)
        return data
    if args.action=="plan":
        result = config.plan(cfg,out)
        result["blocked_by"] = config.blockers(cfg)
        dump(out/"plan.json",result)
        return result
    if args.action=="freeze":
        return {"sha256":config.freeze(cfg,out,args.stage)}
    if args.action=="run":
        if args.stage=="acoustic":
            if (out/"air/score.json").exists():
                result = load(out/"air/score.json")
                return {k:result[k] for k in ("execution_status","verdict","plan_sha256")}
            return {"execution_status":"BLOCKED","verdict":"NOT_TESTED",
                    "instructions":"docs/round2/HARDWARE_HANDOFF.zh-CN.md"}
        if args.stage=="offline":
            from . import representations, acoustic
            if args.backend!="substitute" or args.resume:
                parser.error("offline requires --backend substitute and a fresh run")
            if any((out/name).exists() for name in ("null","digital","air","blind-raw")):
                parser.error("use a fresh offline output directory")
            representations.run(out,cfg["seed"])
            subprocess.run([sys.executable,"experiments/run_blind_models.py","--backend","substitute",
                            "--n","2","--seed",str(cfg["seed"]),"--jobs","1","--out",str(out/"blind.json"),
                            "--capture-dir",str(out/"blind-raw")],check=True)
            return acoustic.run(out)
        if args.backend=="substitute":
            parser.error("substitutes cannot enter a real study")
        reasons = config.blockers(cfg)
        if reasons:
            return {"execution_status":"BLOCKED","verdict":"NOT_TESTED","reasons":reasons}
        if not args.sha256 or args.backend!="model":
            parser.error("requires --backend model and --sha256 from freeze")
        if (out/args.stage/"trials").exists() and not args.resume:
            parser.error("existing trials require explicit --resume")
        from . import driver
        return driver.run(cfg,out,args.stage,args.sha256)
    from . import report
    return report.report(out) if args.action=="report" else report.recalc(out)


if __name__=="__main__":
    try:
        print(json.dumps(main(),indent=2,ensure_ascii=False,allow_nan=False))
    except (ValueError,FileNotFoundError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(2)
