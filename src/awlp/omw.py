"""Import pinned Open Multilingual Wordnet releases through exact CILI links."""
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
import re
import sqlite3
import tarfile
from typing import BinaryIO
import unicodedata
import xml.etree.ElementTree as ET

VERSION = "2.0"


@dataclass(frozen=True)
class Source:
    language: str
    package: str
    sha256: str

    @property
    def url(self) -> str:
        return f"https://github.com/omwn/omw-data/releases/download/v{VERSION}/{self.package}-{VERSION}.tar.xz"


SOURCES = (
    Source("cmn-Hans", "omw-cmn", "7d07af60a6ced0cedc4ca114d0b60a796d3f138df0f3be21f6322e53d004e91c"),
    Source("ja", "omw-ja", "dd9d1ee444d5877298083706f011fde4159f3e10cfe48b95f1c334a2a385af44"),
    Source("es", "omw-es", "d8450d42885cd51f3db39fe64219a7a003eeb432b4caa00428285fe6ab224303"),
)
ILI = re.compile(r"i[0-9]+")


def lookup_key(label: str) -> str:
    return unicodedata.normalize("NFC", label.casefold())


def entries(stream: BinaryIO, package: str, version: str,
            language: str | None = None) -> Iterator[ET.Element]:
    """Read entries and synsets in a single lexicon while releasing consumed XML."""
    lexicon = None
    for event, element in ET.iterparse(stream, events=("start", "end")):
        if element.tag == "Lexicon" and event == "start":
            if (lexicon is not None or element.get("id") != package or element.get("version") != version
                    or (language is not None and element.get("language") != language)):
                raise ValueError(f"expected the {package} {version} lexicon")
            lexicon = element
        if event == "end" and element.tag in ("LexicalEntry", "Synset"):
            if lexicon is None:
                raise ValueError("missing lexicon")
            yield element
            lexicon.remove(element)
    if lexicon is None:
        raise ValueError("missing lexicon")


def _join_source(stream: BinaryIO, source: Source, db: sqlite3.Connection) -> dict:
    db.execute("create temp table omw_term (label text, key text, own text, primary key(label, key, own)) without rowid")
    db.execute("create temp table omw_ili (own text primary key, ili text not null)")
    for element in entries(stream, source.package, VERSION, source.language):
        if element.tag == "LexicalEntry":
            lemma = element.find("Lemma")
            if lemma is None or not (label := lemma.get("writtenForm")):
                raise ValueError("missing multilingual lemma spelling")
            key = lookup_key(label)
            db.executemany("insert or ignore into omw_term values (?, ?, ?)",
                           ((label, key, sense.attrib["synset"]) for sense in element.findall("Sense")))
        elif ILI.fullmatch(ili := element.get("ili", "")):
            db.execute("insert into omw_ili values (?, ?)", (element.attrib["id"], ili))
    joined = "from omw_term t join omw_ili using(own) join interlingual using(ili)"
    stats = {"source_pairs": db.execute("select count(*) from omw_term").fetchone()[0],
             "mapped_source_pairs": db.execute("select count(*) from (select distinct t.label, t.own " + joined + ")")
                                      .fetchone()[0]}
    db.execute("insert or ignore into localized select ?, t.key, t.label, interlingual.id " + joined,
               (source.language,))
    terms, senses, pairs = db.execute(
        "select count(distinct term), count(distinct id), count(*) from localized where language=?",
        (source.language,),
    ).fetchone()
    if not pairs:
        raise ValueError(f"no English concepts matched {source.package}")
    db.execute("drop table omw_term")
    db.execute("drop table omw_ili")
    return {"language": source.language, "package": source.package, "version": VERSION,
            "sha256": source.sha256, "source_url": source.url, "lemmas": terms, "concepts": senses,
            "lemma_concept_pairs": pairs, **stats}


def import_sources(paths: Sequence[Path], db: sqlite3.Connection) -> list[dict]:
    """Read only the expected XML file inside each checksum-verified archive."""
    imported = set()
    results = []
    by_digest = {source.sha256: source for source in SOURCES}
    for path in paths:
        with path.open("rb") as original:
            digest = file_digest(original, "sha256").hexdigest()
            if digest not in by_digest:
                raise ValueError(f"unrecognized OMW {VERSION} source SHA-256: {path.name}")
            source = by_digest[digest]
            if source.language in imported:
                raise ValueError(f"duplicate OMW language: {source.language}")
            original.seek(0)
            with tarfile.open(fileobj=original, mode="r:xz") as archive:
                entry = archive.getmember(f"{source.package}/{source.package}.xml")
                if not entry.isfile():
                    raise ValueError("expected a regular XML archive member")
                stream = archive.extractfile(entry)
                assert stream is not None
                with stream:
                    results.append(_join_source(stream, source, db))
        db.execute("insert into omw_source values (?, ?, ?)", (source.language, source.package, digest))
        imported.add(source.language)
    return results
