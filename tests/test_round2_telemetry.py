"""Offline risk tests. No network calls, token estimates or model evidence."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from awlp.agents import normalize_usage
from experiments.blind_model_worker import EndpointModel
from experiments.round2.telemetry import Budget, BudgetExceeded, InvalidCall, Meter
from experiments.run_blind_models import _usage, provider_settings, summarize


class MeterTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        env = patch.dict(os.environ, AWLP_LLM_URL="https://example.invalid/chat",
                         AWLP_LLM_MODEL="mock", AWLP_LLM_KEY="NEVER_PERSIST")
        env.start()
        self.addCleanup(env.stop)
        self.ledger = Budget(self.root / "ledger.sqlite", 20)
        self.meter = Meter(self.root, case_id="x", cluster_id="x", pair="A-B", arm="J", role="start",
                           backend="model", budget=self.ledger, worst_micros=10, max_tokens=50, max_request_bytes=65536,
                           expected_model="mock", price_snapshot={"source": "test"}, forbidden=("canary",))

    def test_missing_peer_and_query_credentials(self):
        base = {"AWLP_LLM_URL": "https://example.invalid/chat", "AWLP_LLM_MODEL": "first"}
        with self.assertRaisesRegex(ValueError, "AWLP_PEER_LLM_URL"):
            provider_settings("model", base)
        with self.assertRaises(ValueError):
            provider_settings("model", dict(base, AWLP_PEER_LLM_URL="https://example.invalid/chat?key=x",
                                             AWLP_PEER_LLM_MODEL="second"))

    def test_exclusive_cache_and_nested_details(self):
        chat = dict(prompt_tokens=12, completion_tokens=4, total_tokens=16,
                    prompt_tokens_details=dict(cached_tokens=5, audio_tokens=4),
                    completion_tokens_details=dict(reasoning_tokens=2, audio_tokens=2))
        row = normalize_usage(chat)
        self.assertEqual((row["total_tokens"], row["audio_input_tokens"], row["reasoning_tokens"]), (16, 4, 2))
        exclusive = dict(input_tokens=5, output_tokens=4, cache_read_input_tokens=5, cache_creation_input_tokens=2)
        self.assertEqual(normalize_usage(exclusive, "exclusive_cache")["total_tokens"], 16)
        exclusive.pop("cache_creation_input_tokens")
        self.assertFalse(normalize_usage(exclusive, "exclusive_cache")["usage_complete"])
        for wrong in (dict(chat, total_tokens=20), dict(chat, prompt_tokens=True), dict(chat, completion_tokens=-1)):
            self.assertFalse(normalize_usage(wrong)["usage_complete"])

    def test_timeout_429_and_unreconciled_hold(self):
        with patch("awlp.agents.urllib.request.build_opener") as opener:
            send = opener.return_value.open
            send.side_effect = [HTTPError("url", 429, "denied", {"x-request-id": "trace"},
                                          BytesIO(b'{"error":"slow down"}')), TimeoutError("NEVER_PERSIST")]
            for exception, reason in [(HTTPError, "HTTP_429"), (TimeoutError, "TIMEOUT"),
                                      (BudgetExceeded, "BLOCKED_BUDGET")]:
                call = {}
                with self.assertRaises(exception):
                    self.meter.chat("system", "hello", call)
                self.meter.finish(call)
                self.assertEqual(call["error"], reason)
                if reason == "HTTP_429":
                    self.assertEqual(call["provider_request_id"], "trace")
                    self.assertEqual((self.root / call["response_file"]).read_bytes(), b'{"error":"slow down"}')
                if reason == "TIMEOUT":
                    self.assertTrue(call["billing_unknown"])
                    self.ledger.settle(call["call_id"], None)
            self.assertEqual(send.call_count, 2)
        self.assertNotIn("NEVER_PERSIST", (self.root / "calls.jsonl").read_text())

    def test_cap_breach_stops_even_after_reopen(self):
        self.ledger.reserve("first", 1)
        with self.assertRaises(BudgetExceeded):
            self.ledger.settle("first", 3)
        with self.assertRaises(BudgetExceeded):
            Budget(self.root / "ledger.sqlite", 20).reserve("second", 1)

    def test_rejected_raw_cost_and_missing_repair_usage(self):
        raw = {"prompt_tokens": 18, "completion_tokens": 3, "total_tokens": 21}
        card = {"intent": "ask", "facts": [], "withheld": []}
        policy = EndpointModel(card, {}, meter=self.meter)
        with patch("awlp.agents.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = [
                BytesIO(json.dumps({"model": "mock", "usage": raw,
                                    "choices": [{"message": {"content": "bad"}}]}).encode()),
                BytesIO(json.dumps({"model": "mock", "choices": [{"message": {"content": '{"say":null}'}}]}).encode())]
            self.assertIsNone(policy([], {"definitions": [], "gloss": {}}))
        first, second = [json.loads(line) for line in (self.root / "calls.jsonl").read_text().splitlines()]
        self.assertEqual((first["decision"], second["decision"]), ("rejected", "accepted"))
        self.assertEqual(first["raw_usage"], raw)
        self.assertTrue(second["billing_unknown"])
        self.assertTrue(second["repair"])
        for item in (first, second):
            for kind in ("request", "response"):
                data = (self.root / item[kind + "_file"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), item[kind + "_sha256"])
                self.assertNotIn(b"NEVER_PERSIST", data)
        total, coverage = _usage({"start": policy.metrics()})
        self.assertIsNone(total)
        self.assertEqual(coverage["known_lower_bound_tokens"], 21)

    def test_canary_and_secret_echo(self):
        with patch("awlp.agents.urllib.request.build_opener") as opener:
            with self.assertRaises(InvalidCall):
                self.meter.chat("system", "canary", {})
            opener.assert_not_called()
            opener.return_value.open.return_value = BytesIO(
                b'{"error":"https://example.invalid/chat Authorization: Bearer NEVER_PERSIST"}')
            with self.assertRaises(InvalidCall):
                self.meter.chat("system", "hello", {})
            for path in self.root.rglob("*.json"):
                self.assertNotIn(b"NEVER_PERSIST", path.read_bytes())
                self.assertNotIn(b"Authorization", path.read_bytes())
                self.assertNotIn(b"example.invalid", path.read_bytes())

    def test_failure_cost_in_success_denominator(self):
        calls = [{"usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}}]
        rows = [{"trial": {"gold": {"expected": "true"}}, "model_calls": {"start": {"calls": calls},
                 "answer": {"calls": calls}}, "pcm_verified": ok, "passed": ok, "rejected_outputs": 0}
                for ok in (False, True)]
        self.assertEqual(summarize(rows)["tokens_per_success"], 20)
        self.assertIsNone(summarize(rows[:1])["tokens_per_success"])

    def test_request_limit_and_wrong_model(self):
        with patch("awlp.agents.urllib.request.build_opener") as opener:
            blocked = {}
            with self.assertRaises(BudgetExceeded):
                self.meter.chat("system", "😀" * 6000, blocked)
            opener.assert_not_called()
            self.assertNotIn("reserved_micros", blocked)
            opener.return_value.open.return_value = BytesIO(
                b'{"model":"different","choices":[{"message":{"content":"ok"}}]}')
            call = {}
            with self.assertRaises(InvalidCall):
                self.meter.chat("system", "hello", call)
            self.assertEqual(call["verdict"], "INVALID")
            self.assertEqual(call["returned_model"], "different")

    def test_explicit_substitute_transport_never_receives_authorization(self):
        def local(request, *, timeout):
            self.assertFalse(request.has_header("Authorization"))
            return BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')

        args = dict(case_id="x", cluster_id="x", pair="AB", arm="M0", role="answer", backend="substitute")
        with self.assertRaises(ValueError):
            Meter(self.root, **args)
        meter = Meter(self.root, **args, transport=local)
        call = {}
        self.assertEqual(meter.chat("system", "hello", call), "ok")
        self.assertEqual(call["usage_source"], "substitute")
        self.assertIsNone(call["usage"])
        self.assertFalse(call["usage_complete"])

    def test_provider_view_strips_other_credentials(self):
        config = provider_settings("substitute", {"R2_B_KEY": "B", "AWLP_PEER_LLM_KEY": "B",
                                                  "OTHER_API_KEY": "B", "PATH": "keep"})
        for role in config.values():
            self.assertNotIn("B", role["env"].values())
            self.assertEqual(role["env"]["PATH"], "keep")
    def test_relay_failure_keeps_interrupted_worker_usage(self):
        from argparse import Namespace
        from experiments.blind_model_cases import build_cases
        from experiments.run_blind_models import _run_case

        case = build_cases(11, 1)[0]
        def relay(*args, capture_folder, **kwargs):
            self.assertEqual(capture_folder, self.root / case["id"])
            snapshots = self.root / "calls"
            snapshots.mkdir(exist_ok=True)
            record = {"call_id": "example", "role": "answer", "decision": "pending",
                      "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}}
            (snapshots / (case["id"] + "-example.json")).write_text(json.dumps(record))
            raise ValueError("PCM interrupted after response")

        args = Namespace(backend="substitute", carrier="brief-meow", timeout=10)
        row = _run_case(case, self.root, args, provider_settings("substitute", {}), relay, self.fail)
        self.assertFalse(row["passed"])
        self.assertFalse(row["pcm_verified"])
        self.assertEqual(row["model_tokens"]["total_tokens"], 14)

    def test_inflight_holds_serialize_across_connections(self):
        from concurrent.futures import ThreadPoolExecutor

        def compete(index):
            try:
                self.ledger.reserve(str(index), 8)
                return str(index)
            except BudgetExceeded:
                return None

        with ThreadPoolExecutor(max_workers=4) as workers:
            accepted = [item for item in workers.map(compete, range(6)) if item is not None]
        self.assertEqual(len(accepted), 2)
        self.ledger.settle(accepted[0], 4)
        self.ledger.reserve("after invoice", 8)
        with self.assertRaises(BudgetExceeded):
            self.ledger.reserve("one too many", 1)
