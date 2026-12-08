# AWLP reference profile 1

The [logic application profile](docs/LOGIC.zh-CN.md) defines executable formulas, inference rules and evidence-bearing requests under the action `logic.ask/1`.

The [application semantics design note (中文)](docs/SEMANTICS.zh-CN.md) examines what a receiver can infer from a decision and proposes a fact–request–reply exchange for a future application profile.

## Application object

UTF-8 JSON object with exactly four keys: version (integer 1), id (unsigned 32-bit integer), kind (string), fields (object). A context references the other message's id in the same application conversation. Senders allocate IDs and must avoid ambiguity among outstanding requests. The demo uses random IDs. Applications can correlate a sequence of facts, requests and acknowledgments through context.

| Kind token | Name | Required fields | Meaning |
|---:|---|---|---|
|0|hello|sender, versions|Advertise supported versions and sender label|
|1|open|sender|Request a conversation|
|2|close|—|End a conversation|
|3|fact|subject, value|Assert a typed value|
|4|request|action|Ask for an operation|
|5|ack|context, state|Report the decision on an earlier message|
|6|status|state|Update application state|
|7|error|detail|Report failure|
|8|data|media, content|Carry a typed text payload|

Additional known fields and extension fields may occur on any kind. Integer field tokens in order starting at zero are `action, subject, x, y, confidence, context, sender, versions, value, state, detail, media, content`. Coordinates are signed 64-bit integers. Confidence is an integer or binary64 fraction in [0,1]. Context is uint32. Versions is a nonempty list of uint32 values. Value accepts the full value grammar below. Remaining known fields are Unicode strings. A hello/open exchange is application-controlled. Version 1 is the only decodable wire version.

Extension keys are strings beginning with `x-` plus at least one character. Use a project-specific prefix. Unknown numeric tokens fail decoding. An application can preserve unknown extensions when forwarding messages and decline unsupported actions.

## Canonical wire encoding

Concatenate magic bytes 41 57, version byte 01, a MessagePack array `[id, kind_token, pairs]`, and a four-byte big-endian unsigned CRC-32 (IEEE, as implemented by zlib.crc32) over all preceding bytes. Each pair is a two-element array of field token and value. Sort numeric tokens numerically, then extension tokens in Unicode scalar order. Duplicate keys are invalid. Input JSON should have unique object keys.

Values comprise null, boolean, signed int64, finite IEEE binary64, UTF-8 string, list, or string-keyed map. Sort nested map keys in Unicode scalar order. Preserve string code points, list order, floating-point type and negative zero. Encode integers and collection headers with the shortest applicable MessagePack format, and floats as float64. Nesting below each field value is limited to depth 24 (root depth zero). Frame size including CRC is limited to 8192 bytes. Receivers enforce canonical bytes by re-encoding. Wire frame boundaries come from the enclosing single-packet transport.

Golden frame for `{"version":1,"id":1,"kind":"close","fields":{}}`:
```text
41 57 01 93 01 02 90 3f f5 65 f7
```

## Physical profiles

WAV RIFF PCM, mono signed little-endian int16 at 8000 samples/s. Transmit each byte MSB first. Each bit starts at zero phase, lasts 32 samples, and selects 1000 Hz (0) or 2000 Hz (1). Emit round-to-nearest-even of 12000 times the sinusoid. The first PCM sample is the first symbol start and the data chunk contains exactly one payload. The modem accepts 1–16384 payload bytes. Ties in the noncoherent detector select zero. See the derivation and noise model in [MATH.md](docs/MATH.md).

The compact recorded-cat carriers transport the same AWLP v1 frame. Each defines 64 acoustic symbols from recorded calls and timing, with a length-bearing header and optional zlib compression. The natural, gentle and rhythmic profiles use eight recordings at their original speed. The rhythmic profile applies the gentle spectral filter and uses symbol-dependent durations. See the [cat codebook](docs/MEOW_CODEBOOK.zh-CN.md).

### Isolated acoustic cues

`single-meow/1` defines a separate four-item control vocabulary. Each cue consists of one original-speed recorded call with silence at its edges. Select the vocabulary explicitly at both endpoints. A cue has no message ID, authentication or frame checksum. Use the canonical frame for application payloads and correlated dialogue. The wire mappings and WAV input constraints are published in the [cat codebook](docs/MEOW_CODEBOOK.zh-CN.md#单声控制词).

## Layer order

The codebook replaces shared field and speech-act names with compact tokens. MessagePack serializes their composition. The compact recorded-cat profile optionally compresses its frame body. Optional authenticated encryption in the BFSK station wraps the serialized frame before modulation. The two station endpoints default to the clear profile. Secure deployments must select secure-only receive processing out of band. See [SECURITY.md](SECURITY.md).
