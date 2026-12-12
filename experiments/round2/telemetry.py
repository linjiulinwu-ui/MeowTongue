"""Auditable, local-only call records. Does not grant file access to models."""
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic
from urllib.error import HTTPError
from uuid import uuid4

from awlp import agents


class BudgetExceeded(ValueError):
    """A request cannot be guaranteed to fit in the authorized budget."""


def _positive(number):
    return type(number) is int and 0 < number < 2**62


class Budget:
    """One shared SQLite ledger per run. Units are millionths of one frozen currency."""

    def __init__(self, path: Path, cap_micros: int):
        if not _positive(cap_micros):
            raise BudgetExceeded("BLOCKED_BUDGET: missing positive authorized cap")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY, cap INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS charges (call_id TEXT PRIMARY KEY, hold INTEGER, actual INTEGER)")
            db.execute("INSERT OR IGNORE INTO budget VALUES (1, ?)", (cap_micros,))
            if db.execute("SELECT cap FROM budget").fetchone()[0] != cap_micros:
                raise BudgetExceeded("BLOCKED_BUDGET: cap changed")

    def reserve(self, call_id: str, worst_micros: int):
        if not _positive(worst_micros):
            raise BudgetExceeded("BLOCKED_BUDGET: no enforceable per-call maximum")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cap = db.execute("SELECT cap FROM budget").fetchone()[0]
            cost, breached = db.execute(
                "SELECT SUM(COALESCE(actual, hold)), MAX(actual > hold) FROM charges").fetchone()
            if breached or (cost or 0) + worst_micros > cap:
                raise BudgetExceeded("BLOCKED_BUDGET: reservation refused")
            try:
                db.execute("INSERT INTO charges VALUES (?, ?, NULL)", (call_id, worst_micros))
            except sqlite3.IntegrityError as exc:
                raise BudgetExceeded("duplicate call reservation") from exc

    def settle(self, call_id: str, actual_micros: int | None):
        """Only after independent fee reconciliation. Unknown amounts retain their full hold."""
        if actual_micros is None:
            return
        if type(actual_micros) is not int or not 0 <= actual_micros < 2**62:
            raise ValueError("invalid reconciled charge")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT hold FROM charges WHERE call_id=? AND actual IS NULL", (call_id,)).fetchone()
            if row is None:
                raise ValueError("unknown or already settled call")
            db.execute("UPDATE charges SET actual=? WHERE call_id=?", (actual_micros, call_id))
        if actual_micros > row[0]:
            raise BudgetExceeded("BLOCKED_BUDGET: provider exceeded guaranteed cap")


class InvalidCall(ValueError):
    """Identity or confidentiality invariant violated."""


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _digest(body):
    return sha256(body).hexdigest()


def _clean(body):
    for prefix in ("AWLP_LLM_", "AWLP_PEER_LLM_", "R2_A_", "R2_B_"):
        for field in ("KEY", "URL"):
            secret = os.getenv(prefix + field)
            if secret:
                for encoded in (secret.encode(), json.dumps(secret)[1:-1].encode()):
                    body = body.replace(encoded, b"[REDACTED]")
    return re.sub(rb'(?i)(authorization|api[_-]?key|bearer)\b[^\r\n]*', b"[REDACTED]", body)


def _snapshot(path, call):
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(call, allow_nan=False), encoding="utf-8")
    draft.replace(path)


