"""Private air schedule / independent recorder and blind scanner / offline evaluator."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import secrets

import numpy as np

from awlp import codec, modem, meow_fec
from awlp.meow_compact import COMPACT_PROFILES, _pack, symbols_pcm
from .analysis import wilson
from .acoustic import (PROFILES, RATE, SEED, degrade, dump,
                       encode, packets, read_pcm, scan)

ANALYSIS_SEED = 623012
PLAN_SEED = SEED + 900
PREP, LEAD, TAIL, GAP, TIMEOUT = 40, 4, 5, 3, 5
NEGATIVES = ("quiet", "ambient", "ordinary_cat", "sham")
METADATA = ("tx_device rx_device tx_os rx_os driver recorder agc noise_reduction aec volume "
            "mic_gain distance_m angle_deg room surfaces background route start end").split()


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def file_hash(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def corrupt_crc(packet, carrier):
    """Keep profile parity valid around a frame with a deliberately invalid final CRC bit."""
    profile = COMPACT_PROFILES[carrier]
    body = bytearray(codec.encode(packet)[len(codec.MAGIC):])
    body[-1] ^= 1
    padding = -len(body)%3
    body.extend(bytes(padding))
    groups = len(body)//3
    header = [padding, groups >> 6, groups & 63]
    payload = _pack(bytes(body)).tolist()
    if profile.protected:
        header = meow_fec.protect_group(header)
        payload = meow_fec.protect_payload(payload)
    return (*profile.preamble, *header, *payload)


def plan(root: Path, seed=PLAN_SEED):
    """Sender only. The plan, candidates, PRNG and source files must never reach RX."""
    if (root/"plan.json").exists() and load(root/"plan.json")["seed"]!=PLAN_SEED:
        raise FileExistsError("preserve the private plan")
    root.mkdir(parents=True, exist_ok=True)
    tx = root / "tx_wav"
    tx.mkdir(exist_ok=True)
    rng = random.Random(seed)

    def token():
        return f"{rng.getrandbits(96):024x}"

    def make(packet, carrier):
        path = tx / (token()+".wav")
        return dict(file=path.name, **encode(packet, carrier, path))

    pool = [[make(p, c) for c in PROFILES] for p in packets(seed, 90, "P")]
    rng.shuffle(pool)
    pool.sort(key=lambda pair: pair[0]["seconds"])
    picked, subset = [], []
    for i in range(3):
        group = pool[i*30:(i+1)*30]
        for pair in group:
            for item in pair:
                item.update(stratum=i, over_120s=item["seconds"] > 120)
        sample = rng.sample(group, 20)
        picked.extend(sample)
        subset.extend(sample[:10])
    blocks = []

    def block(panel, items, **extra):
        seconds = round(sum(i["seconds"] for i in items) + GAP*(len(items)-1) + LEAD + TAIL, 6)
        blocks.append(dict(panel=panel, key=token(), items=items, seconds=seconds, **extra))

    for panel, pairs, carriers in (("P0", picked, 2), ("P1", subset, 1), ("P2", subset, 1),
                                   ("P3", subset, 2)):
        rng.shuffle(pairs)
        for start in range(0, len(pairs), 5):
            items = [item for pair in pairs[start:start+5] for item in pair[:carriers]]
            rng.shuffle(items)
            block(panel, items)

    duration = max(30, math.ceil(pool[0][0]["seconds"]))
    asset = Path(modem.__file__).parent / "assets/meow-0.wav"
    cat = np.pad(read_pcm(asset), (0, 2*RATE))
    controls = list(NEGATIVES)*15
    rng.shuffle(controls)
    for kind in controls:
        if kind == "sham":
            item = rng.choice(picked)[0].copy()
        else:
            path = tx / (token()+".wav")
            x = np.resize(cat, RATE*duration) if kind == "ordinary_cat" else np.zeros(RATE*duration)
            modem.write_wav(path, x, rate=RATE)
            item = dict(file=path.name, seconds=duration, wav_sha256=file_hash(path))
        block("negative", [item], kind=kind)

    for carrier in PROFILES:
        item = make(next(packets(seed+1, 1, "X")), carrier)
        for factor, value in [("preamble_mute", 2), ("slot_mute", 1)]:
            path = tx / (token()+".wav")
            x, _ = degrade(read_pcm(tx/item["file"]), carrier, factor, value, 0)
            modem.write_wav(path, x, rate=RATE)
            recover = factor == "slot_mute" and carrier == PROFILES[1]
            reference = scan(path)
            decoded = [(f["carrier"], f["message"]) for f in reference["frames"]]
            if decoded != ([(carrier, item["packet"])] if recover else []):
                raise ValueError("active-control digital calibration failed")
            block("active", [dict(item, file=path.name, wav_sha256=file_hash(path))],
                  kind=factor, expected="expected_recover" if recover else "expected_reject",
                  digital_check=reference["frames"])

    for carrier in PROFILES:
        packet = next(packets(seed+2, 1, "Z"))
        symbols = corrupt_crc(packet, carrier)
        path = tx / (token()+".wav")
        raw = b"".join(symbols_pcm(symbols, COMPACT_PROFILES[carrier]))
        modem.write_wav(path, np.frombuffer(raw,"<i2"), rate=RATE)
        reference = scan(path)
        if reference["frames"]:
            raise ValueError("CRC-negative accepted in digital calibration")
        item = dict(file=path.name, seconds=len(raw)/(2*RATE), carrier=carrier,
                    symbols=len(symbols), packet=packet, wav_sha256=file_hash(path))
        block("active", [item], kind="crc", expected="expected_reject", digital_check=[])

    def cost(rows):
        return round(sum(b["seconds"] + PREP + TIMEOUT for b in rows), 6)

    core = [b for b in blocks if b["panel"] not in ("P1", "P2", "P3")]
    selected = blocks if cost(blocks) <= 28800 else core
    files = list(tx.glob("*.wav"))
    summary = dict(status="BLOCKED", reason="independent device and on-site originals required",
                   selected="full" if selected is blocks else "core" if cost(core)<=28800 else "blocked",
                   full_seconds=cost(blocks), core_seconds=cost(core), selected_seconds=cost(selected),
                   tx_wav_seconds=round(sum((p.stat().st_size-44)/(2*RATE) for p in files), 6),
                   tx_wav_bytes=sum(p.stat().st_size for p in files), files=len(files),
                   playback_seconds=round(sum(i["seconds"] for b in selected for i in b["items"]), 6),
                   negative_seconds=round(sum(b["seconds"] for b in core if b["panel"]=="negative"), 6),
                   negative_windows=60, active_windows=6, integration_tasks="BLOCKED (12, separate budget)",
                   blocks=len(selected), prep=PREP, gap=GAP, timeout=TIMEOUT, lead=LEAD, tail=TAIL)
    dump(root/"plan.json", dict(seed=seed, summary=summary, pool=pool, blocks=selected,
                               deferred=[b for b in blocks if b not in selected]))
    dump(root/"metadata-template.json", {k: None for k in METADATA})
    return summary


def verified_plan(root, expected):
    if file_hash(root/"plan.json") != expected:
        raise ValueError("plan digest changed")
    data = load(root/"plan.json")
    if data["seed"] == PLAN_SEED or data["summary"]["selected"] == "blocked":
        raise ValueError("development plans or over-budget schedules cannot be activated")
    return data


def play(root, expected, key, device):
    """One paced block with immutable start record. Never auto-repeat."""
    data = verified_plan(root, expected)
    block = next(b for b in data["blocks"] if b["key"] == key)
    import sounddevice as sd
    log = root/"playback"/key
    log.mkdir(parents=True, exist_ok=False)
    dump(log/"start.json", dict(key=key, device=device, start=datetime.now(timezone.utc).isoformat()))
    mute = block.get("kind") == "sham"
    with sd.RawOutputStream(samplerate=RATE, channels=1, dtype="int16", device=device) as stream:
        def write(raw):
            if stream.write(raw):
                raise RuntimeError("TX underrun, retain first attempt")
        write(bytes(2*RATE*LEAD))
        for i, item in enumerate(block["items"]):
            path = root/"tx_wav"/item["file"]
            if file_hash(path)!=item["wav_sha256"]:
                raise ValueError("tx WAV changed")
            samples = read_pcm(path)
            if i:
                write(bytes(2*RATE*GAP))
            write(bytes(samples.nbytes) if mute else samples.tobytes())
        write(bytes(2*RATE*TAIL))
    dump(log/"end.json", dict(end=datetime.now(timezone.utc).isoformat(), muted=mute))


def match(items, frames):
    """Match by canonical bytes and profile, never by nearest time or by ID alone."""
    index = {(item["carrier"], codec.encode(item["packet"])): n for n,item in enumerate(items)}
    if len(index)!=len(items):
        raise ValueError("ambiguous within-block assignment")
    successes, duplicate, wrong = set(), [], []
    for f in frames:
        idx = index.get((f["carrier"], codec.encode(f["message"])))
        if idx is None:
            wrong.append(f)
        elif idx in successes:
            duplicate.append(f)
        else:
            successes.add(idx)
    return successes, duplicate, wrong


def statistics(rows, draws):
    hits = sum(row["ok"] for row in rows)
    by_block = defaultdict(list)
    for row in rows:
        by_block[row["key"]].append(row["ok"])
    groups = np.array(list(by_block.values()))
    interval = np.quantile(groups[draws].mean(axis=(1,2)), [.025, .975]).tolist()
    ci = wilson(hits,len(rows))
    t = sum(r["charged_seconds"] for r in rows)
    measured = [r for r in rows if r.get("failure") != "missing"]
    return dict(exact=hits, n=len(rows), measured_n=len(measured),
                measured_exact=sum(r["ok"] for r in measured), per=1-hits/len(rows), wilson=ci, block_bootstrap=interval,
                lower=min(ci[0],interval[0]), charged_seconds=t,
                goodput_Bps=sum(r["app_bytes"] for r in rows if r["ok"])/t,
                canonical_Bps=sum(r["frame_bytes"] for r in rows if r["ok"])/t,
                symbols_per_audio_s=sum(r["symbols"] for r in rows)/sum(r["seconds"] for r in rows))


def score(root, rx, expected):
    data = verified_plan(root, expected)
    if not any((root/"playback"/b["key"]/"start.json").is_file() for b in data["blocks"]):
        raise ValueError("no physical attempts, keep BLOCKED / NOT_TESTED")
    groups = defaultdict(list)
    negatives, active, records, seen = [], [], [], set()
    known = {i["wav_sha256"] for b in data["blocks"] for i in b["items"]}
    bad = incomplete = core_incomplete = False
    for block in data["blocks"]:
        key, panel, items = block["key"], block["panel"], block["items"]
        folder = rx/key
        log = root/"playback"/key
        site = root/"site"/(key+".json")
        missing = not all(p.is_file() for p in (folder/"scan.json", log/"start.json", log/"end.json", site))
        entry = dict(key=key, panel=panel, missing=missing)
        records.append(entry)
        frames, elapsed = [], block["seconds"]
        if missing:
            incomplete = True
        else:
            meta = load(site)
            if (any(meta.get(k) in (None,"") for k in METADATA)
                    or meta["tx_device"]==meta["rx_device"] or meta.get("independent_air") is not True):
                raise ValueError("unverified physical route")
            scan_data = load(folder/"scan.json")
            raw_hash = file_hash(folder/"raw.wav")
            normalized = file_hash(folder/"derived.wav")
            if (raw_hash in seen or raw_hash in known or normalized in known or scan_data["key"]!=key
                    or scan_data["raw_sha256"]!=raw_hash or scan_data["derived_sha256"]!=normalized):
                raise ValueError("changed, reused, or copied recording")
            seen.add(raw_hash)
            for item in items:
                if file_hash(root/"tx_wav"/item["file"])!=item["wav_sha256"]:
                    raise ValueError("tx digest mismatch")
            frames = scan_data["frames"]
            elapsed = scan_data["seconds"]
            if elapsed < block["seconds"]-.1:
                incomplete = True
            entry.update(site_sha256=file_hash(site), scan_sha256=file_hash(folder/"scan.json"),
                         start_sha256=file_hash(log/"start.json"), end_sha256=file_hash(log/"end.json"),
                         raw_sha256=raw_hash, derived_sha256=normalized,
                         offline_scan_seconds=scan_data["offline_scan_seconds"], rx_seconds=elapsed)
        entry["short"] = elapsed < block["seconds"]-.1
        if panel in ("P0", "negative", "active") and (missing or entry["short"]):
            core_incomplete = True
        if panel == "negative":
            if not missing:
                negatives.append(dict(key=key, kind=block["kind"], frames=len(frames), seconds=elapsed))
            continue
        successes, duplicates, wrong = match(items, frames)
        entry.update(duplicates=duplicates, unmatched=wrong)
        if panel == "active":
            active.append(dict(key=key, kind=block["kind"], expected=block["expected"],
                               ok=not missing and not duplicates and not wrong and
                               bool(successes)==(block["expected"]=="expected_recover")))
            continue
        if panel=="P0" and wrong:
            bad = True
        overhead = (max(elapsed, block["seconds"]) + TIMEOUT - sum(i["seconds"] for i in items))/len(items)
        for n, item in enumerate(items):
            groups[panel, item["carrier"]].append(dict(**item, key=key, ok=n in successes,
                failure=None if n in successes else "missing" if missing else "no exact match",
                charged_seconds=item["seconds"]+overhead))
    stats, draws = {}, {}
    for (panel,carrier), rows in groups.items():
        if panel not in draws:
            count = len({r["key"] for r in rows})
            draws[panel] = np.random.default_rng(ANALYSIS_SEED).integers(count,size=(10000,count))
        stats[f"{panel}/{carrier}"] = statistics(rows, draws[panel])
    main = stats["P0/"+PROFILES[0]]
    minutes = sum(r["seconds"] for r in negatives)/60
    alarms = sum(r["frames"] for r in negatives)
    windows = sum(r["frames"]>0 for r in negatives)
    verdict = "INCONCLUSIVE"
    if bad or alarms or main["wilson"][1]<.90:
        verdict = "FAIL"
    elif main["exact"]/main["n"]>=.95 and main["lower"]>=.90:
        verdict = "PASS"
    if core_incomplete or minutes<30 or len(negatives)<60:
        verdict = "FAIL" if bad or alarms else "NOT_TESTED"
    return dict(layer="physical_air", execution_status="BLOCKED" if incomplete else "COMPLETED",
                verdict=verdict, plan_sha256=expected, stats=stats, records=records,
                primary_status="BLOCKED" if core_incomplete else "COMPLETED",
                assignments=[row for group in groups.values() for row in group],
                negatives=negatives, active=active, negative_minutes=minutes, false_frames=alarms,
                false_per_minute=alarms/minutes if minutes else None, false_windows=windows,
                negative_wilson=wilson(windows,len(negatives)), bootstrap_seed=ANALYSIS_SEED,
                draws={panel: d.tolist() for panel,d in draws.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    for action in ("plan","play","score"):
        p = actions.add_parser(action)
        p.add_argument("root",type=Path)
        if action=="plan":
            p.add_argument("--private", action="store_true", help="new private seed for pre-freeze staging")
        else:
            p.add_argument("--sha256",required=True,help="frozen plan.json digest")
        if action=="score":
            p.add_argument("rx",type=Path)
        if action=="play":
            p.add_argument("key")
            p.add_argument("--device",type=int,required=True)
    args = parser.parse_args()
    if args.command=="plan":
        if args.root.exists() and any(args.root.iterdir()):
            parser.error("use a fresh directory")
        print(json.dumps(plan(args.root, secrets.randbits(128) if args.private else PLAN_SEED)))
        print(file_hash(args.root/"plan.json"))
    elif args.command=="play":
        play(args.root,args.sha256,args.key,args.device)
    else:
        data = score(args.root,args.rx,args.sha256)
        with (args.root/"score.json").open("x",encoding="utf8") as stream:
            json.dump(data,stream,ensure_ascii=False)
        print(data["execution_status"],data["verdict"])


if __name__=="__main__":
    main()
