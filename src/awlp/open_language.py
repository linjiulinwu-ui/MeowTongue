"""Open AWLP codebook and validated speech acts over the existing cat carriers."""

import argparse
from contextlib import closing, nullcontext
import csv
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
import json
from pathlib import Path
import secrets
import sys

from . import codec, logic, omw, wordnet
from .chat_arq import DEFAULT_RETRIES, MAX_RETRIES, WIRE_TAG, FIELD as ARQ_FIELD
from .lexicon import FIELD, Lexicon
from .logic_exchange import DOMAIN_FIELD, domain_fingerprint
from .meow_compact import COMPACT_PROFILES, RATE, read_compact, write_compact
from .meow_input import respond_pcm
from .open_draft import PLAN_SCHEMA, draft, open_goal
from .open_session import RESULT_STATES, EvidenceSharing, collaborate_pcm

ACTION = "open.language/1"
REVISION = 1
NAME = "awlp_open"
ACTS = {
    # Each pair is (required, optional) in addition to the "act" discriminator.
    "ask": (("ask",), ("bind", "with", "define")),
    "assert": (("claim",), ()),
    "report": (("source", "claim"), ()),
    "challenge": (("claim",), ()),
    "correct": (("claim",), ()),
    "clarify": (("detail",), ()),
    "define": (("define",), ("gloss",)),
    "propose": (("goal",), ("when",)),
    "request": (("goal",), ("when",)),
}
NEEDS_CONTEXT = frozenset({"challenge", "correct", "clarify"})


@lru_cache(maxsize=1)
def _relations() -> tuple[dict, dict[str, tuple[str, ...]]]:
    asset = files("awlp").joinpath("assets/open-relations-v1.tsv")
    words, groups = {}, {}
    with asset.open("r", encoding="utf-8", newline="") as table:
        for row in csv.DictReader(table, delimiter="\t"):
            name = row["predicate"]
            if name in words:
                raise ValueError(f"duplicate open codebook predicate: {name}")
            words[name] = {"roles": row["roles"].split(), "aliases": [row["label"]], "meaning": row["meaning"]}
            groups.setdefault(row["group"], []).append(name)
    manifest = {"schema": 1, "name": NAME, "revision": REVISION, "words": words}
    return manifest, {group: tuple(names) for group, names in groups.items()}


@lru_cache(maxsize=1)
def lexicon() -> Lexicon:
    """Validate and load the shared predicate catalog."""
    return Lexicon(_relations()[0])


