"""Names explicitly defined and acknowledged during a live conversation."""

from collections.abc import Iterator

from . import codec
from .logic import MAX_DEFINITIONS, OPEN_EXISTS, QUANTIFIERS

CATALOG_FIELD = "x-awlp-chat-catalog"


def _calls(form: object) -> Iterator[str]:
    if not isinstance(form, list) or not form or not isinstance(head := form[0], str):
        return
    if head in ("and", "or", "not", "implies", "iff"):
        for child in form[1:]:
            yield from _calls(child)
    elif head in QUANTIFIERS or head == OPEN_EXISTS:
        yield from _calls(form[-1])
    else:
        yield head


class Definitions:
    """An append-only semantic catalog, distinct from reversible transport aliases."""

    def __init__(self) -> None:
        self.entries: list[dict] = []
        self.names: set[str] = set()
        self.gloss: dict[str, str] = {}
        self.fingerprint: str | None = None

    def required(self, body: object) -> list[dict]:
        """Find the transitive prerequisite definitions in declaration order."""
        body = codec.canonical(body)
        if not isinstance(body, dict):
            return []
        additions = body.get("define")
        forms = [body[key] for key in ("ask", "claim", "goal", "when") if key in body]
        if isinstance(premises := body.get("with"), list):
            forms.extend(premises)
        if isinstance(additions, list):
            if body.get("act") == "define" and len(self.entries) + len(additions) > MAX_DEFINITIONS:
                raise ValueError("the shared definition catalog is full")
            for entry in additions:
                if isinstance(entry, dict):
                    if isinstance(name := entry.get("name"), str) and name in self.names:
                        raise ValueError(f"shared word {name} already has a definition")
                    forms.append(entry.get("body"))
        needed = {call for form in forms for call in _calls(form)}
        result = []
        for entry in reversed(self.entries):
            if entry["name"] in needed:
                result.append(entry)
                needed.update(_calls(entry["body"]))
        return list(reversed(result))

    def snapshot(self) -> dict:
        return codec.canonical({"definitions": self.entries, "gloss": self.gloss})

    def confirm(self, body: dict) -> None:
        """Install a checked, acknowledged explicit definition act."""
        from .open_language import _fingerprint

        if body["act"] != "define":
            return
        batch = codec.canonical(body["define"])
        self.entries.extend(batch)
        self.names.update(entry["name"] for entry in batch)
        self.gloss.update(body.get("gloss", {}))
        self.fingerprint = _fingerprint(self.snapshot())[:32]
