"""Paired reference traces. No API calls or model-quality claims."""
import json
import random
from copy import deepcopy
from pathlib import Path
import wave

from awlp import cat_script, cat_voice, codec, open_language
from awlp.chat_definitions import CATALOG_FIELD, Definitions
from awlp.lexicon import FIELD
from awlp.live_chat import model_policy
from experiments.blind_model_costs import natural_text
from . import corpus, digest, dump

KEYS = ("version kind id fields action value context act define name params body ask with "
        "source claim detail state definitions gloss history intent catalog outcome speaker "
        "facts literal domains key correction_expected exchange").split()
SHORT = {key: chr(65+i) for i, key in enumerate(KEYS)}
LONG = {v:k for k,v in SHORT.items()}


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def remap(obj, inverse=False):
    """Escape arbitrary user keys to keep the transform injective."""
    if isinstance(obj, list):
        return [remap(x, inverse) for x in obj]
    if not isinstance(obj, dict):
        return obj
    result = {}
    for key, value in obj.items():
        if inverse:
            name = key[1:] if key.startswith("~") else LONG[key]
        else:
            name = SHORT.get(key, "~" + key)
        if name in result:
            raise ValueError("duplicate expanded key")
        result[name] = remap(value, inverse)
    return result


def request(case, act, history, catalog):
    """Capture exactly the legacy policy view before an HTTP call, using a fixed local sink."""
    captured = []
    def sink(system, text):
        captured.append(json.dumps(dict(model="offline-reference", messages=[
            dict(role="system", content=system), dict(role="user", content=text)])).encode())
        return '{"say":null}'
    select = model_policy(case["roles"]["answer"]["intent"], case["domains"], model=sink)
    select([*history, {"speaker":"peer", "act":act}], catalog.snapshot())
    return captured[0]


def receive(packet, previous, catalog, domains):
    if packet["fields"].get("context") != previous:
        raise ValueError("context")
    if packet["fields"].get(CATALOG_FIELD) != catalog.fingerprint:
        raise ValueError("definition fingerprint")
    act = cat_voice.act(packet)
    open_language.packet(act, packet["id"], context=previous, domains=domains,
                         shared_definitions=catalog.required(act))
    return act


def frame(act, ident, previous, catalog, domains):
    packet = open_language.packet(act, ident, context=previous, domains=domains,
                                  shared_definitions=catalog.required(act))
    if catalog.fingerprint:
        packet["fields"][CATALOG_FIELD] = catalog.fingerprint
    return packet


def transport(packet, path):
    score = cat_voice.compile_score(packet)
    path.parent.mkdir(parents=True, exist_ok=True)
    score.write(path)
    restored = cat_voice.read(path)
    if codec.encode(restored) != codec.encode(packet):
        raise ValueError("WIRE_DECODE")
    with wave.open(str(path)) as wav:
        data = dict(seconds=wav.getnframes()/wav.getframerate(), pcm_bytes=wav.getnframes()*2)
    return restored, dict(**data, wav_bytes=path.stat().st_size, symbols=len(score.symbols),
                          wav_sha256=digest(path.read_bytes()), frame_sha256=digest(codec.encode(packet)))


def negatives(packet, previous, catalog, domains):
    observed = {}
    for name in ("crc", "context", "codebook", "definition", "missing"):
        bad = deepcopy(packet)
        fields = bad["fields"]
        local = catalog
        if name == "context":
            fields["context"] ^= 1
        if name == "codebook":
            fields[FIELD] = "0" * len(fields[FIELD])
        if name == "definition":
            fields[CATALOG_FIELD] = "0" * 32
        if name == "missing":
            fields.pop(CATALOG_FIELD)
            local = Definitions()
        raw = bytearray(codec.encode(bad))
        if name == "crc":
            raw[-1] ^= 1
        try:
            receive(codec.decode(bytes(raw)), previous, local, domains)
        except ValueError as exc:
            observed[name] = str(exc)
        else:
            observed[name] = None
    return observed


def run(out: Path, seed=20261212):
    rng = random.Random(seed)
    rows = []
    for case in corpus.pilot(seed):
        trace = corpus.trajectory(case)
        history = deepcopy(trace[:-2])
        for turn in history:
            turn["speaker"] = "self" if turn["speaker"] == "peer" else "peer"
        catalog = Definitions()
        for turn in history:
            catalog.confirm(turn["act"])
        ident, previous = rng.sample(range(1, 2**32), 2)
        packet = frame(trace[-2]["act"], ident, previous, catalog, case["domains"])
        raw = codec.encode(packet)
        versions = {"J0": compact(packet), "J": compact(remap(packet)),
                    "script": cat_script.encode(packet), "N_reference": natural_text(packet)}
        if (json.loads(versions["J0"]) != packet or remap(json.loads(versions["J"]), True) != packet
                or cat_script.decode(versions["script"]) != packet or codec.decode(raw) != packet):
            raise ValueError("not lossless")
        wav = out / "null" / (case["id"] + ".wav")
        restored, stats = transport(packet, wav)
        def body(p):
            return request(case, receive(p, previous, catalog, case["domains"]), history, catalog)
        m0, j0 = body(restored), body(json.loads(versions["J0"]))
        # Mapping order after JSON serialization must not change the prompt.
        if m0 != j0:
            raise ValueError("transport-null changed receiver request")
        wav.with_suffix(".json").write_bytes(m0)
        checks = negatives(packet, previous, catalog, case["domains"])
        if not all(checks.values()):
            raise ValueError(f"negative accepted: {checks}")
        rows.append(dict(cluster=case["id"], category=case["category"], **stats, packet=packet,
                         m0_request_sha256=digest(m0), j0_request_sha256=digest(j0),
                         request_bytes=len(m0), offline_tokens=None, model_tokens=None, negatives=checks,
                         frame_bytes=len(raw), utf8_bytes={k:len(v.encode()) for k,v in versions.items()}))
    dump(out / "transport.json", rows)
    return len(rows)
