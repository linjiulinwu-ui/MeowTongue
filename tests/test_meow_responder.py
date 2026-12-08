from io import BytesIO, StringIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_dialogue import Initiator
from awlp.meow_compact import PROTECTED, RATE, SHORT, compact_pcm
from awlp.meow_input import iter_pcm, respond_microphone, respond_pcm

WORDS = Path(__file__).resolve().parents[1] / "examples/logic/everyday-lexicon.json"


class MeowResponderTests(unittest.TestCase):
    def setUp(self):
        lexicon = Lexicon.read(WORDS)
        self.client = Initiator(lexicon, "A")
        self.knowledge = Language({}, lexicon=lexicon)

    def test_pcm_responder_ignores_echo_and_repeats_exact_reply(self):
        hello = self.client.hello()
        echo = {"version": 1, "id": 90, "kind": "ack", "fields": {"context": 41, "state": "true"}}
        request = b"".join(compact_pcm(hello, profile=PROTECTED))
        source = BytesIO(b"".join(compact_pcm(echo, profile=SHORT)) + request + request)
        output = BytesIO()
        respond_pcm(source, output, RATE, self.knowledge)
        decoded = list(iter_pcm(BytesIO(output.getvalue()), RATE))
        self.assertEqual([frame.carrier for frame in decoded], ["protected-meow", "protected-meow"])
        self.assertEqual(decoded[0].message, decoded[1].message)
        self.assertEqual(self.client.receive(decoded[0].message)["fields"]["state"], "ready")

    def test_device_transport_pauses_capture_during_reply(self):
        pcm = b"".join(compact_pcm(self.client.hello(), profile=SHORT))
        input_bytes, output = BytesIO(pcm), BytesIO()
        events = []
        test = self

        class Microphone:
            paused = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, frames):
                test.assertFalse(self.paused)
                data = input_bytes.read(frames * 2)
                if not data:
                    raise KeyboardInterrupt
                return data, False

            def stop(self):
                self.paused = True
                events.append("stop")

            def start(self):
                self.paused = False
                events.append("start")

        mic = Microphone()

        class Speaker:
            def __enter__(self):
                test.assertTrue(mic.paused)
                events.append("play")
                return self

            def __exit__(self, *args):
                events.append("drained")

            def write(self, block):
                test.assertTrue(mic.paused)
                output.write(block)
                return False

        module = SimpleNamespace(
            RawInputStream=lambda **_: mic, RawOutputStream=lambda **_: Speaker(),
            PortAudioError=OSError, query_devices=lambda *args: {"default_samplerate": RATE},
        )
        with patch.dict(sys.modules, sounddevice=module):
            respond_microphone(self.knowledge, StringIO(), None, None, None)
        self.assertEqual(events, ["stop", "play", "drained", "start"])
        decoded, = list(iter_pcm(BytesIO(output.getvalue()), RATE))
        self.assertEqual(self.client.receive(decoded.message)["fields"]["state"], "ready")
