import itertools
from pathlib import Path
import struct
import tempfile
import unittest
import wave
import zlib

import msgspec
import numpy as np

from awlp import decode, encode
from awlp.agents import request, respond
from awlp.codec import MAGIC
from awlp.modem import demodulate, modulate, noisy, read_wav, write_wav


class SemanticTests(unittest.TestCase):
    def test_golden(self):
        msg = dict(version=1, kind="close", id=1, fields={})
        self.assertEqual(encode(msg).hex(), "415701930102903ff565f7")
        self.assertEqual(decode(bytes.fromhex("415701930102903ff565f7")), msg)

    def test_every_kind(self):
        examples = dict(hello=dict(sender="a", versions=[1]), open=dict(sender="a"),
                        close={}, fact=dict(subject="sky", value=True), request=dict(action="verify"),
                        ack=dict(context=7, state="done"), status=dict(state="idle"),
                        error=dict(detail="bad task"), data=dict(media="text/plain", content="数据"))
        for kind, fields in examples.items():
            with self.subTest(kind=kind):
                m = dict(version=1, id=0, kind=kind, fields=fields)
                self.assertEqual(decode(encode(m)), m)

    def test_composition_and_order(self):
        m = request(-4, 0, 1, 9)
        m["fields"]["x-lab"] = {"β": [None, 0.125, "空"], "a": True}
        expected = encode(m)
        m["fields"] = dict(reversed(list(m["fields"].items())))
        m["fields"]["x-lab"] = dict(reversed(list(m["fields"]["x-lab"].items())))
        self.assertEqual(encode(m), expected)
        self.assertEqual(decode(expected), m)

    def test_invalid_fields(self):
        for key, value in [("confidence", float("nan")), ("confidence", False), ("x", 0.5),
                           ("context", -1), ("unknown", True), ("x-array", [float("inf")]),
                           ("content", "a"*8192), ("versions", [])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                m = request(0, 0, 0)
                m["fields"][key] = value
                encode(m)

    def test_version_and_crc(self):
        f = encode(request(32, 56, .93))
        for bad in (b"", f[:-1], f + b"x", b"AW\x02" + f[3:], f[:6]+bytes([f[6]^1])+f[7:]):
            with self.assertRaises(ValueError):
                decode(bad)

    def test_noncanonical(self):
        for obj in ([0, -1, []], [0, 2, [[2, 1], [2, 1]]], [0, 2, [[3, 0], [2, 1]]]):
            body = MAGIC + msgspec.msgpack.encode(obj)
            with self.assertRaises(ValueError):
                decode(body + struct.pack(">I", zlib.crc32(body)))

    def test_application_boundaries(self):
        for x, y, c in itertools.product((-1, 0, 99, 100), (0, 100), (.79, .80)):
            m = request(x, y, c, 42)
            reply = respond(decode(encode(m)))
            self.assertEqual(reply["fields"]["context"], 42)
            self.assertEqual(reply["fields"]["state"] == "accepted", x in (0, 99) and y == 0 and c >= .8)
        self.assertEqual(respond(dict(kind="close", id=0, fields={}))["kind"], "error")


class ModemTests(unittest.TestCase):
    def test_bytes_and_noise(self):
        data = bytes(range(256))
        samples = modulate(data)
        for pcm in (samples, noisy(samples, 12, np.random.default_rng(9))):
            self.assertEqual(demodulate(pcm), data)
        damaged = noisy(samples, -12, np.random.default_rng(9))
        self.assertNotEqual(demodulate(damaged), data)

    def test_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "packet.wav")
            samples = modulate(b"\x00\xff")
            write_wav(path, samples)
            np.testing.assert_array_equal(read_wav(path), samples)
            path.write_bytes(path.read_bytes()[:-2])
            with self.assertRaises(ValueError):
                read_wav(path)
            with wave.open(str(path), "wb") as f:
                f.setparams((2, 2, 8000, 0, "NONE", ""))
                f.writeframes(samples.tobytes())
            with self.assertRaises(ValueError):
                read_wav(path)

    def test_partial_symbol(self):
        with self.assertRaises(ValueError):
            demodulate(modulate(b"x")[1:])
