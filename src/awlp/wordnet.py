"""Query a pinned English taxonomy with optional cross-language Wordnet data."""
import argparse
from collections import deque
from collections.abc import Sequence
from contextlib import closing
from functools import lru_cache
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import secrets
import sqlite3
import tarfile
import tempfile
import xml.etree.ElementTree as ET

from .logic import Atom, Proof
from . import omw

EDITION = "2025"
SOURCE_URL = "https://en-word.net/downloads/english-wordnet-2025.xml.gz"
SOURCE_SHA256 = "9ca6d1dcb75f822fdd66617f7d9da48142ace38dd544d6ad5e2feca1674ad3fe"

SCHEMA = """
create table metadata(key text primary key, value text not null);
create table concept(id text primary key, pos text not null, definition text not null);
create table spelling(term text not null, label text not null, id text not null,
                      primary key(term, label, id)) without rowid;
create table parent(child text not null, parent text not null, primary key(child, parent)) without rowid;
create index spelling_by_concept on spelling(id, label);
create table interlingual(ili text not null, id text not null, primary key(ili, id)) without rowid;
create table omw_source(language text primary key, package text not null, sha256 text not null);
create table localized(language text not null, term text not null, label text not null, id text not null,
                       primary key(language, term, label, id)) without rowid;
create index localized_by_concept on localized(language, id, label);
"""


def _fill(source: Path, db: sqlite3.Connection) -> None:
    with gzip.open(source, "rb") as stream:
        for element in omw.entries(stream, "oewn", EDITION):
            if element.tag == "LexicalEntry":
                lemma = element.find("Lemma")
                if lemma is None:
                    raise ValueError("missing lemma")
                label = lemma.attrib["writtenForm"]
                db.executemany("insert or ignore into spelling values (?, ?, ?)",
                               ((label.casefold(), label, sense.attrib["synset"])
                                for sense in element.findall("Sense")))
            elif element.tag == "Synset":
                ident = element.attrib["id"]
                db.execute("insert into concept values (?, ?, ?)",
                           (ident, element.attrib["partOfSpeech"], element.findtext("Definition", "")))
                db.executemany("insert or ignore into parent values (?, ?)",
                               ((ident, relation.attrib["target"]) for relation in element.findall("SynsetRelation")
                                if relation.get("relType") == "hypernym"))
                if omw.ILI.fullmatch(ili := element.get("ili", "")):
                    db.execute("insert into interlingual values (?, ?)", (ili, ident))
    if not db.execute("select 1 from concept limit 1").fetchone():
        raise ValueError("empty Open English WordNet")


def _statistics(db: sqlite3.Connection) -> dict:
    return {key: db.execute(query).fetchone()[0] for key, query in {
        "concepts": "select count(*) from concept",
        "lemmas": "select count(distinct term) from spelling",
        "lemma_concept_pairs": "select count(*) from spelling",
        "hypernym_edges": "select count(*) from parent",
    }.items()}


def build(source: Path, destination: Path, *, overlays: Sequence[Path] = ()) -> dict:
    """Index the pinned release without installing third-party Python dependencies."""
    with source.open("rb") as original:
        digest = file_digest(original, "sha256").hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError("WordNet source checksum differs from the pinned 2025 release")
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder) / "wordnet.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(SCHEMA)
            db.executemany("insert into metadata values (?, ?)",
                           [("edition", EDITION), ("source_sha256", digest)])
            _fill(source, db)
            localized = omw.import_sources(overlays, db)
            stats = _statistics(db)
        path.rename(destination)
    result = {"edition": EDITION, "source_url": SOURCE_URL, "source_sha256": digest, **stats}
    if localized:
        result["overlays"] = localized
    return result


