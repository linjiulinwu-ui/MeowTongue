"""Recompute development tables directly from decoded messages. Never pool them into H1–H4."""
from collections import Counter, defaultdict
import csv
from statistics import median
from awlp import codec, __version__
from . import BASELINE, dump, load, digest
from .analysis import wilson


def recalc(out):
    raw = load(out/"acoustic.json")
    sources = {x["file"]:x for x in raw["sources"]}
    rows = raw["trials"]
    if len(sources)!=6 or len(rows)!=156:
        raise ValueError("incomplete digital panel")
    groups = defaultdict(list)
    for r in rows:
        tx = sources[r["source"]]
        valid = [f["carrier"]==tx["carrier"] and codec.encode(f["message"])==codec.encode(tx["packet"])
                 for f in r["frames"]]
        if r["exact"] != any(valid) or r["wrong"] != valid.count(False):
            raise ValueError("corrupt trial scoring")
        groups[(r["factor"],r["value"],r["carrier"])].append(r)
    if len(groups)!=52 or any(len(v)!=3 for v in groups.values()):
        raise ValueError("missing condition or profile")
    with (out/"conditions.csv").open("w",newline="",encoding="utf8") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        writer.writerow(["factor","value","profile","exact","sent","PER","wrong","seconds","wilson_low","wilson_high"])
        for key,group in groups.items():
            k = sum(r["exact"] for r in group)
            writer.writerow([*key,k,len(group),1-k/len(group),sum(r["wrong"] for r in group),
                             sum(r["seconds"] for r in group),*wilson(k,len(group))])
    result = {}
    for layer in ("digital_reference","simulated_channel"):
        subset = [r for r in rows if r["layer"]==layer]
        result[layer] = dict(exact=sum(r["exact"] for r in subset),total=len(subset),
                             wrong=sum(r["wrong"] for r in subset))
        if result[layer]!=raw["summary"][layer]:
            raise ValueError("summary disagrees with frames")
    null = load(out/"transport.json")
    if len({r["cluster"] for r in null})!=24 or any(
            r["m0_request_sha256"]!=r["j0_request_sha256"] or not all(r["negatives"].values())
            or digest(codec.encode(r["packet"]))!=r["frame_sha256"] for r in null):
        raise ValueError("reference transport check failed")
    result["transport"] = dict(reference_tasks=len(null),rejections=sum(len(r["negatives"]) for r in null),
        totals={k:sum(row[k] for row in null) for k in ("seconds","frame_bytes","wav_bytes","symbols","pcm_bytes")},
        utf8_bytes={key:sum(row["utf8_bytes"][key] for row in null) for key in null[0]["utf8_bytes"]},
        model_tokens=None)
    spectra = load(out/"spectrum.json")
    records = spectra["dictionary_sources"]
    calls = [c for r in records for c in r["calls"]]
    metric = "median_octave_power_distance"
    result["spectrum"] = dict(files=len(spectra["files"]),rail_samples=sum(r["rail_samples"] for r in spectra["files"]),
        pitch_floor=min(c["clean"]["pitch_within_semitone_fraction"] for c in calls),
        improved=sum(c["clean"][metric]<c["previous"][metric] for c in calls),syllables=len(calls),
        noise_change_db=[r["held_out_noise_change_db"] for r in records],
        median_distance={name:median(c[name][metric] for c in calls) for name in ("previous","clean")})
    result["corpus"] = load(out/"corpus.json")
    result["air_plan"] = raw["summary"]["physical_air"]
    result["by_profile"] = {}
    for p in sorted({r["carrier"] for r in rows}):
        tests = [r for r in rows if r["carrier"]==p and r["factor"]!="clean"]
        result["by_profile"][p] = dict(k=sum(r["exact"] for r in tests),n=len(tests),
            clean_seconds=sum(r["seconds"] for r in rows if r["carrier"]==p and r["factor"]=="clean"))
    if (out/"app.json").exists():
        app = load(out/"app.json")
        result["sdk_entries"] = app["sdk"]["node"]["bit_pack_and_pcm_comparisons"]
        result["emotion_examples"] = len(app["emotion"]["examples"])
    if (out/"blind.json").exists():
        blind = load(out/"blind.json")
        if blind["backend"]!="substitute":
            raise ValueError("do not mix model data with development substitutes")
        result["substitute"] = blind["summary"]
    result["claims"] = {k:dict(execution_status="BLOCKED",verdict="NOT_TESTED",evidence=None,
                                scope=scope,assigned_observations=None)
                        for k,scope in zip(["H1","H2","H3","H4"],["collaboration","independent understanding",
                        "provider tokens per success","two-device air path"])}
    from .diagnostics import reference_windows
    dump(out/"windows.json",reference_windows())
    result["version"] = __version__
    result["baseline"] = BASELINE
    dump(out/"summary.json",result)
    return result


