"""Verify version-bound local issuer artifacts before relying on their scope."""

from hashlib import sha256
import json


def verified_issuance(version: str, document: bytes | None, pinned: dict[str, str]) -> dict | None:
    if document is None or sha256(document).hexdigest() != pinned.get(version):
        return None

    def unique_keys(pairs: list) -> dict:
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("duplicate fields in issuer artifact")
        return fields

    try:
        value = json.loads(document, object_pairs_hook=unique_keys)
    except (ValueError, UnicodeError):
        return None
    return value if isinstance(value, dict) and value.get("issued_version") == version else None


def same_roster(members: list[str], official: list[str]) -> bool:
    """Compare shared membership with the roster independently checked for uniqueness."""
    return (isinstance(members, list) and all(isinstance(member, str) for member in members)
            and len(members) == len(official) and set(members) == set(official))