def _fingerprint(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()


def export(dictionary: wordnet.WordNet | None = None) -> dict:
    """Export the codebook, the fixed lexical sources, and optionally measured index counts."""
    from .live_chat import MAX_SPEECH_ACTS, PROTOCOL
    from .chat_compact import SHARED_PROTOCOL, VERSION_FIELD, catalog as compact_chat_catalog
    from .chat_definitions import CATALOG_FIELD

    manifest, groups = _relations()
    well_known = {"namespace": f"oewn-{wordnet.EDITION}", "edition": wordnet.EDITION,
                  "url": wordnet.SOURCE_URL, "sha256": wordnet.SOURCE_SHA256,
                  "taxonomy_predicate": "oewn_kind_of"}
    result = {
        "action": ACTION,
        "lexicon_fingerprint": lexicon().fingerprint,
        "lexicon": manifest,
        "groups": {group: list(names) for group, names in groups.items()},
        "acts": {act: {"required": list(required), "optional": list(optional), "requires_context": act in NEEDS_CONTEXT}
                 for act, (required, optional) in ACTS.items()},
        "question_plan": {"schema": 1, "draft_schema": PLAN_SCHEMA, "required": ["questions"], "optional": ["define"],
                          "question_required": ["id", "ask"], "question_optional": ["bind", "with", "when"],
                          "when": {"required": ["id", "states"], "states": sorted(RESULT_STATES)}},
        "live_chat": {"protocol": PROTOCOL, "compact": compact_chat_catalog(),
                      "transports": ["pcm16le", "microphone"],
                      "reliable_link": {"field": ARQ_FIELD, "tag": WIRE_TAG, "default_retries": DEFAULT_RETRIES,
                                        "max_retries": MAX_RETRIES, "initiator_polls": True},
                      "shared_definitions": {"protocol": SHARED_PROTOCOL, "version_field": VERSION_FIELD,
                                             "catalog_field": CATALOG_FIELD, "catalog_keys": ["definitions", "gloss"],
                                             "adopt_act": "define", "adopt_receipt": "definition-checked",
                                             "max_definitions": logic.MAX_DEFINITIONS},
                      "max_speech_acts": MAX_SPEECH_ACTS, "turn_order": "alternating"},
        "logic": {"connectives": ["and", "or", "not", "implies", "iff"], "quantifiers": list(logic.QUANTIFIERS),
                  "open_exists": {"operator": logic.OPEN_EXISTS, "arguments": ["variable", "guard", "body"],
                                  "input": "locally supported primitive guard", "without_witness": "unknown"},
                  "comparisons": ["eq", *logic.Order], "arithmetic": list(logic.Arithmetic),
                  "states": ["true", "false", "unknown", "both"], "formula_encoding": "AWLP logic JSON",
                  "variables": "?name", "max_definitions_per_message": logic.MAX_DEFINITIONS,
                  "max_bindings_results": logic.MAX_RESULTS, "max_evaluation_steps": logic.MAX_STEPS},
        "lexical_sources": {"english": well_known, "overlays": [
            {"language": source.language, "distribution": source.package, "version": omw.VERSION,
             "url": source.url, "sha256": source.sha256} for source in omw.SOURCES
        ]},
    }
    if dictionary is not None:
        result["installed_lexical_index"] = dictionary.statistics()
    # Return ordinary JSON values without exposing the cached mutable catalog.
    return codec.canonical(result)


def _inspect(body: dict, knowledge: logic.Language, context: int | None,
             shared_definitions: list[dict] | None) -> tuple[str, str | None, list[dict] | None]:
    if not isinstance(body, dict) or not isinstance(act := body.get("act"), str) or act not in ACTS:
        raise ValueError("unknown speech act")
    required, optional = ACTS[act]
    if not set(required) <= body.keys() - {"act"} <= set(required) | set(optional):
        raise ValueError("invalid speech act fields")
    if act in NEEDS_CONTEXT and context is None:
        raise ValueError("speech act needs a message reference")
    for label in ("source", "detail"):
        if label in body and (not isinstance(body[label], str) or not body[label].strip()):
            raise ValueError(f"{label} must be nonempty text")
    if act == "clarify":
        return act, None, None
    inline = body.get("define")
    if "define" in body and (not isinstance(inline, list) or not inline):
        raise ValueError("invalid definition list")
    definitions = [*(shared_definitions or []), *(inline or [])] or None
    if act == "ask":
        containers = {"bind": dict, "with": list, "define": list}
        if any(label in body and not isinstance(body[label], value_type) for label, value_type in containers.items()):
            raise ValueError("invalid bindings, premises or definitions")
        query = {key: value for key, value in body.items() if key != "act"}
        knowledge.validate_query(query["ask"], variables=query.get("bind"),
                                 premises=query.get("with"), definitions=definitions)
    elif act == "define":
        knowledge.validate_definitions(definitions)
        glossary = body.get("gloss", {})
        names = {entry["name"] for entry in body["define"]}
        if (not isinstance(glossary, dict) or not glossary.keys() <= names
                or any(not isinstance(text, str) or not text.strip() for text in glossary.values())):
            raise ValueError("glosses must describe words defined in this message")
        query = {"ask": ["and"]}
    else:
        formulas = [body[key] for key in ("claim", "goal", "when") if key in body]
        query = {"ask": ["and", *formulas]}
        knowledge.validate_query(query["ask"], definitions=definitions)
    if definitions is not None:
        query["define"] = definitions
    return act, domain_fingerprint(query, knowledge.domains), definitions


def packet(body: dict, ident: int, *, domains: dict | None = None, context: int | None = None,
           shared_definitions: list[dict] | None = None) -> codec.Message:
    """Validate a draft with public signatures and optional public domain membership."""
    public = logic.Language({"domains": {} if domains is None else domains}, lexicon=lexicon())
    _, digest, _ = _inspect(body, public, context, shared_definitions)
    fields = {"action": ACTION, "value": body, FIELD: lexicon().fingerprint}
    if digest is not None:
        fields[DOMAIN_FIELD] = digest
    if context is not None:
        fields["context"] = context
    message = {"version": 1, "id": ident, "kind": "request", "fields": fields}
    return codec.decode(codec.encode(message))


def answer(request: codec.Message, knowledge: logic.Language, *,
           askable: frozenset[logic.Atom] | None = None,
           shared_definitions: list[dict] | None = None) -> codec.Message:
    """Evaluate a question against receiver-owned facts, or return a typed receipt."""
    codec.encode(request)
    context = request["id"]
    ident = (context + 1 + secrets.randbelow(2**32 - 1)) % 2**32

    def error(detail: str) -> codec.Message:
        return {"version": 1, "id": ident, "kind": "error", "fields": {"context": context, "detail": detail}}

    fields = request["fields"]
    if request["kind"] != "request" or fields.get("action") != ACTION:
        return error("unsupported-action")
    if fields.keys() - {"action", "value", "context", FIELD, DOMAIN_FIELD} or "value" not in fields:
        return error("invalid-open-envelope")
    if knowledge.lexicon is None or knowledge.lexicon.fingerprint != lexicon().fingerprint:
        return error("open-codebook-required")
    if fields.get(FIELD) != knowledge.lexicon.fingerprint:
        return error("lexicon-mismatch")
    body = fields["value"]
    try:
        act, digest, definitions = _inspect(body, knowledge, fields.get("context"), shared_definitions)
        if fields.get(DOMAIN_FIELD) != digest or (DOMAIN_FIELD in fields and digest is None):
            return error("domain-mismatch")
        if act == "ask":
            value = knowledge.query(body["ask"], variables=body.get("bind"), premises=body.get("with"),
                                    definitions=definitions, askable=askable)
            state = value.get("state", "bindings")
        else:
            value = {"act": act}
            if act == "define":
                value["definition_digest"] = _fingerprint(body)
            state = "definition-checked" if act == "define" else "received"
    except ValueError as exc:
        return error(str(exc)[:256])
    result = {"version": 1, "id": ident, "kind": "ack", "fields": {"context": context, "state": state, "value": value}}
    try:
        codec.encode(result)
    except ValueError:
        return error("result-too-large")
    return result


def main() -> None:
    from .live_chat import chat_pcm, model_policy

    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    catalog = modes.add_parser("codebook", help="export the machine-readable catalog and grammar")
    catalog.add_argument("--wordnet", type=Path, help="include verified local WordNet index counts")
    propose = modes.add_parser("draft", help="translate natural text to a checked open-codebook goal or plan")
    propose.add_argument("text")
    propose.add_argument("--domains", type=Path, help="public domain name to members map (JSON)")
    propose.add_argument("--out", type=Path, help="also write the reviewed-goal envelope to this file")
    send = modes.add_parser("encode", help="validate a speech act and write a recorded-call WAV")
    send.add_argument("body", type=Path)
    send.add_argument("wav", type=Path)
    send.add_argument("--id", type=int)
    send.add_argument("--context", type=int)
    send.add_argument("--domains", type=Path, help="public domain name to members map (JSON)")
    receive = modes.add_parser("receive", help="decode a WAV and answer from local evidence")
    receive.add_argument("wav", type=Path)
    receive.add_argument("reply", type=Path)
    receive.add_argument("--knowledge", type=Path, required=True)
    receive.add_argument("--wordnet", type=Path, help="supply local lexical taxonomy evidence")
    initiate = modes.add_parser("collaborate", help="run one goal or a conditional question plan over PCM")
    inputs = initiate.add_mutually_exclusive_group(required=True)
    inputs.add_argument("goal", type=Path, nargs="?", help="JSON goal or ordered question plan")
    inputs.add_argument("--draft", type=Path, help="read a ready goal or plan draft envelope")
    inputs.add_argument("--text", help="draft from natural language using the configured model")
    initiate.add_argument("--public-domains", type=Path,
                          help="public domain name to members map, available to the model with --text")
    initiate.add_argument("--share", type=Path, required=True, help="local program and list of shareable atoms")
    initiate.add_argument("--report", type=Path, required=True)
    initiate.add_argument("--timeout", type=float, default=60)
    initiate.add_argument("--max-rounds", type=int, default=4)
    peer = modes.add_parser("peer", help="receive an open codebook session on raw PCM input")
    peer.add_argument("--knowledge", type=Path, required=True)
    peer.add_argument("--wordnet", type=Path)
    live = modes.add_parser("chat", help="alternate model-selected speech acts over PCM or an audio device")
    live.add_argument("role", choices=("start", "answer"))
    live.add_argument("--intent", required=True, help="the local agent's natural-language objective")
    live.add_argument("--knowledge", type=Path, required=True, help="local JSON facts and rules shareable on request")
    live.add_argument("--wordnet", type=Path, help="supply local lexical taxonomy evidence")
    live.add_argument("--public-domains", type=Path, help="JSON domains available for quantification by either agent")
    live.add_argument("--report", type=Path, required=True)
    live.add_argument("--timeout", type=float, help="seconds to wait for a frame (default: 60 PCM, 180 microphone)")
    live.add_argument("--max-turns", type=int, default=12)
    live.add_argument("--mic", action="store_true", help="use a microphone and a speaker (audio extra)")
    live.add_argument("--device", help="microphone index or name")
    live.add_argument("--speaker", help="speaker index or name")
    live.add_argument("--rate", type=int, help="override the microphone sample rate in Hz")
    live.add_argument("--turnaround", type=float, help="seconds to wait before speaker playback (default: 0.5)")
    live.add_argument("--reliable", action="store_true", help="use the retry link (enable on both peers)")
    live.add_argument("--retries", type=int, choices=range(MAX_RETRIES + 1),
                      help=f"resends per poll with --reliable (default: {DEFAULT_RETRIES})")
    wire_modes = live.add_mutually_exclusive_group()
    wire_modes.add_argument("--compact", action="store_true", help="start with transport aliases for repeated words and definitions")
    wire_modes.add_argument("--shared-definitions", action="store_true", help="start with an acknowledged semantic catalog")
    for endpoint in (receive, peer):
        endpoint.add_argument("--askable", type=Path, help="JSON list of ground atoms permitted in evidence requests")
    for endpoint in (initiate, peer):
        endpoint.add_argument("--compact-session", action="store_true", help="enable the dev49 compact session wire format")
    for endpoint in (send, receive, initiate, live):
        endpoint.add_argument("--carrier", choices=COMPACT_PROFILES, default="brief-meow")
    args = parser.parse_args()
    try:
        if args.mode == "draft":
            domains = None if args.domains is None else json.loads(args.domains.read_text(encoding="utf-8-sig"))
            result = draft(args.text, domains=domains)
            if args.out is not None:
                args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        elif args.mode == "encode":
            domains = None if args.domains is None else json.loads(args.domains.read_text(encoding="utf-8-sig"))
            ident = secrets.randbits(32) if args.id is None else args.id
            body = json.loads(args.body.read_text(encoding="utf-8-sig"))
            result = packet(body, ident, domains=domains, context=args.context)
            write_compact(result, args.wav, profile=COMPACT_PROFILES[args.carrier])
        elif args.mode == "collaborate":
            if args.public_domains is not None and args.text is None:
                raise ValueError("--public-domains requires --text")
            config = json.loads(args.share.read_text(encoding="utf-8-sig"))
            if not isinstance(config, dict) or config.keys() != {"knowledge", "disclose"}:
                raise ValueError("sharing file requires knowledge and disclose fields")
            sharing = EvidenceSharing.from_config(config, knowledge=logic.Language(config["knowledge"], lexicon=lexicon()))
            proposed = None
            if args.text is not None:
                domains = (None if args.public_domains is None else
                           json.loads(args.public_domains.read_text(encoding="utf-8-sig")))
                proposed = draft(args.text, domains=domains)
            elif args.draft is not None:
                proposed = json.loads(args.draft.read_text(encoding="utf-8-sig"))
            if args.text is not None or args.draft is not None:
                if args.text is not None and proposed["status"] == "clarify":
                    args.report.write_text(json.dumps({"draft": proposed}, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
                    return
                goal = open_goal(proposed, domains=sharing.knowledge.domains)
            else:
                goal = json.loads(args.goal.read_text(encoding="utf-8-sig"))
            # The reader thread can still be waiting for EOF when this process closes its output.
            # FileIO avoids leaving a BufferedReader locked at interpreter shutdown.
            source = getattr(sys.stdin.buffer, "raw", sys.stdin.buffer)
            result = collaborate_pcm(goal, sharing, source, sys.stdout.buffer,
                                     profile=COMPACT_PROFILES[args.carrier], timeout=args.timeout,
                                     max_rounds=args.max_rounds, compact_session=args.compact_session)
            if proposed is not None:
                result["draft"] = proposed
            args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return
        elif args.mode == "chat":
            if (args.compact or args.shared_definitions) and args.role != "start":
                raise ValueError("the live chat format is selected by the start endpoint")
            if not args.mic and any(value is not None for value in (args.device, args.speaker, args.rate, args.turnaround)):
                raise ValueError("--device, --speaker, --rate and --turnaround require --mic")
            if args.retries is not None and not args.reliable:
                raise ValueError("--retries requires --reliable")
            retries = args.retries
            if args.reliable and retries is None:
                retries = DEFAULT_RETRIES
            domains = {} if args.public_domains is None else json.loads(args.public_domains.read_text(encoding="utf-8-sig"))
            program = json.loads(args.knowledge.read_text(encoding="utf-8-sig"))
            with (nullcontext() if args.wordnet is None else closing(wordnet.WordNet(args.wordnet))) as dictionary:
                evidence = None if dictionary is None else dictionary.evidence
                knowledge = logic.Language(program, lexicon=lexicon(), evidence=evidence)
                select = model_policy(args.intent, domains)
                default_timeout = 180 if args.mic else 60
                options = dict(starts=args.role == "start", profile=COMPACT_PROFILES[args.carrier],
                               timeout=default_timeout if args.timeout is None else args.timeout,
                               max_turns=args.max_turns, public_domains=domains, compact=args.compact,
                               shared_definitions=args.shared_definitions, select_shared=select, retries=retries)
                if args.mic:
                    from .live_chat import chat_microphone

                    turnaround = 0.5 if args.turnaround is None else args.turnaround
                    try:
                        result = chat_microphone(select, knowledge, diagnostics=sys.stderr, device=args.device,
                                                 speaker=args.speaker, rate=args.rate, turnaround=turnaround, **options)
                    except KeyboardInterrupt:
                        parser.exit(130, "live chat stopped\n")
                else:
                    # Avoid leaving a BufferedReader locked by the PCM collector at process shutdown.
                    source = getattr(sys.stdin.buffer, "raw", sys.stdin.buffer)
                    result = chat_pcm(select, knowledge, source, sys.stdout.buffer, **options)
            args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return
        else:
            with (nullcontext() if args.wordnet is None else closing(wordnet.WordNet(args.wordnet))) as dictionary:
                if args.mode == "codebook":
                    result = export(dictionary)
                else:
                    program = json.loads(args.knowledge.read_text(encoding="utf-8-sig"))
                    evidence = None if dictionary is None else dictionary.evidence
                    knowledge = logic.Language(program, lexicon=lexicon(), evidence=evidence)
                    askable = (None if args.askable is None else knowledge.ground_atoms(
                        json.loads(args.askable.read_text(encoding="utf-8-sig")), field="askable"))
                    if args.mode == "peer":
                        respond_pcm(sys.stdin.buffer, sys.stdout.buffer, RATE, knowledge, dense_logic=True,
                                    compact_bindings=True, packed_replies=True, compact_session=args.compact_session,
                                    askable=askable)
                        return
                    profile = COMPACT_PROFILES[args.carrier]
                    result = answer(read_compact(args.wav, profile=profile), knowledge, askable=askable)
                    write_compact(result, args.reply, profile=profile, packed_replies=True)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2 if args.mode == "codebook" else None))


if __name__ == "__main__":
    main()