def chart(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    records = load(out/"acoustic.json")
    keys = [(k,v) for k,vs in records["grid"].items() for v in vs]
    names = ("brief-meow","protected-brief-meow")
    fig,(ax,bx) = plt.subplots(1,2,figsize=(11,9),gridspec_kw={"width_ratios":[1,1.7]},
                              facecolor="#faf9f4",layout="constrained")
    data = [[sum(r["exact"] for r in records["trials"] if (r["factor"],r["value"],r["carrier"])==(k,v,p))
             for p in names] for k,v in keys]
    ax.imshow(data,vmin=0,vmax=3,cmap="YlGnBu",aspect="auto")
    ax.set_yticks(range(len(keys)),[f"{k}  {v}" for k,v in keys])
    ax.set_xticks([0,1],["Brief","Protected"])
    for i,row in enumerate(data):
        for j,k in enumerate(row):
            ax.text(j,i,f"{k}/3",ha="center",va="center",color="white" if k>=2 else "black")
    ax.set_title("Exact digital recovery")
    for i,p in enumerate(names):
        durations = [r["seconds"] for r in records["sources"] if r["carrier"]==p]
        rects = bx.barh([k+.32*i for k in range(3)],durations,.29,label=p,color=("#18756f","#ae553f")[i])
        bx.bar_label(rects,fmt="%.2f s",padding=4)
    bx.set_yticks([.16,1.16,2.16],["D00","D01","D02"])
    bx.set(xlim=(0,1.25*max(r["seconds"] for r in records["sources"])),xlabel="Seconds at original speed",
           title="Three paired development payloads")
    bx.legend(loc="upper center",bbox_to_anchor=(.5,-.08),frameon=False,ncols=2)
    fig.suptitle("MeowTongue   /   Digital channel · no microphone",fontsize=16)
    fig.savefig(out/"channel.png",dpi=135)
    plt.close(fig)


def report(out):
    r = recalc(out)
    chart(out)
    s = r["spectrum"]
    b,p = r["by_profile"].values()
    a = r["air_plan"]
    t = r["transport"]
    lines = ["# 猫言第二轮验证 · 离线开发数据", "",
             "## 已复算的结果", "",
             f"* 频谱检查覆盖 {s['files']} 个 WAV，触及 PCM16 数字上下限的样本数为 {s['rail_samples']}。",
             f"* 清洗后更接近源频带分布的音节为 {s['improved']}/{s['syllables']}。每个音节的参考周期帧中，音高偏差在半音内且仍有周期性的比例最低为 {s['pitch_floor']:.2%}。",
             f"* 传输对照有 {t['reference_tasks']} 个开发请求，接收正文均相同。规范帧合计 {t['totals']['frame_bytes']} 字节，载体共 {t['totals']['symbols']} 个符号，原速 {t['totals']['seconds']:.2f} 秒。模型 Token 未测。",
             f"* 新载荷无损基准 {r['digital_reference']['exact']}/{r['digital_reference']['total']}。模拟降质下普通载体 {b['k']}/{b['n']}，保护载体 {p['k']}/{p['n']}。两组来自同三个载荷，不能视作独立现场样本。",
             f"* 计划现场时长 {a['full_seconds']:.2f} 秒，含等待和负控。尚未采集。",
             "", "H1、H2、H3、H4 均为 BLOCKED / NOT_TESTED。真实模型和双设备声学结论留空。"]
    (out/"development.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    return r
