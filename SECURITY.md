# Security profile

The default CLI and demonstration transmit clear frames. Any listener with the public codebook can read or generate them. CRC detects accidental corruption. Applications determine which authenticated senders may request which actions. The demo's only action evaluates a grid condition.

Install the security extra for AES-256-GCM. Provision a separate random 32-byte key and an 8-byte opaque key ID per sender, receiver and direction over an authenticated channel. The key resolver binds the allowed identity to its pre-provisioned key. This authenticates possession of that key. A shared group key gives every holder the same authority. Rotate keys well before 2^32 messages per key with random 96-bit nonces. Protect key material and replay state using OS access control.

```python
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from awlp import encode, decode
from awlp.modem import modulate, demodulate
from awlp.security import seal, unseal, SQLiteReplayStore

# In-memory provisioning for this API example. Deployments provision once.
key = AESGCM.generate_key(bit_length=256)
kid = b"node-a01"
keys = {kid: key}
message = {"version": 1, "id": 7, "kind": "open", "fields": {"sender": "A"}}
pcm = modulate(seal(encode(message), kid, key))
store = SQLiteReplayStore(Path("peer-replay.sqlite"))
restored = decode(unseal(demodulate(pcm), keys.__getitem__, store))
assert restored == message
```

The envelope concatenates ASCII AG, version byte 01, key ID (8 bytes), nonce (12 bytes), ciphertext and 16-byte GCM tag. The first 11 bytes are authenticated associated data. Reject unknown identities, invalid tags and replayed nonces before acting. Use the authenticated key ID as the identity, independent of a message's sender label. A custom resolver or atomic ReplayStore implementation can integrate a deployment's identity and storage system.

SQLite enforces uniqueness of (key ID, nonce) after tag verification, including across restarts and concurrent connections. Keep the database for each active key's lifetime. Deleting or rolling it back allows old envelopes to be replayed. Old messages delivered for the first time can be accepted. A crash after nonce reservation can suppress a retry; applications needing reliable actions must add transactional delivery. Forward secrecy, public-key handshakes, metadata hiding, availability against jamming, and an external security audit are outside v0.1.0.

Use trusted model endpoints. Model errors stop the exchange. The demo sends model credentials only when configured. Report vulnerabilities privately to the repository maintainer before public disclosure, describing affected versions and observed impact.

For `awlp-language chat`, put only queryable material in `--knowledge`. A peer can ask about specific objects and receive evidence identifiers even when the objects have never been mentioned in the transcript. The configured model sees its local intent and the latest eight completed turns, including any evidence already included in those turns. Each endpoint writes its own transcript to `--report`. Protect the report when it contains sensitive data. The live chat CLI sends clear frames and requires a trusted connection for peer identity.

[AES-GCM API](https://cryptography.io/en/latest/hazmat/primitives/aead/)