class WordNet:
    """Look up word senses and provide positive evidence for oewn_kind_of/2."""

    def __init__(self, database: Path) -> None:
        self._db = sqlite3.connect(database.absolute().as_uri() + "?mode=ro", uri=True)
        try:
            pinned = {"edition": EDITION, "source_sha256": SOURCE_SHA256}
            if dict(self._db.execute("select key, value from metadata")) != pinned:
                raise ValueError("WordNet index does not match the pinned 2025 release")
            has_overlays = self._db.execute("select 1 from sqlite_master where type='table' and name='omw_source'").fetchone()
            rows = list(self._db.execute("select language, package, sha256 from omw_source order by language")) if has_overlays else []
            known = {(item.language, item.package, item.sha256) for item in omw.SOURCES}
            if not set(rows) <= known:
                raise ValueError("multilingual index does not match the pinned OMW release")
            self.languages = ("en", *(language for language, _, _ in rows))
        except BaseException:
            self._db.close()
            raise
        self._proof = lru_cache(maxsize=2048)(self._find_proof)

    def close(self) -> None:
        self._proof.cache_clear()
        self._db.close()

    def statistics(self) -> dict:
        """Count concepts, spelling keys and edges in the installed pinned index."""
        stats = _statistics(self._db)
        stats["languages"] = {
            "en": {key: stats[key] for key in ("concepts", "lemmas", "lemma_concept_pairs")}
        }
        if len(self.languages) > 1:
            rows = self._db.execute(
                "select language, count(distinct id), count(distinct term), count(*) "
                "from localized group by language order by language"
            )
            for language, concepts, lemmas, pairs in rows:
                stats["languages"][language] = {
                    "concepts": concepts, "lemmas": lemmas, "lemma_concept_pairs": pairs,
                }
        return stats

    def _check_language(self, language: str) -> None:
        if language not in self.languages:
            raise ValueError(f"language {language} is not indexed; available: {', '.join(self.languages)}")

    def lookup(self, term: str, *, language: str = "en") -> list[dict]:
        self._check_language(language)
        if language == "en":
            results = self._db.execute(
                "select distinct c.id, c.pos, c.definition from spelling s join concept c using(id) "
                "where s.term=? order by c.id", (term.casefold(),),
            )
        else:
            results = self._db.execute(
                "select distinct c.id, c.pos, c.definition from localized s join concept c using(id) "
                "where s.language=? and s.term=? order by c.id", (language, omw.lookup_key(term)),
            )
        return [dict(id=ident, part_of_speech=pos, definition=definition)
                for ident, pos, definition in results]

    def labels(self, ident: str, *, language: str = "en") -> list[str]:
        self._check_language(language)
        if language == "en":
            rows = self._db.execute("select distinct label from spelling where id=? order by label", (ident,))
        else:
            rows = self._db.execute("select distinct label from localized where language=? and id=? order by label",
                                    (language, ident))
        return [label for label, in rows]

    def translate(self, term: str, *, source: str, target: str) -> list[dict]:
        """Group target labels by sense; preserve ambiguity and untranslated senses."""
        self._check_language(target)
        return [{**sense, "target_labels": self.labels(sense["id"], language=target)}
                for sense in self.lookup(term, language=source)]

    def direct_parents(self, ident: str) -> dict[str, str]:
        """Return directly linked parent IDs and their pinned definitions."""
        return dict(self._db.execute(
            "select c.id, c.definition from parent p join concept c on c.id=p.parent "
            "where p.child=? and c.id<>? and trim(c.definition)<>'' order by c.id", (ident, ident)))

    def evidence(self, atom: Atom) -> Proof:
        if len(atom) != 3 or atom[0] != "oewn_kind_of":
            return None
        _, term, category = atom
        if not isinstance(term, str) or not isinstance(category, str):
            return None
        return self._proof(term, category)

    def _find_proof(self, term: str, category: str) -> Proof:
        count = self._db.execute("select count(*) from concept where id in (?, ?)",
                                 (term, category)).fetchone()[0]
        if count != (1 if term == category else 2):
            return None
        previous: dict[str, str | None] = {term: None}
        pending = deque([term])
        while pending and category not in previous:
            if len(previous) > 4096:
                raise ValueError("WordNet taxonomy lookup budget exhausted")
            child = pending.popleft()
            for parent, in self._db.execute("select parent from parent where child=? order by parent", (child,)):
                if parent not in previous:
                    previous[parent] = child
                    pending.append(parent)
        if category not in previous:
            return None
        path = {category}
        while (child := previous[category]) is not None:
            path.add(child)
            category = child
        return frozenset(f"oewn{EDITION}:{item}" for item in path)


