"""Stage the reviewed AWLP sources as a local, GitHub-ready source archive."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cat_pinyin import ROOT, SOURCE, dictionary_font


ROOT_FILES = (
    ".gitattributes", ".gitignore", "CHANGELOG.md", "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md", "LICENSE", "SECURITY.md", "SPECIFICATION.md", "TEST_REPORT.md", "pyproject.toml",
)
# Include fixture reports used by tests and the evidence for the public examples.
REPORTS = (
    "coverage-dev60.json", "compact-open-dev32.json", "ai-cat-exchange-dev113.json",
    "meowscript-dev61.json", "cat-dictionary-logic-binary-dev113.json",
    "cat-keyboard-dev113.json", "cat-pinyin-clean-dev113.json", "cat-pinyin-dev113.json",
    "cat-sdk-dev113.json",
    "facility-exchange-dev78.json", "question-exchanges-dev86.json", "reason-exchanges-dev91.json",
    "procedure-exchanges-dev93.json", "commitment-exchanges-dev94.json", "polarity-order-exchanges-dev96.json",
    "scoped-evidence-exchanges-dev98.json", "operational-exchanges-dev100.json",
    "operational-shared-words-dev100.json", "contextual-exchanges-dev104.json",
    "scenario-exchanges-dev105.json", "final-logic-exchanges-dev106.json",
)


def sources() -> dict[str, bytes]:
    files = {name: (ROOT / name).read_bytes() for name in ROOT_FILES}
    for dirname in ("src", "tests", "docs", "examples", "data", "sdk", ".github", "experiments/assets"):
        for path in (ROOT / dirname).rglob("*"):
            if path.is_file() and not any(part in {"__pycache__", ".DS_Store"} or part.endswith(".egg-info")
                                          for part in path.relative_to(ROOT).parts):
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for path in (ROOT / "experiments").iterdir():
        if path.is_file():
            files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    for name in REPORTS:
        path = ROOT / "experiments/results" / name
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    # Keep existing documentation links to checked-in JSON evidence usable.
    results_dir = ROOT / "experiments/results"
    for name, content in tuple(files.items()):
        if not name.endswith(".md"):
            continue
        for link in re.findall(r"\]\(([^()]+\.json)(?:#[^()]*)?\)", content.decode("utf-8-sig")):
            if "://" in link:
                continue
            path = (ROOT / name).parent.joinpath(link).resolve()
            if path.parent == results_dir and path.is_file():
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    files[SOURCE.relative_to(ROOT).as_posix()] = source = SOURCE.read_bytes()
    book = json.loads(source)
    font = dictionary_font(book).read_bytes()
    if sha256(font).hexdigest() != book["font_sha256"]:
        raise ValueError("Cat Dictionary font differs from the reviewed source")
    files[f"data/cat-dictionary/{book['font_name']}"] = font
    files["README.md"] = files.pop("docs/GITHUB-README.md", (ROOT / "README.md").read_bytes())
    files["MANIFEST.in"] = (
        "include README.md LICENSE\n"
        "graft .github\ngraft docs\ngraft examples\ngraft data\ngraft experiments\ngraft sdk\ngraft tests\n"
        "global-exclude *.py[cod]\n"
    ).encode()
    return files


def run(output: Path) -> None:
    files = sources()
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w") as archive:
        for name, content in sorted(files.items()):
            if len(content) >= 100_000_000:
                raise ValueError(f"Source file is too large for a standard GitHub repository: {name}")
            archive.writestr(ZipInfo(f"awlp-cat-language/{name}"), content, compress_type=ZIP_DEFLATED)
    print(f"{len(files)} source files; {output.stat().st_size} bytes; SHA-256 {sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "runs/github/awlp-cat-language-source.zip")
    run(parser.parse_args().out)
