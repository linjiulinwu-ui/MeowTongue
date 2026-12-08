"""Versioned public predicate definitions and argument roles."""
from dataclasses import dataclass
from hashlib import sha256
import json
import keyword
from pathlib import Path
import re
from types import MappingProxyType
import unicodedata

FIELD = "x-awlp-lexicon"
ID_PATTERN = re.compile("[0-9a-f]{32}")


@dataclass(frozen=True)
class Word:
    name: str
    roles: tuple[str, ...]
    aliases: tuple[str, ...]
    meaning: str


def _identifier(value: object) -> bool:
    return (isinstance(value, str) and value.isidentifier() and not keyword.iskeyword(value)
            and value == unicodedata.normalize("NFKC", value))


class Lexicon:
    """A reusable dictionary. Local observations and rules live outside it."""

    def __init__(self, manifest: dict) -> None:
        from .logic import Reserved

        if (not isinstance(manifest, dict) or set(manifest) != {"schema", "name", "revision", "words"}
                or type(manifest["schema"]) is not int or manifest["schema"] != 1
                or not _identifier(manifest["name"])
                or type(manifest["revision"]) is not int or not 1 <= manifest["revision"] < 2**32):
            raise ValueError("invalid lexicon header")
        words = manifest["words"]
        if not isinstance(words, dict):
            raise ValueError("lexicon words must be an object")
        entries: dict[str, Word] = {}
        names: dict[str, Word] = {}
        for canonical, definition in words.items():
            if (not isinstance(definition, dict) or set(definition) != {"roles", "aliases", "meaning"}
                    or not isinstance(definition["meaning"], str) or not definition["meaning"].strip()):
                raise ValueError("each word needs roles, aliases and a meaning")
            roles, aliases = definition["roles"], definition["aliases"]
            if (not isinstance(roles, list) or len(roles) > 8 or not all(map(_identifier, roles))
                    or len(set(roles)) != len(roles) or not isinstance(aliases, list)):
                raise ValueError("invalid word roles or aliases")
            word = Word(canonical, tuple(roles), tuple(aliases), definition["meaning"])
            for spelling in (canonical, *aliases):
                if not _identifier(spelling) or spelling in names or spelling in Reserved:
                    raise ValueError(f"invalid or ambiguous word name: {spelling}")
                names[spelling] = word
            entries[canonical] = word
        normalized = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.fingerprint = sha256(normalized.encode("utf-8")).hexdigest()[:32]
        self.name = manifest["name"]
        self.revision = manifest["revision"]
        self.entries = MappingProxyType(entries)
        self.names = MappingProxyType(names)

    @classmethod
    def read(cls, path: Path) -> "Lexicon":
        def unique(pairs: list) -> dict:
            values = dict(pairs)
            if len(values) != len(pairs):
                raise ValueError("duplicate lexicon key")
            return values

        return cls(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique))

    def signatures(self, local: dict) -> dict:
        """Combine compatible word signatures with an agent's private predicates."""
        if not isinstance(local, dict):
            raise ValueError("predicates must be an object")
        shared = {name: len(word.roles) for name, word in self.entries.items()}
        for name in local:
            if name in self.names and (name not in shared or local[name] != shared[name]):
                raise ValueError(f"local signature conflicts with lexicon: {name}")
        return shared | local