def plan_kind_of(dictionary: WordNet, term: str, category: str, *, term_language: str = "en",
                 category_language: str = "en", term_sense: str | None = None,
                 category_sense: str | None = None) -> dict:
    """Resolve both roles by a unique or explicitly selected sense, or ask for clarification."""
    resolved = []
    unresolved = []
    for role, surface, language, selected in (("term", term, term_language, term_sense),
                                               ("category", category, category_language, category_sense)):
        candidates = dictionary.lookup(surface, language=language)
        ids = [item["id"] for item in candidates]
        if selected is not None and selected in ids:
            resolved.append(selected)
        elif selected is None and len(ids) == 1:
            resolved.append(ids[0])
        else:
            reason = "selection-mismatch" if selected is not None else ("ambiguous" if ids else "not-found")
            unresolved.append({"role": role, "word": surface, "language": language,
                               "reason": reason, "options": candidates})
    if unresolved:
        return {"status": "clarify", "unresolved": unresolved}
    return {"status": "ready", "formula": ["oewn_kind_of", *resolved]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    index = modes.add_parser("index", help="create an offline WordNet index")
    index.add_argument("source", type=Path)
    index.add_argument("database", type=Path)
    index.add_argument("--omw", type=Path, action="append", default=[], help="add a pinned OMW 2.0 archive")
    lookup = modes.add_parser("lookup", help="list a word's possible senses")
    lookup.add_argument("database", type=Path)
    lookup.add_argument("word")
    lookup.add_argument("--language", default="en")
    translate = modes.add_parser("translate", help="show corresponding labels separately for each sense")
    translate.add_argument("database", type=Path)
    translate.add_argument("word")
    translate.add_argument("--from-language", required=True)
    translate.add_argument("--to-language", required=True)
    ask = modes.add_parser("ask", help="resolve a kind-of question and write a cat-call WAV when ready")
    ask.add_argument("database", type=Path)
    ask.add_argument("wav", type=Path)
    ask.add_argument("term")
    ask.add_argument("category")
    ask.add_argument("--term-language", default="en")
    ask.add_argument("--category-language", default="en")
    ask.add_argument("--term-sense")
    ask.add_argument("--category-sense")
    ask.add_argument("--lexicon", type=Path)
    ask.add_argument("--id", type=int)
    ask.add_argument("--carrier", default="short-meow")
    args = parser.parse_args()
    try:
        if args.mode == "index":
            result = build(args.source, args.database, overlays=args.omw)
        else:
            with closing(WordNet(args.database)) as dictionary:
                if args.mode == "lookup":
                    result = dictionary.lookup(args.word, language=args.language)
                elif args.mode == "translate":
                    result = dictionary.translate(args.word, source=args.from_language, target=args.to_language)
                else:
                    result = plan_kind_of(dictionary, args.term, args.category, term_language=args.term_language,
                                          category_language=args.category_language, term_sense=args.term_sense,
                                          category_sense=args.category_sense)
                    if result["status"] == "ready":
                        _write_question(args, result["formula"])
                        result["wav"] = str(args.wav)
    except (OSError, ValueError, KeyError, ET.ParseError, sqlite3.Error, tarfile.TarError) as exc:
        parser.exit(1, f"awlp-wordnet: {exc}\n")
    print(json.dumps(result))


def _write_question(args: argparse.Namespace, formula: list) -> None:
    from .lexicon import Lexicon
    from .logic_syntax import question
    from .meow_compact import COMPACT_PROFILES, write_compact

    if args.carrier not in COMPACT_PROFILES:
        raise ValueError(f"unknown cat carrier: {args.carrier}")
    _, term, category = formula
    source = f"oewn_kind_of({json.dumps(term)}, {json.dumps(category)})"
    lexicon = Lexicon.read(args.lexicon) if args.lexicon else None
    ident = secrets.randbits(32) if args.id is None else args.id
    write_compact(question(source, ident, lexicon=lexicon), args.wav, profile=COMPACT_PROFILES[args.carrier])


if __name__ == "__main__":
    main()
