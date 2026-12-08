"""Opt-in PSK envelope. The caller provisions keys and a durable replay store."""
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PREFIX = b"AG\x01"


class ReplayStore(Protocol):
    def claim(self, identity: bytes, nonce: bytes) -> None:
        """Atomically reserve a verified nonce or raise on duplicate."""
        ...


class SQLiteReplayStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS seen (peer BLOB, nonce BLOB, PRIMARY KEY(peer,nonce))")

    def claim(self, identity: bytes, nonce: bytes) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            try:
                db.execute("INSERT INTO seen VALUES (?,?)", (identity, nonce))
            except sqlite3.IntegrityError as exc:
                raise ValueError("replayed envelope") from exc


def seal(frame: bytes, identity: bytes, key: bytes) -> bytes:
    if len(identity) != 8 or len(key) != 32:
        raise ValueError("expected 8-byte key identity and 32-byte direction-specific key")
    header = PREFIX + identity
    nonce = os.urandom(12)
    return header + nonce + AESGCM(key).encrypt(nonce, frame, header)


def unseal(envelope: bytes, resolve: Callable[[bytes], bytes], store: ReplayStore) -> bytes:
    if len(envelope) < 39 or not envelope.startswith(PREFIX):
        raise ValueError("invalid secure envelope")
    identity, nonce = envelope[3:11], envelope[11:23]
    key = resolve(identity)
    if len(key) != 32:
        raise ValueError("invalid identity key")
    frame = AESGCM(key).decrypt(nonce, envelope[23:], envelope[:11])
    store.claim(identity, nonce)
    return frame
