"""Verify the extracted ZIP as an App would consume it."""

from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json
import subprocess

from playwright.sync_api import sync_playwright

from build_cat_sdk import ARCHIVE, NAME, SOURCE_SDK, json_bytes
from cat_dictionary_binary import Codebook
from cat_pinyin import BASES, ROOT, SOURCE, clips, render, spelling
from cat_pinyin_spectrum import prepare


def reference():
    source = json.loads(SOURCE.read_bytes())
    codebook = Codebook(source["entries"])
    voices, _, _ = prepare(ROOT / "experiments/assets", BASES, clips())
    by_glyph = {row["character"]: spelling(row["index"]) for row in source["entries"]}
    texts = [row["character"] for row in source["entries"]] + [row["spelling"] for row in source["words"]]
    rows = []
    for text in texts:
        reading = " ".join(by_glyph[glyph] for glyph in text)
        rows.append([text, codebook.encode(text), codebook.pack(text).hex(),
                     sha256(render(reading, voices)).hexdigest()])
    # Golden bytes from the previously reviewed five-glyph example.
    occupied = {row["index"]: row["character"] for row in source["entries"]}
    example = codebook.pack("".join(occupied[index] for index in (2, 1, 9, 49, 38)))
    assert example.hex() == "0010000080300250"
    return {"rows": rows, "example": example.hex()}


def verify():
    expected = reference()
    output = ARCHIVE.parent
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        modules = root / "node_modules"
        package = modules / NAME
        with ZipFile(ARCHIVE) as archive:
            manifest = json.loads(archive.read(f"{NAME}/manifest.json"))
            assert len(archive.namelist()) == len(manifest["files"]) + 1
            assert set(archive.namelist()) == {f"{NAME}/{name}" for name in (*manifest["files"], "manifest.json")}
            for name, spec in manifest["files"].items():
                data = archive.read(f"{NAME}/{name}")
                assert len(data) == spec["bytes"] and sha256(data).hexdigest() == spec["sha256"]
                path = package / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        fixture = root / "reference.json"
        fixture.write_bytes(json_bytes(expected))
        runner = root / "verify.mjs"
        runner.write_bytes((SOURCE_SDK / "verify.mjs").read_bytes())
        subprocess.run(["node", str(runner), str(fixture)], check=True)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(offline=True, accept_downloads=True, viewport={"width": 1000, "height": 750})
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto((package / "example.html").as_uri())
            page.locator(".candidate").first.click()
            assert len(page.locator("#sentence").inner_text()) == 2
            page.locator("#sample").click()
            assert len(page.locator("#sentence").inner_text()) == 5
            assert page.evaluate("document.fonts.load('24px AWLP Cat Dictionary', '\\ue800').then(f => f.length)") == 1
            with page.expect_download() as action:
                page.locator("#binary").click()
            assert action.value.path().read_bytes().hex() == expected["example"]
            page.locator("#play").click()
            page.wait_for_function("document.querySelector('audio').readyState >= 1")
            assert page.locator("audio").evaluate("(audio) => audio.duration") > 0
            page.screenshot(path=output / "preview.png")
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            chromium = browser.version
            browser.close()
    report = {"version": manifest["info"]["dictionaryVersion"], "sdk_version": manifest["info"]["sdkVersion"],
              "date": date.today().isoformat(), "seed": None, "model": "deterministic Python reference and JS runtime",
              "model_tokens": None, "environment": {"PYTHONPATH": "src;."},
              "commands": ["python -X utf8 experiments/build_cat_sdk.py", "python -X utf8 experiments/verify_cat_sdk.py"],
              "archive": {"name": ARCHIVE.name, "sha256": sha256(ARCHIVE.read_bytes()).hexdigest(),
                          "bytes": ARCHIVE.stat().st_size, "validated_payload_files": len(manifest["files"])},
              "node": {"version": subprocess.check_output(["node", "--version"], text=True).strip(),
                       "entrypoints": ["ESM", "CommonJS"], "bit_pack_and_pcm_comparisons": len(expected["rows"])},
              "chromium": {"version": chromium, "offline": True, "font_loaded": True, "playback_loaded": True,
                           "example_hex": expected["example"], "example_serialized_bytes": len(expected["example"]) // 2,
                           "example_glyphs": 5}}
    (output / "audit.json").write_bytes(json_bytes(report))
    print("Chromium offline: selected glyphs, embedded font, playback, and exact .bin download")


if __name__ == "__main__":
    verify()
