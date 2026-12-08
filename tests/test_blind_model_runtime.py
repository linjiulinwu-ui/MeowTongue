from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from awlp.agents import llm_chat


class ModelUsageTests(unittest.TestCase):
    def test_provider_usage_is_preserved_and_missing_usage_is_not_estimated(self):
        observed = []
        usage = {"prompt_tokens": 37, "completion_tokens": 5, "total_tokens": 42}
        response = {"choices": [{"message": {"content": '{"say":null}'}}], "usage": usage}
        with patch.dict(os.environ, AWLP_LLM_URL="http://127.0.0.1/model", AWLP_LLM_MODEL="mock"), \
                patch("awlp.agents.urllib.request.urlopen", side_effect=[
                    BytesIO(json.dumps(response).encode()),
                    BytesIO(json.dumps({"choices": response["choices"]}).encode()),
                ]):
            self.assertEqual(llm_chat("system", "user", observe_usage=observed.append), '{"say":null}')
            self.assertEqual(llm_chat("system", "user", observe_usage=observed.append), '{"say":null}')
        self.assertEqual(observed, [usage, None])

    def test_endpoint_rejects_a_private_premise_then_recovers_without_sending_it(self):
        from experiments.blind_model_worker import EndpointModel

        denied = ["wet", "restricted_dye_tray"]
        allowed = ["wet", "sample_panel"]
        responses = iter([denied, allowed])
        sent_prompts = []

        def completion(request, *, timeout):
            sent_prompts.append(request.data.decode())
            act = {"act": "ask", "ask": allowed, "with": [next(responses)]}
            return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps({"say": act})}}]}).encode())

        card = {"intent": "Ask about sample_panel.", "facts": [{"id": "probe", "literal": allowed}],
                "withheld": [{"id": "secret_id", "literal": denied}]}
        with patch.dict(os.environ, AWLP_LLM_URL="http://127.0.0.1/model", AWLP_LLM_MODEL="mock"), \
                patch("awlp.agents.urllib.request.urlopen", side_effect=completion):
            policy = EndpointModel(card, {})
            self.assertEqual(policy([], {"definitions": [], "gloss": {}})["with"], [allowed])
        self.assertEqual(policy.metrics()["rejected_outputs"], 1)
        self.assertEqual([call["decision"] for call in policy.metrics()["calls"]], ["rejected", "accepted"])
        self.assertTrue(all("restricted_dye_tray" not in prompt and "secret_id" not in prompt for prompt in sent_prompts))

    def test_model_cli_fails_early_without_configuration(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, str(root / "experiments" / "run_blind_models.py"), "--n", "1"],
                                env={key: value for key, value in os.environ.items()
                                     if not key.startswith(("AWLP_LLM_", "AWLP_PEER_LLM_"))},
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertIn("configure AWLP_LLM_URL and AWLP_LLM_MODEL", result.stderr)
        self.assertFalse(result.stdout.strip())

    def test_both_endpoint_configurations_keep_credentials_separate(self):
        from experiments.run_blind_models import provider_settings

        config = {"AWLP_LLM_URL": "https://example.test/v1/chat/completions", "AWLP_LLM_MODEL": "model-a",
                  "AWLP_LLM_KEY": "example-a", "AWLP_PEER_LLM_URL": "http://127.0.0.1:8000/chat",
                  "AWLP_PEER_LLM_MODEL": "model-b", "AWLP_PEER_LLM_KEY": "example-b", "PATH": "test-path"}
        settings = provider_settings("model", config)
        self.assertEqual(settings["start"]["env"]["AWLP_LLM_KEY"], "example-a")
        self.assertEqual(settings["answer"]["env"]["AWLP_LLM_KEY"], "example-b")
        self.assertNotIn("AWLP_PEER_LLM_KEY", settings["answer"]["env"])
        self.assertNotIn("example-b", settings["start"]["env"].values())
        self.assertEqual(settings["answer"]["model"], "model-b")
        with self.assertRaisesRegex(ValueError, "AWLP_PEER_LLM_URL"):
            provider_settings("model", {key: value for key, value in config.items() if key != "AWLP_PEER_LLM_URL"})
