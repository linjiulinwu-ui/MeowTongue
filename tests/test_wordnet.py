from contextlib import closing
import gzip
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from awlp.logic import Language
from awlp import omw
from awlp.wordnet import WordNet, build, plan_kind_of

XML = b"""<LexicalResource><Lexicon id="oewn" version="2025">
<LexicalEntry id="cat">
  <Lemma writtenForm="cat" partOfSpeech="n"/><Sense id="s1" synset="pet"/><Sense id="s2" synset="vehicle"/>
</LexicalEntry>
<Synset id="pet" ili="i1" partOfSpeech="n"><Definition>House cat</Definition><SynsetRelation relType="hypernym" target="feline"/></Synset>
<Synset id="feline" partOfSpeech="n"><Definition>Feline</Definition><SynsetRelation relType="hypernym" target="mammal"/></Synset>
<Synset id="mammal" partOfSpeech="n"><Definition>Mammal</Definition></Synset>
<Synset id="vehicle" ili="i2" partOfSpeech="n"><Definition>Tracked vehicle</Definition></Synset>
</Lexicon></LexicalResource>"""

LOCAL = """<LexicalResource><Lexicon id="local" version="2.0" language="cmn-Hans">
<LexicalEntry id="entry"><Lemma writtenForm="猫"/><Sense synset="animal"/><Sense synset="tractor"/></LexicalEntry>
<LexicalEntry id="one"><Lemma writtenForm="家猫"/><Sense synset="animal"/></LexicalEntry>
<LexicalEntry id="unknown"><Lemma writtenForm="未映射"/><Sense synset="unknown"/></LexicalEntry>
<Synset id="animal" ili="i1"/><Synset id="tractor" ili="i2"/><Synset id="unknown" ili="i99"/>
</Lexicon></LexicalResource>""".encode()


def archive_fixture(path: Path) -> omw.Source:
    with tarfile.open(path, "w:xz") as tar:
        member = tarfile.TarInfo("local/local.xml")
        member.size = len(LOCAL)
        tar.addfile(member, BytesIO(LOCAL))
    return omw.Source("cmn-Hans", "local", sha256(path.read_bytes()).hexdigest())


class WordNetTests(unittest.TestCase):
    def test_index_ambiguity_and_independent_positive_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, database = Path(tmp, "source.xml.gz"), Path(tmp, "dictionary.sqlite")
            source.write_bytes(gzip.compress(XML))
            with self.assertRaisesRegex(ValueError, "checksum"):
                build(source, database)
            with patch("awlp.wordnet.SOURCE_SHA256", sha256(source.read_bytes()).hexdigest()):
                built = build(source, database)
                self.assertEqual((built["lemmas"], built["concepts"], built["hypernym_edges"]), (1, 4, 2))
                with closing(WordNet(database)) as wordnet:
                    self.assertEqual([sense["id"] for sense in wordnet.lookup("CAT")], ["pet", "vehicle"])
                    atom = ["oewn_kind_of", "pet", "mammal"]
                    knowledge = Language({"predicates": {"oewn_kind_of": 2}}, evidence=wordnet.evidence)
                    self.assertEqual(knowledge.query(atom),
                                     {"state": "true", "support": ["oewn2025:feline", "oewn2025:mammal", "oewn2025:pet"]})
                    self.assertEqual(knowledge.query(["oewn_kind_of", "vehicle", "mammal"])["state"], "unknown")
                    self.assertEqual(knowledge.query(atom, premises=[["not", atom]])["state"], "both")

    def test_multilingual_alignment_and_confirmation_are_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, database, overlay = (Path(tmp, name) for name in ("source.gz", "index.sqlite", "local.tar.xz"))
            source.write_bytes(gzip.compress(XML))
            pinned = archive_fixture(overlay)
            with patch("awlp.wordnet.SOURCE_SHA256", sha256(source.read_bytes()).hexdigest()), patch("awlp.omw.SOURCES", (pinned,)):
                built = build(source, database, overlays=[overlay])
                self.assertEqual(built["overlays"][0]["source_pairs"], 4)
                self.assertEqual(built["overlays"][0]["mapped_source_pairs"], 3)
                with closing(WordNet(database)) as words:
                    self.assertEqual(words.languages, ("en", "cmn-Hans"))
                    self.assertEqual(words.labels("pet", language="cmn-Hans"), ["家猫", "猫"])
                    self.assertEqual(words.lookup("未映射", language="cmn-Hans"), [])
                    self.assertEqual([item["target_labels"] for item in words.translate("CAT", source="en", target="cmn-Hans")],
                                     [["家猫", "猫"], ["猫"]])
                    ambiguity = plan_kind_of(words, "猫", "cat", term_language="cmn-Hans", category_sense="pet")
                    self.assertEqual(ambiguity["unresolved"][0]["reason"], "ambiguous")
                    self.assertEqual({option["id"] for option in ambiguity["unresolved"][0]["options"]}, {"pet", "vehicle"})
                    matched = plan_kind_of(words, "猫", "cat", term_language="cmn-Hans", term_sense="pet", category_sense="pet")
                    self.assertEqual(matched, {"status": "ready", "formula": ["oewn_kind_of", "pet", "pet"]})
                    wrong = plan_kind_of(words, "家猫", "cat", term_language="cmn-Hans", term_sense="vehicle", category_sense="pet")
                    self.assertEqual(wrong["unresolved"][0]["reason"], "selection-mismatch")

    def test_bad_and_duplicate_overlays_do_not_publish_half_an_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, database, overlay = (Path(tmp, name) for name in ("source.gz", "index.sqlite", "local.tar.xz"))
            source.write_bytes(gzip.compress(XML))
            pinned = archive_fixture(overlay)
            with patch("awlp.wordnet.SOURCE_SHA256", sha256(source.read_bytes()).hexdigest()):
                with self.assertRaisesRegex(ValueError, "source SHA-256"):
                    build(source, database, overlays=[overlay])
                self.assertFalse(database.exists())
                with patch("awlp.omw.SOURCES", (pinned,)), self.assertRaisesRegex(ValueError, "duplicate OMW language"):
                    build(source, database, overlays=[overlay, overlay])
                self.assertFalse(database.exists())