class Meter:
    """Wrap one role's chat-completions calls. Make a new call dict per attempt."""

    def __init__(self, root: Path, *, case_id: str, cluster_id: str, pair: str, arm: str, role: str,
                 backend: str, provider: str = "chat_completions", budget: Budget | None = None,
                 worst_micros: int | None = None, price_snapshot: dict | None = None,
                 max_tokens: int | None = None, expected_model: str | None = None,
                 forbidden: tuple[str, ...] = (), usage_schema: str = "chat_completions",
                 transport: Callable | None = None, max_request_bytes: int | None = None):
        if backend not in ("model", "substitute", "legacy_model"):
            raise ValueError("unknown backend")
        if (backend == "substitute") != (transport is not None):
            raise ValueError("only a substitute must supply its local transport")
        if arm == "legacy_pcm" and not re.fullmatch(r"[a-zA-Z0-9_-]+", case_id):
            raise ValueError("invalid case identifier")
        self.transport = transport
        if max_request_bytes is not None and not _positive(max_request_bytes):
            raise BudgetExceeded("BLOCKED_BUDGET: invalid request size limit")
        self.max_request_bytes = max_request_bytes
        if backend == "model" and (budget is None or not _positive(worst_micros) or not price_snapshot
                                   or not _positive(max_tokens) or not expected_model):
            raise BudgetExceeded("BLOCKED_BUDGET: cap, snapshot, output limit and model required")
        if price_snapshot:
            public = json.dumps(price_snapshot, allow_nan=False).encode()
            if _clean(public) != public:
                raise InvalidCall("sensitive price metadata")
        self.root = Path(root)
        for name in ("model_requests", "model_responses", "calls"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.context = dict(run_id=self.root.name, case_id=case_id, cluster_id=cluster_id, pair=pair,
                            arm=arm, role=role, backend=backend, provider=provider,
                            endpoint_type="chat_completions", price_snapshot=price_snapshot,
                            max_request_bytes=max_request_bytes,
                            sampling={"temperature": None, "seed": None, "max_tokens": max_tokens,
                                      "tools": [], "network_retries": 0, "timeout_seconds": 30})
        self.budget, self.worst = budget, worst_micros
        self.expected, self.forbidden, self.schema = expected_model, forbidden, usage_schema
        agents.normalize_usage(None, usage_schema)

    def _save(self, call):
        prefix = call["case_id"] + "-" if call["arm"] == "legacy_pcm" else ""
        _snapshot(self.root / "calls" / (prefix + call["call_id"] + ".json"), call)

    def chat(self, instructions: str, text: str, call: dict) -> str:
        started = monotonic()
        substitute = self.context["backend"] == "substitute"
        repair = bool(call.get("repair"))
        call.update(self.context, call_id=uuid4().hex, configured_model=os.environ["AWLP_LLM_MODEL"],
                    returned_model=None, provider_request_id=None, started_at=_stamp(), ended_at=None,
                    http_status=None, expected_model=self.expected, usage_schema=self.schema,
                    endpoint_sha256=_digest(os.environ["AWLP_LLM_URL"].encode()),
                    attempt=2 if repair else 1, repair=repair, decision="pending", error=None,
                    prompt_sha256=_digest(instructions.encode()), codebook_sha256=None,
                    request_file=None, response_file=None, request_sha256=None, response_sha256=None,
                    billing_unknown=not substitute, usage=None, estimated_tokens=None,
                    **agents.normalize_usage(None, self.schema))
        try:
            context = json.loads(text)
            if isinstance(context, dict) and "catalog" in context:
                catalog = json.dumps(context["catalog"], sort_keys=True, ensure_ascii=False).encode()
                call["codebook_sha256"] = _digest(catalog)
        except (ValueError, RecursionError):
            pass

        def observe(kind, body, status=None, request_id=None):
            try:
                parsed = json.loads(body, parse_constant=_invalid_number)
                canonical = json.dumps(parsed, allow_nan=False).encode()
            except (ValueError, RecursionError):
                parsed, canonical = None, body
            clean = _clean(body)
            if _clean(canonical) != canonical:
                clean = b"[REDACTED]"
            path = Path("model_" + kind + "s") / (call["call_id"] + ".json")
            with (self.root / path).open("xb") as stream:
                stream.write(clean)
            call[kind + "_file"] = path.as_posix()
            call[kind + "_bytes"] = len(body)
            call[kind + "_sha256"] = _digest(clean)
            call[kind + "_redacted"] = clean != body
            leak = clean != body or any(marker and json.dumps(marker)[1:-1].encode() in canonical
                                        for marker in self.forbidden)
            if kind == "request":
                if leak:
                    call["billing_unknown"] = False
                    raise InvalidCall("LEAKAGE")
                if self.max_request_bytes and len(body) > self.max_request_bytes:
                    raise BudgetExceeded("BLOCKED_BUDGET: request exceeds frozen limit")
                if self.budget:
                    self.budget.reserve(call["call_id"], self.worst)
                    call["reserved_micros"] = self.worst
            else:
                call["http_status"] = status
                if request_id:
                    call["provider_request_id"] = _clean(request_id.encode()).decode(errors="replace")
                call["response_truncated"] = len(body) > 65536
                if isinstance(parsed, dict) and clean == body:
                    call.update(agents.normalize_usage(parsed.get("usage"), self.schema))
                    call["returned_model"] = parsed.get("model")
                    call["usage"] = agents._token_usage(parsed, self.schema)
                    if substitute:
                        call.update(usage=None, usage_source="substitute", usage_complete=False)
                    call["billing_unknown"] = not substitute and (not call["usage_complete"] or bool(status and status >= 400))
                if leak:
                    raise InvalidCall("LEAKAGE")
            self._save(call)

        self._save(call)
        try:
            answer = agents.llm_chat(instructions, text, observe_http=observe,
                                     max_tokens=self.context["sampling"]["max_tokens"],
                                     no_redirect=not substitute, transport=self.transport)
            if self.expected and call["returned_model"] != self.expected:
                raise InvalidCall("MODEL_MISMATCH")
            return answer
        except InvalidCall as exc:
            call.update(error=str(exc), decision="invalid", verdict="INVALID")
            raise
        except BudgetExceeded:
            call.update(error="BLOCKED_BUDGET", decision="blocked", billing_unknown=False)
            raise
        except HTTPError as exc:
            call.update(error=f"HTTP_{exc.code}", decision="provider_error")
            raise
        except OSError as exc:
            timeout = isinstance(getattr(exc, "reason", exc), TimeoutError)
            call.update(error="TIMEOUT" if timeout else "NETWORK", decision="provider_error")
            raise
        except ValueError:
            call.update(error="INVALID_RESPONSE", decision="rejected")
            raise
        finally:
            call.update(ended_at=_stamp(), elapsed_seconds=monotonic() - started)
            self._save(call)

    def finish(self, call: dict):
        self._save(call)
        # Per-call JSON snapshots are authoritative, including interrupted attempts.
        with (self.root / "calls.jsonl").open("ab") as stream:
            stream.write((json.dumps(call, allow_nan=False) + "\n").encode())


def _invalid_number(_):
    raise ValueError("non-finite usage")
