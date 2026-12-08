import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from awlp.agents import request, respond
from awlp.bench import experiment
from awlp.demo import station
from awlp.meow_compact import BRIEF, read_compact
from awlp.security import SQLiteReplayStore, seal, unseal


class IntegrationTests(unittest.TestCase):
    def test_wav_only_receiver(self):
        with tempfile.TemporaryDirectory() as tmp:
            tx, reply = Path(tmp, "a.wav"), Path(tmp, "b.wav")
            for x, expected in [(10, "accepted"), (-10, "rejected")]:
                msg = station("send", tx, "--x", x)
                self.assertEqual(station("receive", tx, "--reply", reply), msg)
                ack = station("receive", reply)
                self.assertEqual(ack["fields"], dict(context=msg["id"], state=expected))

    def test_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.check_output([sys.executable, "-m", "awlp.demo", "--no-browser", "--out", tmp])
            report = json.loads(out)
            self.assertTrue(report["success"])
            html = Path(report["report"]).read_text(encoding="utf8")
            document = json.loads(Path(report["json_report"]).read_text(encoding="utf-8"))
            self.assertEqual(document["carrier"], "brief-meow")
            self.assertEqual(document["metrics"]["sample_rate_hz"], 24000)
            self.assertEqual(document["wire"]["symbol_width"], 6)
            folder = Path(report["report"]).parent
            self.assertEqual(read_compact(folder / "received.wav", profile=BRIEF), document["original"])
            self.assertEqual(read_compact(folder / "reply.wav", profile=BRIEF), document["reply"])
            self.assertEqual(document["verdict"], "accepted")
            self.assertEqual(html.count("<audio controls"), 2)
            self.assertEqual(html.count('class="peak"'), 2)

    def test_demo_fsk_can_decode_a_rejected_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, "-m", "awlp.demo", "--no-browser", "--carrier", "fsk", "--x", "110", "--out", tmp]
            result = json.loads(subprocess.check_output(command))
            self.assertTrue(result["success"])
            report = json.loads(Path(result["json_report"]).read_text(encoding="utf-8"))
            self.assertEqual(report["verdict"], "rejected")
            self.assertEqual(report["metrics"]["sample_rate_hz"], 8000)
            self.assertEqual(report["wire"]["symbol_width"], 1)

    def test_demo_channel_failure_keeps_an_inspectable_received_waveform(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, "-m", "awlp.demo", "--no-browser", "--snr", "-30", "--seed", "42", "--out", tmp]
            failed = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(failed.returncode, 1)
            result = json.loads(failed.stdout)
            self.assertFalse(result["success"])
            report = json.loads(Path(result["json_report"]).read_text(encoding="utf-8"))
            self.assertIsNone(report["reply"])
            self.assertIn("解码失败", Path(result["report"]).read_text(encoding="utf-8"))
            self.assertTrue(Path(result["report"]).with_name("received.wav").is_file())

    def test_aead_and_persistent_replay(self):
        key = AESGCM.generate_key(bit_length=256)
        identity = b"device-A"
        resolve = {identity: key}.__getitem__
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "seen.db")
            store = SQLiteReplayStore(path)
            packet = seal(b"sample", identity, key)
            for bad in (packet[:-1] + bytes([packet[-1] ^ 1]), packet[:11] + bytes([packet[11]^1]) + packet[12:]):
                with self.assertRaises(InvalidTag):
                    unseal(bad, resolve, store)
            with self.assertRaises(KeyError):
                unseal(packet, {}.__getitem__, store)
            self.assertEqual(unseal(packet, resolve, store), b"sample")
            with self.assertRaisesRegex(ValueError, "replayed"):
                unseal(packet, resolve, SQLiteReplayStore(path))

    def test_llm_contract(self):
        with patch.dict(os.environ, AWLP_LLM_URL="http://localhost:8080/chat/completions", AWLP_LLM_MODEL="test"):
            with patch("awlp.agents.urllib.request.urlopen") as call:
                reply = MagicMock()
                call.return_value.__enter__.return_value = reply
                reply.read.return_value = b'{"choices":[{"message":{"content":"rejected"}}]}'
                self.assertEqual(respond(request(0, 0, 1), "llm")["fields"]["state"], "rejected")
                reply.read.return_value = b'{"choices":[{"message":{"content":"anything"}}]}'
                with self.assertRaises(ValueError):
                    respond(request(0, 0, 1), "llm")

    def test_clean_benchmark(self):
        result = experiment(dict(seed=7, trials=4, snr_db=[100], task_snr_db=100))
        self.assertEqual(result["B"][0]["bit_errors"], 0)
        for row in result["C"].values():
            self.assertEqual(row["correct"], 4)
