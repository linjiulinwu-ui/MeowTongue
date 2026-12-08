"""Read a verified, fixed vocabulary of independently addressable noun senses."""

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re

from . import cat_script, cat_voice, logic, omw, open_language, wordnet
from .open_draft import _unique

SCHEMA = "awlp.nouns/1"
CHINESE = next(source for source in omw.SOURCES if source.language == "cmn-Hans")
SOURCE = {"edition": wordnet.EDITION, "english_sha256": wordnet.SOURCE_SHA256,
          "chinese_sha256": CHINESE.sha256, "chinese_release": omw.VERSION}
_WORD = re.compile(r"[\u3400-\u9fff]{2,6}\Z")
_SENSE = re.compile(r"oewn-[0-9]{8}-n\Z")


def _guard(owner: str, relation: str) -> list[str]:
    if (not isinstance(owner, str) or not owner.strip() or owner.startswith("?")
            or relation not in {"owns", "contains"}):
        raise ValueError("witness needs a named owner or container")
    return [relation, owner, "?w"]


@dataclass(frozen=True)
class Noun:
    label: str
    sense: str
    parent: str

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not _WORD.fullmatch(self.label):
            raise ValueError("expected a canonical Chinese noun of two to six characters")
        if (not isinstance(self.sense, str) or not _SENSE.fullmatch(self.sense)
                or not isinstance(self.parent, str) or not _SENSE.fullmatch(self.parent)
                or self.sense == self.parent):
            raise ValueError("invalid or reflexive noun taxonomy edge")


