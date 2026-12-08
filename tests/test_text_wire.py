import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from awlp import codec, han_text, text_wire
from awlp.meow_compact import PROTECTED, RATE, RHYTHM, SHORT, TEXT_RAW, TEXT_ZLIB, _payload, compact_pcm, header_slots
from awlp.meow_live import LiveDecoder
from awlp.speech import MEDIA


def packet(text, **fields):
    return {"version": 1, "id": 3922846751, "kind": "data",
            "fields": {"media": MEDIA, "content": text, **fields}}


class CompactTextTests(unittest.TestCase):
    def test_both_encodings_preserve_context_and_unicode_without_normalization(self):
        original = packet("若門未開就等。🐈 Zoë / Zoe\u0308\r\n23 号", context=0)
        canonical = codec.encode(original)
        utf8, utf16 = text_wire.encode(original, canonical)
        self.assertEqual(utf8[:9], bytes.fromhex("01 e9d1e41f 00000000"))
        self.assertEqual(utf16[0], 3)
        for variant in (utf8, utf16):
            self.assertEqual(codec.encode(text_wire.decode(variant)), canonical)
            with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                text_wire.decode(variant[:-1] + bytes([variant[-1] ^ 1]))

    def test_checks_unicode_flags_and_context_length(self):
        utf8, _ = text_wire.encode(packet("A"), codec.encode(packet("A")))
        for flags in (8, text_wire.HAN | text_wire.UTF16):
            with self.assertRaisesRegex(ValueError, "flags"):
                text_wire.decode(bytes([flags]) + utf8[1:])
        with self.assertRaisesRegex(ValueError, "context"):
            text_wire.decode(bytes([1]) + utf8[1:])
        with self.assertRaises(UnicodeDecodeError):
            text_wire.decode(utf8[:5] + b"\xff" + utf8[-4:])

    def test_long_repeated_text_compresses_and_extensions_keep_the_original_format(self):
        original = packet("先确认三楼的门关着。" * 15)
        self.assertEqual(_payload(original, True, SHORT, False, True)[0], TEXT_ZLIB)
        for nonstandard in (packet("text", **{"x-language": "en"}), packet("text", media="text/csv")):
            self.assertEqual(_payload(nonstandard, True, SHORT, False, True),
                             _payload(nonstandard, True, SHORT, False, False))

    def test_cli_decodes_shorter_frame_without_sender_option(self):
        text = "不下雨就等我。"
        original = packet(text)
        mode, body = _payload(original, True, SHORT, False, True)
        self.assertEqual(mode, TEXT_RAW)
        self.assertEqual(body[0], text_wire.UTF16)
        command = [sys.executable, "-m", "awlp.meow"]
        with tempfile.TemporaryDirectory() as directory:
            old, new = (Path(directory, name) for name in ("legacy.wav", "compact.wav"))
            for path, extra in ((old, []), (new, ["--compact-text"])):
                subprocess.run([*command, "say", str(path), "--carrier", "short-meow", "--text", text,
                                *extra], check=True)
            self.assertLess(new.stat().st_size * 2, old.stat().st_size)
            decoded = subprocess.check_output([*command, "hear-text", str(new), "--carrier", "short-meow"])
            self.assertEqual(json.loads(decoded), {"text": text})
            scan = json.loads(subprocess.check_output([*command, "scan", str(new)]))
            self.assertEqual(scan["message"]["fields"]["content"], text)

    def test_live_protected_text_recovers_after_six_erased_calls(self):
        original = packet("门开了再进。🐈", context=23)
        raw = b"".join(compact_pcm(original, profile=PROTECTED, compact_text=True))
        samples = np.frombuffer(raw, dtype="<i2").copy()
        first = header_slots(PROTECTED) * PROTECTED.slot
        samples[first:first + 6 * PROTECTED.slot] = 0
        decoder = LiveDecoder(RATE)
        result = []
        for start in range(0, samples.size, 8192):
            result.extend(decoder.feed(samples[start:start + 8192]))
        self.assertEqual([frame.message for frame in result], [original])

    def test_han_byte_mapping_and_unicode_fallback(self):
        text = "A一猫한Ø🐈…\x00"
        encoded = bytes.fromhex("41 81 cc83 ed959c f5c398 f09f9088 bf 00")
        self.assertEqual(han_text.encode(text), encoded)
        self.assertEqual(han_text.decode(encoded), text)
        for invalid in (b"\xc0", b"\xdf\xff", b"\xf5\xc3", b"\xf5a\x80", b"\xf6",
                        b"\xe0\x82", b"\xed\xa0\x80", b"\xf4\x90\x80\x80"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                han_text.decode(invalid)

    def test_han_envelope_preserves_context_and_original_checksum(self):
        original = packet("先到門口等。🐈 Zoë / Zoe\u0308\r\n23", context=0)
        canonical = codec.encode(original)
        *_, variant = text_wire.encode(original, canonical, han=True)
        self.assertEqual(variant[0], text_wire.HAN | text_wire.CONTEXT)
        self.assertEqual(codec.encode(text_wire.decode(variant)), canonical)
        altered = variant[:9] + bytes([variant[9] ^ 1]) + variant[10:]
        with self.assertRaises(ValueError):
            text_wire.decode(altered)
        english = packet("Wait here by gate 27.")
        self.assertEqual(_payload(english, True, RHYTHM, False, True, han_text=True),
                         _payload(english, True, RHYTHM, False, True))

    def test_han_opt_in_is_shorter_and_decodes_in_live_mode(self):
        original = packet("不下雨就等我。", context=44)
        mode, body = _payload(original, True, RHYTHM, False, True, han_text=True)
        self.assertEqual((mode, body[0]), (TEXT_RAW, text_wire.HAN | text_wire.CONTEXT))
        old = b"".join(compact_pcm(original, profile=RHYTHM, compact_text=True))
        raw = b"".join(compact_pcm(original, profile=RHYTHM, han_text=True))
        self.assertLess(len(raw), len(old))
        decoder = LiveDecoder(RATE)
        result = []
        for chunk in np.array_split(np.frombuffer(raw, dtype="<i2"), 55):
            result.extend(decoder.feed(chunk))
        result.extend(decoder.finish())
        self.assertEqual([frame.message for frame in result], [original])
