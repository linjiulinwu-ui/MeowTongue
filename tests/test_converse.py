from collections import deque
from contextlib import nullcontext
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from awlp.converse import converse, microphone_link
from awlp.intent import IntentLanguage
from awlp.lexicon import Lexicon
from awlp.logic import Language
from awlp.logic_dialogue import Initiator, Responder
from awlp.meow_compact import COMPACT_PROFILES, CapturedFrame, RATE, SHORT, compact_pcm
from awlp.meow_input import iter_pcm

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "logic"


class ConverseTests(unittest.TestCase):
    def setUp(self):
        words = Lexicon.read(EXAMPLES / "everyday-lexicon.json")
        self.public = IntentLanguage.read(words, EXAMPLES / "public-language.json")
        domains = {"places": self.public.domains["places"]}
        self.client = Initiator(words, "A", domains=domains)
        self.peer = Responder(Language({"domains": domains}, lexicon=words))

    def test_timeout_preserves_pcm_for_retry_and_ambiguous_input_is_local(self):
        commands = StringIO("/open\n有没有地点关闭了？\n/retry\n样品在实验室吗？\n有没有地点关闭了？\n/close\n")
        output = StringIO()
        transmissions, returned = [], []
        inbox = deque()

        def send(blocks):
            pcm = b"".join(blocks)
            transmissions.append(pcm)
            request, = iter_pcm(BytesIO(pcm), RATE)
            reply = self.peer.receive(request.message)
            returned.append(reply)
            if len(transmissions) > 1:
                inbox.append(CapturedFrame(0, 0, "short-meow", reply))

        def receive(_):
            return inbox.popleft() if inbox else None

        self.assertTrue(converse(self.public, self.client, commands, output, send, receive,
                                 profile=SHORT, timeout=10))
        self.assertEqual(len(transmissions), 4)
        self.assertEqual(transmissions[0], transmissions[1])
        self.assertEqual(returned[0], returned[1])
        events = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([event["event"] for event in events],
                         ["send", "timeout", "command-error", "send", "reply", "clarify",
                          "send", "reply", "send", "reply"])
        self.assertEqual([event["message"]["fields"]["state"] for event in events if event["event"] == "reply"],
                         ["ready", "unknown", "closed"])

    def test_automatic_retry_limit_preserves_the_request_for_manual_retry(self):
        commands = StringIO("/open\n/retry\n/close\n")
        output = StringIO()
        transmissions, received_deadlines = [], []
        inbox = deque()
        clock = 0

        def send(blocks):
            nonlocal clock
            clock += 30
            pcm = b"".join(blocks)
            transmissions.append(pcm)
            if len(transmissions) >= 3:
                request, = iter_pcm(BytesIO(pcm), RATE)
                inbox.append(CapturedFrame(0, 0, "short-meow", self.peer.receive(request.message)))

        def receive(deadline):
            nonlocal clock
            self.assertEqual(deadline, clock + 5)
            received_deadlines.append(deadline)
            if inbox:
                return inbox.popleft()
            clock = deadline
            return None

        with patch("awlp.converse.monotonic", side_effect=lambda: clock):
            self.assertTrue(converse(self.public, self.client, commands, output, send, receive,
                                     profile=SHORT, timeout=5, retries=1))
        self.assertEqual(received_deadlines, [35, 70, 105, 135])
        self.assertEqual(transmissions[:3], [transmissions[0]] * 3)
        events = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([event["event"] for event in events],
                         ["send", "timeout", "retry", "send", "timeout", "send", "reply", "send", "reply"])
        self.assertEqual(events[2]["attempt"], 2)

    def test_a_matched_error_ends_attempts(self):
        peer = Responder(Language({}))
        output = StringIO()
        inbox = deque()

        def send(blocks):
            request, = iter_pcm(BytesIO(b"".join(blocks)), RATE)
            inbox.append(CapturedFrame(0, 0, "short-meow", peer.receive(request.message)))

        self.assertTrue(converse(self.public, self.client, StringIO("/open\n"), output, send,
                                 lambda _: inbox.popleft(), profile=SHORT, timeout=5, retries=2))
        events = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([event["event"] for event in events], ["send", "reply"])
        self.assertEqual(events[1]["message"]["fields"]["detail"], "lexicon-required")

    def test_only_grounded_referent_from_the_matched_answer_can_be_sent(self):
        domains = {"places": self.public.domains["places"]}
        facts = [{"id": place, "literal": ["not", ["located", "sample", place]]}
                 for place in domains["places"] if place != "lab"]
        facts.append({"id": "open", "literal": ["not", ["closed", "lab"]]})
        peer = Responder(Language({"domains": domains, "facts": facts}, lexicon=self.client.lexicon))
        commands = StringIO('/open\n样品在哪里？\n那里没有关闭吗？\n'
                            '/supply [["located", "sample", "lab"]]\n那里没有关闭吗？\n/close\n')
        output = StringIO()
        inbox = deque()
        requests = []
        answers = []

        def send(blocks):
            request, = iter_pcm(BytesIO(b"".join(blocks)), RATE)
            requests.append(request.message)
            reply = peer.receive(request.message)
            frame, = iter_pcm(BytesIO(b"".join(compact_pcm(reply, profile=SHORT))), RATE)
            if len(answers) == 2:
                inbox.append(answers[-1])  # delayed copy of the incomplete answer
            answers.append(frame)
            inbox.append(frame)

        self.assertTrue(converse(self.public, self.client, commands, output, send, lambda _: inbox.popleft(),
                                 profile=SHORT, timeout=20, delta=True))
        events = list(map(json.loads, output.getvalue().splitlines()))
        prompts = [event for event in events if event["event"] == "clarify"]
        self.assertEqual(len(prompts), 1)
        self.assertEqual([option["id"] for option in prompts[0]["options"]], ["lab"])
        self.assertEqual(len(requests), 5)
        self.assertEqual(requests[3]["fields"]["context"], answers[2].message["id"])
        self.assertEqual(requests[3]["fields"]["value"]["ask"], ["not", ["closed", "lab"]])
        self.assertEqual(answers[3].message["fields"]["state"], "true")

    def test_microphone_sender_resumes_input_after_playback(self):
        test = self
        events = []
        sent = bytearray()
        received = BytesIO()

        class Microphone:
            paused = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def stop(self):
                self.paused = True
                events.append("stop")

            def start(self):
                self.paused = False
                events.append("start")

            def read(self, frames):
                test.assertFalse(self.paused)
                block = received.read(frames * 2)
                test.assertTrue(block, "the reply should decode before simulated input ends")
                return block, False

        mic = Microphone()

        class Speaker:
            def __enter__(self):
                test.assertTrue(mic.paused)
                events.append("play")
                return self

            def __exit__(self, *args):
                request, = iter_pcm(BytesIO(sent), RATE)
                received.write(b"".join(compact_pcm(test.peer.receive(request.message), profile=SHORT)))
                received.seek(0)
                events.append("drained")

            def write(self, block):
                test.assertTrue(mic.paused)
                sent.extend(block)
                return False

        module = SimpleNamespace(RawInputStream=lambda **_: mic, RawOutputStream=lambda **_: Speaker(),
                                 PortAudioError=OSError)
        output = StringIO()
        with patch.dict(sys.modules, sounddevice=module):
            with microphone_link(None, None, RATE, StringIO()) as (send, receive):
                self.assertTrue(converse(self.public, self.client, StringIO("/open\n"), output,
                                         send, receive, profile=SHORT, timeout=0))
        self.assertEqual(events, ["stop", "play", "drained", "start"])
        self.assertEqual(json.loads(output.getvalue().splitlines()[-1])["message"]["fields"]["state"],
                         "ready")

    def test_microphone_link_outputs_exact_frame_at_the_speakers_native_rate(self):
        native_rate = 48000
        packet = {"version": 1, "id": 20, "kind": "close", "fields": {}}
        blocks = list(compact_pcm(packet, profile=COMPACT_PROFILES["brief-meow"]))
        pcm = bytearray()
        events = []
        microphone = Mock()
        microphone.stop.side_effect = lambda: events.append("stop")
        microphone.start.side_effect = lambda: events.append("start")

        def check_output(**settings):
            if settings["samplerate"] == RATE:
                raise OSError("speaker requires 48 kHz")

        def play(block):
            self.assertEqual(events, ["stop", "guard"])
            pcm.extend(block)
            return False

        device = SimpleNamespace(PortAudioError=OSError,
                                 check_output_settings=Mock(side_effect=check_output),
                                 query_devices=Mock(return_value={"default_samplerate": native_rate}),
                                 RawOutputStream=Mock(return_value=nullcontext(SimpleNamespace(write=play))))
        with patch("awlp.converse._audio_input", return_value=nullcontext((device, microphone, Mock(), 100))), \
                patch("awlp.meow_input.sleep", side_effect=lambda _: events.append("guard")) as guard:
            with microphone_link("3", "4", RATE, StringIO(), turnaround=0.25, auto_output_rate=True) as (send, _):
                send(blocks)
        device.query_devices.assert_called_once_with(4, "output")
        self.assertEqual([call.kwargs["samplerate"] for call in device.check_output_settings.call_args_list],
                         [RATE, native_rate])
        device.RawOutputStream.assert_called_once_with(device=4, channels=1, dtype="int16", samplerate=native_rate)
        guard.assert_called_once_with(0.25)
        self.assertEqual(events, ["stop", "guard", "start"])
        self.assertEqual(len(pcm), 2 * sum(map(len, blocks)))
        self.assertEqual([frame.message for frame in iter_pcm(BytesIO(pcm), native_rate)], [packet])