class Nouns:
    def __init__(self, entries: list[Noun]) -> None:
        self.entries = tuple(entries)
        self._labels = {entry.label: entry for entry in self.entries}
        if len(self._labels) != len(self.entries) or len({entry.sense for entry in self.entries}) != len(self.entries):
            raise ValueError("duplicate noun spelling or synonymous sense")

    @classmethod
    def from_json(cls, value: object) -> "Nouns":
        if (not isinstance(value, dict) or value.keys() != {"schema", "source", "entries"}
                or value["schema"] != SCHEMA or value["source"] != SOURCE or not isinstance(value["entries"], list)):
            raise ValueError("expected an AWLP noun catalog made from the pinned source editions")
        if any(not isinstance(row, dict) or row.keys() != {"label", "sense", "parent"} for row in value["entries"]):
            raise ValueError("invalid noun catalog row")
        return cls([Noun(**row) for row in value["entries"]])

    def to_json(self) -> dict:
        return {"schema": SCHEMA, "source": SOURCE.copy(), "entries": [asdict(entry) for entry in self.entries]}

    def lookup(self, label: str) -> Noun:
        try:
            return self._labels[omw.lookup_key(label)]
        except KeyError as exc:
            raise ValueError(f"noun {label!r} is outside this audited catalog") from exc

    def question(self, label: str, category: str | None = None, *, ident: int = 1) -> dict:
        term = self.lookup(label)
        parent = term.parent if category is None else self.lookup(category).sense
        return open_language.packet({"act": "ask", "ask": ["oewn_kind_of", term.sense, parent]}, ident)

    def witness(self, label: str, owner: str, entities: list[str], *, relation: str = "owns",
                ident: int = 1) -> tuple[dict, dict]:
        """Ask whether one declared entity satisfies both possession and the fixed noun type."""
        match, domains = self._match(label, owner, entities, relation)
        formula = ["exists", {"?w": "witnesses"}, match]
        return open_language.packet({"act": "ask", "ask": formula}, ident, domains=domains), domains

    def open_witness(self, label: str, owner: str, *, relation: str = "owns",
                     ask: bool = False, ident: int = 1) -> dict:
        """Express a typed witness without presupposing a complete candidate roster."""
        guard = _guard(owner, relation)
        typed = ["instance_of", "?w", self.lookup(label).sense]
        formula = [logic.OPEN_EXISTS, "?w", guard, typed]
        return open_language.packet({"act": "ask", "ask": formula} if ask else {"act": "assert", "claim": formula}, ident)

    def count(self, label: str, owner: str, entities: list[str], *, at_least: int | None = None,
              at_most: int | None = None, exactly: int | None = None, relation: str = "owns",
              categories: list[str] | None = None, ident: int = 1) -> tuple[dict, dict]:
        """Ask for a count constraint over distinct entities, with optional candidate subtypes."""
        bounds = [(op, number) for op, number in
                  (("count.atleast", at_least), ("count.atmost", at_most), ("count.exactly", exactly))
                  if number is not None]
        if len(bounds) != 1:
            raise ValueError("select exactly one of at_least, at_most or exactly")
        operator, number = bounds[0]
        match, domains = self._match(label, owner, entities, relation, categories)
        formula = [operator, number, {"?w": "witnesses"}, match]
        return open_language.packet({"act": "ask", "ask": formula}, ident, domains=domains), domains

    def _match(self, label: str, owner: str, entities: list[str], relation: str,
               categories: list[str] | None = None) -> tuple[list, dict]:
        guard = _guard(owner, relation)
        if (not isinstance(entities, list) or not entities or any(
                not isinstance(entity, str) or not entity.strip() or entity.startswith("?") for entity in entities)):
            raise ValueError("witness query needs a nonempty list of explicit candidate entities")
        domains = {"witnesses": sorted(set(entities))}
        sense = self.lookup(label).sense
        typed = ["instance_of", "?w", sense]
        if categories is not None:
            if not isinstance(categories, list) or any(not isinstance(item, str) for item in categories):
                raise ValueError("candidate categories must be a list of catalog labels")
            subtypes = sorted({self.lookup(item).sense for item in categories} - {sense})
            if subtypes:
                domains["witness_types"] = subtypes
                narrower = ["exists", {"?t": "witness_types"},
                            ["and", ["instance_of", "?w", "?t"], ["oewn_kind_of", "?t", sense]]]
                typed = ["or", typed, narrower]
        return ["and", guard, typed], domains


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True, type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("lookup").add_argument("noun")
    ask = actions.add_parser("ask")
    ask.add_argument("noun")
    ask.add_argument("--category")
    ask.add_argument("--id", type=int, default=1)
    ask.add_argument("--meow", type=Path)
    ask.add_argument("--wav", type=Path)
    witness = actions.add_parser("witness")
    open_witness = actions.add_parser("open-witness", help="express existence without a complete candidate roster")
    open_witness.add_argument("--ask", action="store_true", help="ask for evidence instead of sending an assertion")
    count = actions.add_parser("count", help="ask how many distinct candidates qualify within a count bound")
    bounds = count.add_mutually_exclusive_group(required=True)
    bounds.add_argument("--at-least", type=int)
    bounds.add_argument("--at-most", type=int)
    bounds.add_argument("--exactly", type=int)
    count.add_argument("--categories", type=Path, help="JSON array of candidate catalog category labels")
    for command in (witness, count, open_witness):
        command.add_argument("noun")
        command.add_argument("owner")
        command.add_argument("--relation", choices=("owns", "contains"), default="owns")
        if command is not open_witness:
            command.add_argument("--entities", required=True, type=Path)
            command.add_argument("--domains-out", required=True, type=Path)
        command.add_argument("--id", type=int, default=1)
        command.add_argument("--meow", type=Path)
        command.add_argument("--wav", type=Path)
    args = parser.parse_args(argv)
    try:
        catalog = Nouns.from_json(json.loads(args.catalog.read_text(encoding="utf-8"), object_pairs_hook=_unique))
        if args.action == "lookup":
            result = asdict(catalog.lookup(args.noun))
        else:
            if args.action == "ask":
                result = catalog.question(args.noun, args.category, ident=args.id)
            elif args.action == "open-witness":
                result = catalog.open_witness(args.noun, args.owner, relation=args.relation, ask=args.ask, ident=args.id)
            else:
                entities = json.loads(args.entities.read_text(encoding="utf-8-sig"))
                if args.action == "count":
                    categories = json.loads(args.categories.read_text(encoding="utf-8-sig")) if args.categories else None
                    result, domains = catalog.count(args.noun, args.owner, entities, relation=args.relation,
                                                    at_least=args.at_least, at_most=args.at_most, exactly=args.exactly,
                                                    categories=categories, ident=args.id)
                else:
                    result, domains = catalog.witness(args.noun, args.owner, entities, relation=args.relation, ident=args.id)
                args.domains_out.write_text(json.dumps(domains, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if args.meow:
                args.meow.write_text(cat_script.encode(result) + "\n", encoding="utf-8")
            if args.wav:
                cat_voice.compile_score(result).write(args.wav)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
