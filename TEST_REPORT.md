# Local verification
Stage 1 targets the canonical frame round trip. Subsequent sections record the commands and observed outcomes.
Stages 1–2 passed. Golden close frame 415701930102903ff565f7. Independent station processes decoded request 2246724940 and returned accepted with the matching context.
Stage 3 passed. Default coordinates produced accepted. Changing x to 110 produced rejected. Both round trips matched the input and request ID.
Stages 4-7: Windows, CPython 3.13.7. Installed wheel offline in a project venv using system-site dependencies. Installed awlp-demo --no-browser passed. Installed package passed 15 unittest cases in 4.072 s. Benchmark results in experiments/results/windows-v1.json. Standard sdist-to-wheel build passed. Hosted CI, hardware audio, and a live model endpoint remain unverified.

## Cat-language prototype

The installed `awlp-meow` command ran the default exchange with two independent processes. B decoded blue from the question WAV and A decoded green from the reply WAV. A second run asking about amber returned amber. The full local suite passed 18 tests on Windows with Python 3.13. It covers all eight turn-and-color combinations, quiet signals, silence, substitution of a single symbol, and both independent-process replies using identical filenames. Recordings in these checks use an aligned WAV file channel.

After switching to public-domain recorded calls, both color exchanges and all 18 tests passed again. A local wheel build included all four WAV clips and their source notice. The recorded profile uses 24 kHz WAV with 1.34 s symbol slots. Earlier synthesized demo clips use the original prototype format.

The cleaned recordings also carried two independent-agent chat runs. A single knock produced a seven-turn exchange that ended in inspecting the window. Continuous patter produced a five-turn exchange that ended in waiting and listening. The SRT files reflect what the receiving agents decoded. All nine AWLP message kinds made a WAV round trip. Replacing one call with another valid call produced the expected checksum error for both frame formats. A seeded 15 dB Gaussian-noise trial recovered all 32 calls after first reducing their amplitude to one quarter. The full Windows suite passed 23 tests in 7.626 s. These checks exercised an aligned PCM file channel.

The reference cleanup was reproduced from the archived original using NumPy 2.2.6, SciPy 1.17.1 and FFmpeg 7.1 (imageio-ffmpeg 0.6.0). All four rebuilt WAV SHA-256 hashes matched the packaged assets. Before peak normalization, the measured RMS change in the source's 5.20–6.30 s quiet interval was −11.36 dB. The codebook export was checked against the waveforms for all 256 bytes. The 12 individual clauses and 144 ordered two-clause messages round-tripped, and the documented short and canonical packet examples matched their acoustic symbols. The complete local suite passed 26 tests in 8.307 s.

## Executable logic

The Windows suite passed 33 tests in 8.380 s. Added logic checks cover recursive reachability, rule provenance, explicit refutation, conflicting reports, quantifiers and empty domains, variable bindings, numeric constraints, hypothesis isolation and evaluation limits. Additional fixtures cover delivery capacity, sensor disagreement and budget with an arrival deadline.

Two runs of `python examples/logic/demo.py` over recorded-call WAV frames produced `unknown → true` and `unknown → false` with `--deny`. Both receivers asked for the same unresolved authorization. The positive answer cited two routing rules, three receiver facts and the supplied premise. The negative answer cited the supplied refutation. The reply to the first question took 361.80 seconds at the current playback rate. These are file-channel checks.

## Open-text audio

The Windows suite passed 35 tests in 8.806 s. A separate receiver recovered an unseen UTF-8 sentence with Chinese characters, a name, a time, punctuation, an emoji and a CRLF exactly. A 16 kHz simulated capture with noise and an arbitrary leading offset recovered another sentence. Silence was rejected. An independently generated sentence of 80 UTF-8 bytes, including a randomly selected time, location and box number, was sent and decoded byte for byte from a 5.884 s WAV. These checks validate transmission of the text. Live Dot calls and microphone speech transcription were outside these runs.

## Compact recorded-cat profile · Windows CPython 3.13

- The local source suite passed 40 tests in 13.259 seconds. Independent CLI processes recovered a previously unsent Unicode message. An 8 kHz simulated capture at 35% gain, with a 0.64225 s offset and Gaussian noise of 210 PCM counts RMS (seed 1234), preserved a compressed message. Replacing one symbol with another valid sound caused rejection.
- Two independent-process logic runs reported `unknown → true` and `unknown → false` after receiving opposite evidence. The language-model adapter test used a mocked response and recovered the model's exact reply and request reference from audio.
- The short Chinese audition sample occupied 78.20 seconds. For the same 61-byte AWLP frame, the legacy profile's specified 246 slots at 1.34 s per slot require 329.64 seconds. These durations compare carriers for that sentence. Current variable-duration results depend on payload compressibility.
- Generated slots peak at 10000 counts (−10.31 dBFS). All 64 slots begin and end at zero. The source calls use the published denoised recordings. These checks address clipping and transitions, while perceived sound quality and real call codecs await evaluation.
- The development wheel installed locally without changing the existing environment and recovered the 78.20-second audition file. Both a source distribution and a wheel were built. The sandbox denied the default combined build's intermediate extraction, so the wheel was built directly.

## Symbolic logic · 0.2.0.dev1

The Windows CPython 3.13 suite passed 45 tests. A CLI sender compiled the expression `3 * 120 <= 400 and 480 + 35 < 520` into 41.40 seconds of pure cat WAV. The independent responder decoded it, evaluated the expression, and encoded a 23.00-second reply. The decoded reply was true and referenced the original request. The private-evidence demonstration again returned unknown before the evidence and true or false after it, depending on the supplied premise.

The [seven authored cases](examples/logic/language_cases.json) include quantifiers, arithmetic, predicates of different arities, conditional roles, a hypothetical premise and conflicting evidence. Every output WAV was decoded and compared with its input packet. The same 0.92-second recorded-meow slots were used throughout. The text baseline transports the corresponding authored Chinese questions as UTF-8. The ordinary AWLP baseline uses its standard MessagePack body with optional zlib compression.

| Mode | Total WAV duration |
|---|---:|
| Native logic questions | 356.04 s |
| Ordinary AWLP logic questions | 602.60 s |
| Authored Chinese questions | 930.12 s |
| Native logic replies | 245.64 s |
| Ordinary AWLP logic replies | 510.60 s |

See the [raw measurements](experiments/results/logic-speech-dev1.json). Reproduce with `python experiments/benchmark_logic_speech.py --out runs/logic-speech.json`. These durations measure the carrier cost for the selected expressions and paraphrases. Real calls, lexical coverage and listener preference require separate data.

## Shared vocabulary · 0.2.0.dev2

The source suite passed 49 tests on Windows with CPython 3.13. The shared-vocabulary checks cover Chinese aliases, named argument order, reversed relationship queries, and refusals when a manifest is missing, changed or internally ambiguous.

The official pinned Open English WordNet archive indexed 107,519 concepts, 127,311 case-folded lemma spellings, 185,129 spelling/concept rows and 88,075 hypernym edges. The lookup for `cat` returned 11 distinct concepts. Two chosen senses traveled in separate recorded-cat questions to an independent receiver with an empty private fact file and the official lexical index. It returned `true` with five sense IDs in support of the domestic-cat query and `unknown` for the tracked-vehicle query. Both questions were 92.92-second WAV files. Each reply was decoded and matched to its request.

The counts and transcripts are in [the development record](experiments/results/wordnet-dev2.json). The [official dataset](https://en-word.net/downloads) is required to rerun the WordNet exchange and optional for the base package. This run exercised explicit sense choices and hypernym reasoning.

## Short recorded-cat profile · 0.2.0.dev3

The Windows CPython 3.13.7 suite passed all 50 tests. Independently running agents exchanged the two WordNet questions in the shorter profile and recovered the same semantic states and evidence. The new recordings use faded excerpts of the same source calls. All 64 symbols begin and end with zero-valued samples and peak at 10000 counts (−10.31 dBFS).

The benchmark encoded each of the exact four dev2 packets in both profiles and decoded every clean output. It then measured recovery after 300–3400 Hz filtering, downsampling to 8 kHz, G.711 μ-law encoding and decoding, Gaussian noise, approximately 0.65 seconds of leading samples and two simulated sample-clock shifts of ±120 ppm.

| Exact packet | meow | short-meow |
|---|---:|---:|
| Domestic-cat question | 92.92 s | 45.43 s |
| Domestic-cat reply with five sources | 103.96 s | 38.35 s |
| Tracked-vehicle question | 92.92 s | 45.43 s |
| Tracked-vehicle reply | 81.88 s | 38.35 s |

| Noise setting | meow recovered | short-meow recovered |
|---|---:|---:|
| 0 dB | 0/8 | 0/8 |
| 5 dB | 0/8 | 5/8 |
| 10 dB | 8/8 | 8/8 |
| 16 dB | 8/8 | 8/8 |
| 22 dB | 8/8 | 8/8 |

For the [per-capture results](experiments/results/meow-channel-dev3.json), run `python experiments/benchmark_meow_channel.py --out runs/meow-channel.json` with the dependencies in `experiments/requirements-meow-prep.txt`. The counts characterize these four frames under the stated software channel. They do not estimate the acceptance rate of real phone calls or listener preferences.

## Stateful logic dialogue · 0.2.0.dev4

All 54 Windows source tests passed. Two independent-process runs exchanged eight recorded-cat messages each. The decoded states were `ready → unknown → true → closed` with a positive private clue and `ready → unknown → false → closed` with a negative one. Unit tests cover manifest mismatch, stale and foreign references, reuse of an ID with different contents, unsolicited evidence, exact retries after output failure, and temporary evidence being scoped to the original question.

In the positive run, the opening two messages occupied 64.90 seconds. Sending just the requested clue occupied 33.63 seconds, compared with 76.11 seconds to resend the full question with that clue on the same carrier. The timing comparison concerns the follow-up request only. Total time depends on how many questions share the negotiation.

Run `python examples/logic/dialogue_demo.py` and again with `--deny` to reproduce the results. The [decoded sessions and timings](experiments/results/logic-dialogue-dev4.json) are from file transports.

## Continuous scan · 0.2.0.dev5

The scanner recovered all eight messages of the 287.893-second positive dialogue recording. Scan time for that run was 0.5182 seconds on the Windows CPython 3.13.7 development machine. It also recovered all eight from an 8 kHz conversion with a 300–3400 Hz filter, G.711 μ-law companding, 15 dB Gaussian noise, 120 ppm clock shift and approximately 0.65 seconds of leading samples. When one second of the third frame was erased, the other seven frames were recovered in order. These tests use prerecorded and software-generated channels.

Run `python experiments/benchmark_dialogue_scan.py runs/dialogue-… --out runs/dialogue-scan.json` with an output directory from `dialogue_demo.py` and the preparation dependencies. The [raw scan record](experiments/results/dialogue-scan-dev5.json) lists each recovered ID and estimated time range. Added unit tests cover mixed carriers, an opening crossing the scan block boundary, a late frame in a stereo WAV, and subtitle generation.

## Natural-language drafts · 0.2.0.dev6

The Windows source suite passed 63 tests. The offline demonstration recognized that “the lab” could refer to either of two known buildings, listed both choices and refused WAV output for the clarification. A revised Chinese question produced a reviewed conjunction of reachability and explicit non-closure. An independently running receiver decoded the 52.51-second question and used local rules and evidence to return a 26.55-second answer with its original request reference.

Tests also compare English and Chinese formulations, distinguish hypothetical premises from implications, and reject model-proposed unknown entities and incorrectly typed variables. The language model adapter was validated using a test double. The [decoding record](experiments/results/natural-intent-dev6.json) came from `python examples/logic/intent_demo.py` in offline mode.

## Protected cat recordings · 0.2.0.dev7

All 66 Windows source tests passed. The tests exhaust the pairs of erased positions and single-symbol replacements for a representative group, and exercise correction of a damaged frame header, a burst across interleaved columns and the final partial block.

The comparison used the exact dev6 question and answer in both short carriers. Protected playback took 67.85 seconds versus 52.51 seconds for the question, and 34.81 seconds versus 26.55 seconds for the answer. Both protected packets recovered the first 1, 6 or 12 erased payload slots and one substitution, and both rejected 13 erased slots. Neither plain packet could be decoded after any of those erasures or the substitution. A separate reasoning process decoded the protected question with 12 erased payload slots and returned the same verdict and five evidence IDs, referring to request 41.

Under the seeded software G.711 channel from the dev3 experiment, all four protected captures at 5 dB decoded while all four plain captures failed. Both carriers decoded all four at 10 dB. These are recordings and simulated disturbances. Receiver synchronization, real voice calls and listener preference need separate trials.

Reproduce with `python experiments/benchmark_meow_fec.py --out runs/meow-fec.json --demo-dir runs/protected-demo` and the preparation dependencies. See the [trial-by-trial results](experiments/results/meow-fec-dev7.json).

## Streaming receiver · 0.2.0.dev8

All 69 local tests passed. A real child process emitted a decoded frame while its PCM input pipe was still open. Tests also exercised mixed profiles, uneven 8 kHz input blocks, sustained bounded PCM buffering, an erased middle frame and simulated microphone overflow.

The continuous 287.893-second dialogue and its 289.509-second 8 kHz G.711 simulation each produced all eight expected frames before EOF. Peak retained PCM was 94,078 and 94,076 bytes, respectively, measured between feed calls. In the two replays, the largest difference between the audio consumed when a result arrived and the estimated frame end was 0.129 and 0.201 seconds. These times characterize the tested input block sizes and waveform estimates. They exclude device and telephone latency.

python-sounddevice 0.5.6 was installed in an isolated directory and queried the Windows device inventory. The environment exposed no input devices. No microphone capture was performed. [Replay results and parameters](experiments/results/meow-live-dev8.json)

## Live PCM replies · 0.2.0.dev9

All 71 Windows source tests passed. Two independent-process runs used only open binary pipes to exchange acoustic messages. Each returned four replies before either pipe carried EOF. The positive and negative cases reported `ready, unknown, true, closed` and `ready, unknown, false, closed`, respectively. In each run six slots of the protected evidence message were deliberately erased. Both directional WAVs were later scanned independently and matched the recorded message IDs and exact payloads.

The positive run contained 159.30 seconds of transmitted audio and 154.58 seconds of received audio. The local process took 3.006 seconds to transfer and decode the unpaced samples. The device-adapter test confirmed the microphone is paused while an emitted reply plays through a software double. PortAudio reported a 24 kHz-capable default speaker and no input device in this environment. Physical audio and telephone exchanges remain untested.

Run `python examples/logic/pcm_dialogue_demo.py` and again with `--deny`. The [complete recorded report](experiments/results/pcm-dialogue-dev9.json) lists the frames, order and carriers.

## Public word IDs · 0.2.0.dev10

All 74 tests passed. The benchmark re-encoded and decoded each of 20 archived packets with and without public word IDs. Each pair kept the same cat carrier and exact canonical content, including the lexicon fingerprint, request references and evidence. Measured playback totals were 313.88 → 226.56 seconds for the positive dialogue, 299.72 → 226.56 seconds for the negative dialogue, and 167.56 → 115.64 seconds for four WordNet packets. The public lexicon handshake in the positive dialogue went from 64.90 to 36.58 seconds.

A real independent responder also completed the indexed PCM dialogue and produced the same authorization decision after six deliberate erased calls in the protected premise. The tests verify that custom lexical terms and unrecognized evidence spellings round-trip, and that swapping one known word ID for another fails CRC.

Reproduce with `python experiments/benchmark_logic_word_ids.py --out runs/logic-word-ids.json` and `python examples/logic/pcm_dialogue_demo.py --word-ids`. See the [per-packet comparison](experiments/results/logic-word-ids-dev10.json).

## Recorded cat calls by default · 0.2.0.dev11

The source suite passed 75 tests. The CLI tests verify that the default sender emits only the published cat-derived symbols and that an independent receiver recovers a Unicode utterance including CRLF and an emoji. The explicit `fast` option still round-trips text over the legacy tone format.

For `不下雨就等我。`, the old carrier produced one 0.75-second recorded call and 2.464 seconds of electronic tones, with 0.75 seconds of total silence. The new default carried the same text in 93 recorded-call slots totaling 85.56 seconds. Every sample matched one of the published symbol waveforms and the recorded WAV decoded to the original text. The standalone 0.75-second listening excerpt is a byte-for-byte copy of `src/awlp/assets/meow-3.wav`. Perceived sound quality and physical calls still need listening trials.

## Compact text · 0.2.0.dev12

The five authored cases cover Chinese, English, Japanese, a multilingual reply with context and CRLF, and repeated text. On the same acoustic profile, `不下雨就等我。` fell from 93 to 37 calls. The standard carrier took 85.56 versus 34.04 seconds, and the short carrier took 54.87 versus 21.83 seconds. All 20 clean variants were verified by independent receiver processes. All 20 software G.711 captures with 15 dB SNR and 120 ppm clock drift also decoded exactly. Physical calls and listening preference remain untested.

All 80 source tests passed. The compact text tests include rejection of corrupt text and reserved flags, exact handling of combining characters and context, and streaming recovery with six erased calls on the protected carrier. The installed dev12 wheel decoded the demonstration WAV and generated the matching SRT.

Reproduce with `python experiments/benchmark_compact_text.py --out runs/compact-text.json --demo-dir runs/compact-text-demo` and the preparation dependencies. The [complete measurements](experiments/results/compact-text-dev12.json) preserve each case, configuration and observed result.

## Natural-speed cat carrier · 0.2.0.dev13

All 83 source tests passed. The four previous assets rebuilt byte for byte. The three additional, archived releases yielded four new calls. The measured quieter intervals lost 11.51, 17.09 and 29.36 dB RMS before peak normalization. The measurements apply to those intervals. Each of the 64 new symbols contains one whole prepared recording at original speed, multiplied by a constant gain and surrounded by its assigned silence.

Six text and logic packets round-tripped in both the natural and short carriers in clean WAV. In 24 simulated 8 kHz G.711 trials for each carrier, every capture recovered exactly after adding the natural carrier's WAV clock search. With a fixed clock, the natural receiver passed 20 of the 24. The four failures came from the 134.30 and 153.26-second frames. The repeated trials used the same 10 and 16 dB SNR, two recorded seeds and ±120 ppm clock shifts. The natural version of `不下雨就等我。` took 58.46 seconds versus 21.83 seconds in the short carrier. The live decoder still uses nominal timing. No listener panels or physical calls were run.

Two separate runs of `python examples/logic/demo.py --carrier natural-meow` and its `--deny` variant exchanged four independent WAV frames each. Both first replies requested missing evidence. After the premise arrived in a follow-up WAV, one result was `true` and the other `false`. The installed dev13 wheel also scanned the text example and generated captions.

Reproduce with `python experiments/benchmark_natural_meows.py --out runs/natural-meows.json --demo runs/natural-meow-demo/message.wav` and the preparation dependencies. [Complete cleanup and channel measurements](experiments/results/natural-meow-dev13.json)

## Guarded actions · 0.2.0.dev14

All 88 source tests passed. Tests cover concurrent replay, a restarted receiver, a conflicting request ID, unsupported premises, role type checking, exceptions and declined handlers after partial writes, and rejection when the compact condition is altered without updating the canonical CRC. The installed dev14 wheel completed the independent short-cat demo.

On each of the short and natural carriers, five independently launched receiver processes answered the same request WAV. The receiver with verified local evidence inserted one booking. A restart returned the very same decoded receipt and the calendar still held one row. The other conditions returned `both`, `unknown` and `false` from the receiver and wrote no booking. The mixed exchange WAV of the short request and its actual receipt scanned back to the same two packets and generated SRT cues at 0–61.95 and 62.35–114.86 seconds. These tests used local WAV files and a simulated calendar.

At constant carrier settings, the request went from 94.99 to 61.95 seconds in `short-meow` and 254.38 to 165.90 seconds in `natural-meow`. Run `python examples/actions/demo.py` and again with `--carrier natural-meow`; both reports include the generic and compact WAV durations. [Decoded cases and measurements](experiments/results/guarded-actions-dev14.json)

## Live receive clock recovery · 0.2.0.dev15

All 88 source tests passed, including long original-speed frames with +140 and −160 ppm offsets and a check for one live delivery per frame. The streaming benchmark used repeated 379-second mixed recordings containing a short utterance, a 153-second multilingual reply, a 166-second conditional action and a protected utterance. Four software-channel captures used 8 kHz G.711 μ-law, 300–3400 Hz filtering, 10 and 16 dB SNR and sampling clock offsets of ±120 ppm. The fixed-clock receiver emitted 10 of 16 expected packets before EOF. Tracking five clocks yielded all 16 in order, with exact messages and no duplicate deliveries. For each replay, peak retained PCM measured between feeds was 157,436 bytes for both receivers. Processing took about 4.2 seconds with fixed timing and 13.5–16.3 seconds with clock alternatives on the test machine. These times are for unpaced playback.

An independently launched `listen-live` process emitted all four frames from the first of those recordings while the input pipe stayed open. In two additional bidirectional logical conversations using original-speed cat calls, the A-to-B PCM was altered by +140 ppm or −160 ppm. Both independent responders asked for evidence, received the protected premise with six erased calls and returned `true` or `false` as dictated by the private clue. All eight replies arrived while both pipes were open. These are software simulations. Device playback and actual telephone transport have yet to be measured.

Run `python experiments/benchmark_live_clock.py --out runs/live-clock.json --demo runs/received-g711.wav` with the preparation dependencies. Use the same script against dev14 for the fixed-clock baseline. Run `python examples/logic/pcm_dialogue_demo.py --carrier natural-meow --clock-ppm 140 --word-ids` and use `--clock-ppm=-160 --deny` for the opposite clue. [Per-trial results and decoded contents](experiments/results/live-clock-dev15.json)

## Count quantifiers · 0.2.0.dev16

All 94 source tests passed. The count truth tables matched explicit Boolean formulas in 5,802 comparisons covering every pattern of missing, positive, negative and conflicting evidence on domains with up to four objects. Tests also cover evidence-driven follow-ups, rule provenance, an actual SQLite action gate, invalid thresholds and compact-wire compatibility with previously transmitted numeric heads. The installed dev16 wheel reproduced all four outcomes in the short-carrier demo.

Chinese and English versions of “Are at least two rooms quiet and free?” compiled to one exact request. The short and natural-speed carriers sent it to four independently started receivers each. Their decoded replies were `true`, `unknown`, `both` and `false`. The unknown reply named only `quiet(lounge)` as the readout to verify. The questions lasted 66.67 and 178.54 seconds, respectively. A combined short-carrier recording scanned to the same request and unknown reply and generated SRT captions.

For a separate declared eight-device domain, the direct “at least four ready” query produced 33.63 seconds of audio versus 196.47 seconds for the explicit formula listing all 70 combinations. On the 12-device case the expanded canonical form exceeded the 8,192-byte frame limit. Direct counts used the same 74 canonical bytes for the tested domains of 4, 8, 12 and 64 items. These results use generated fixtures, a shared declared domain and local WAV audio.

Run `python examples/logic/counting_demo.py` with either carrier and `python experiments/benchmark_counting.py --out runs/counting.json`. [Decoded exchanges and benchmark](experiments/results/counting-dev16.json)

## Multilingual word senses · 0.2.0.dev17

The importer built an index from the pinned Open English WordNet 2025 release and three official OMW 2.0 archives. In the selected release, 58,020 normalized Simplified Chinese spellings, 86,098 Japanese spellings and 70,167 Spanish spellings aligned with 38,878, 50,818 and 67,827 English concepts respectively. The counts may overlap across languages. The report includes the pre-alignment counts and pinned hashes. The English index contains 107,519 concepts and 127,311 normalized spellings.

Within each of `short-meow` and `natural-meow`, four language combinations produced byte-identical WAVs for the selected cat and mammal senses. An independent process using the pre-existing English-only database recovered both IDs and answered `true`. The question occupied 45.43 seconds or 121.66 seconds depending on carrier. The combined short request and actual receipt scanned back to the same two packets. A Spanish `banco` lookup produced 11 candidates and withheld audio. Selecting its bank and bench meanings yielded two different WAVs, for which the English-only receiver returned `true` and `unknown` to the same category question.

All 96 source tests passed. They cover unmatched senses, unrecognized or repeated archive inputs, explicit confirmation, ambiguous spellings and the absence of a partial index when an import fails. The installed dev17 wheel rebuilt the same counts in 22.692 seconds on the Windows test machine. The SQLite file took 73,150,464 bytes, and the wheel reproduced the independent WAV exchanges. Run `python examples/logic/multilingual_demo.py oewn-2025-multi.sqlite oewn-2025.sqlite` after the documented imports. [Reported counts and decoded cases](experiments/results/multilingual-dev17.json)

## Default recorded-cat demo · 0.2.0.dev18

All 98 source tests passed. A fresh Windows virtual environment used only the AWLP, NumPy 2.2.6 and msgspec 0.21.1 wheels and installed offline. Its `awlp-demo` launcher completed the default exchange from installed code. The default source run encoded 130 compact JSON bytes into 55 canonical AWLP bytes and reported a 45.43-second request and 26.55-second reply. The waveform charts use the recorded samples. The published acoustic symbol list was read from the sent PCM slots.

The demo was rendered in Chromium at 1280 × 1050 and 500 × 1100. Both audio elements reported their expected durations and started muted playback in the browser test. A request with `x=110` decoded exactly and returned `rejected` over both FSK and natural-speed cat calls. The seeded −30 dB software-noise attempt returned an unsuccessful transport result and preserved the received audio and reports. These checks cover WAV transport and browser playback. Physical microphone and phone reception remain untested.

Run `awlp-demo --no-browser`, `awlp-demo --no-browser --carrier fsk --x 110` or `awlp-demo --no-browser --snr -30 --seed 42`. [Recorded cases](experiments/results/default-demo-dev18.json)

## Softer original-speed cat calls · 0.2.0.dev19

All 100 tests passed on Windows with Python 3.13.7 and NumPy 2.2.6. The new tests check all 64 symbols, the exported single-call WAV, wrong-carrier rejection and recovery of a mixed recording by both the file scanner and streaming receiver. The share of energy at or above 2100 Hz dropped by 13.74 to 18.13 dB across the eight calls. The absolute PCM peak dropped from 10000 to 6000, about 4.44 dB. The source lengths and playback speed were preserved.

Six full messages were each sent through four seeded 8 kHz G.711 μ-law simulations per carrier. The plain and softened carriers each recovered 24 of 24 messages exactly at the tested 10 and 16 dB SNR, with simulated clock drift of ±120 ppm. Frame duration was identical between the two carriers. Frames in the tested corpus took 58.46 to 153.26 seconds to play. These trials cover the software channel and do not measure listener preference or physical phone reception.

The independent live receiver returned `ready`, `unknown`, `true` and `closed` with the input pipe open. The follow-up evidence used the existing protected carrier with six erased slots. In a second, all-gentle WAV run with the contrary premise, the receiver answered `unknown` and then `false`. An offline Windows wheel installation reproduced the standalone preview byte for byte and delivered the coordinate request and acknowledgment in 121.66 and 71.10 seconds of audio.

Run `python experiments/benchmark_natural_meows.py --gentle --out runs/gentle-meow.json` with the preparation dependencies. [Per-clip measurements and scored captures](experiments/results/gentle-meow-dev19.json)

## Single-byte logic tokens · 0.2.0.dev20

The paired corpus includes 16 previously recorded dialogue messages with positive and negative premises, one stand-alone logic question, one guarded action and five free-text controls. Both modes use the same original-speed gentle cat recordings. The baseline already enables the earlier public word IDs and compact text. All 46 files decoded to their exact canonical AWLP frames.

Across the 23 messages, the selected encodings used 1,063 calls instead of 1,167, reducing playback by 164.32 seconds (8.9%). Eight messages used fewer calls and 15 used the same count. The stand-alone question used 33 calls and 52.14 seconds, down from 53 calls and 83.74 seconds. The guarded action used 85 calls and 134.30 seconds, down from 105 calls and 165.90 seconds. These are WAV durations and do not measure physical transmission latency or model token usage.

The independent live dialogue completed four exchanges before EOF. It returned `ready`, `unknown`, `true` and `closed`. The evidence turn switched to the protected carrier and muted six slots. Subsequent file scans recovered all eight canonical frames from the two recorded tracks. All 102 tests passed on Windows. The regression suite covers the published golden bytes, token substitution, all reserved negative integer literals and the combined zlib and logic format.

Run `python experiments/benchmark_dense_logic.py --out runs/dense-logic.json --samples runs/dense-samples` and `python examples/logic/pcm_dialogue_demo.py --carrier gentle-meow --dense-logic`. [Per-message measurements and exact test inputs](experiments/results/dense-logic-dev20.json)

## Short pauses between original-speed calls · 0.2.0.dev21

All 104 Windows source tests passed. The added tests check that each of the 64 symbols contains the entire softened recording, reject a truncated final call, and recover adjacent recordings with different carrier layouts. The reported rendered symbols are read back from the actual WAV, including when durations vary.

Six paired messages used the same body options and complete recordings. Total playback fell from 521.40 to 356.88 seconds (31.6%). The 33-call logic question went from 52.14 to 36.73 seconds. The Chinese conditional text went from 58.46 to 40.16 seconds. Both carriers decoded all 24 exact messages in the same seeded 8 kHz G.711 μ-law simulations at 10 and 16 dB SNR with ±120 ppm clock drift. The unchanged clean WAV results and phone simulation are reproducible from the inputs below.

An offline coordinate demo sent an 83.74-second rhythmic frame and received a 47.31-second acknowledgment. Independent live logic endpoints exchanged four request and reply pairs before EOF with a simulated +140 ppm transmit clock error. The evidence turn used the existing protected carrier with six erased calls. WAV scans recovered the same eight canonical frames. These measurements cover local files, open PCM pipes and a narrowband simulation.

Run `python experiments/benchmark_natural_meows.py --rhythmic --out runs/rhythmic-meow.json` and `python examples/logic/pcm_dialogue_demo.py --carrier rhythmic-meow --dense-logic --clock-ppm 140`. [Durations and scored captures](experiments/results/rhythmic-meow-dev21.json)

## Bilingual question words and domain membership · 0.2.0.dev22

All 107 Windows tests passed. The new tests check bilingual equivalence, two simultaneous argument bindings, same-place reference, ambiguous references, existential and universal scope, negation across a universal, and mismatched domain members. Matching members in a different order and extra unused domains are accepted. Changing the domain after drafting triggers a separate send-side validation error.

The same 103.56-second original-speed rhythmic WAV reached three independent receivers. The Chinese and English forms produced identical canonical messages. The western receiver found the sample in the west lab and the eastern receiver found it in the east lab. Both returned an unknown result for the hub and conflicting evidence for the corridor. Removing one place from the receiving domain yielded `domain-mismatch` over the audio reply. Separate WAV scans recovered the exact question and all three replies. Reply audio took 200.79, 205.77 and 57.63 seconds.

The existing bilingual count demo still returned `true`, `unknown`, `both` and `false` through separate WAV receivers. This milestone tests controlled question forms and local WAV exchange. Run `python examples/logic/question_words_demo.py`. [Source phrasing and decoded results](experiments/results/question-words-dev22.json)

## Compact binding replies · 0.2.0.dev23

Two independent listeners answered the same location question using their own evidence. After decoding each compact reply, the demo encoded that exact reply with the preceding dense-logic mode. Both versions produced the same canonical bytes for each receiver, including its message ID, every candidate row and the complete lists of evidence and missing observations.

| Receiver | Previous body | Compact body | Previous WAV | Compact WAV |
|---|---:|---:|---:|---:|
| Western facts | 137 bytes | 65 bytes | 199.49 s | 102.58 s |
| Eastern facts | 137 bytes | 65 bytes | 204.90 s | 104.25 s |
| Mismatched domain | 35 bytes | 35 bytes | 57.46 s | 57.46 s |

The source audio carrier was rhythmic original-speed cat calls for every pair. A scan of the shorter western reply recovered the entire frame and exported subtitles. In a separate open-pipe run an independent listener returned `ready`, all four candidate states, and `closed` before EOF. All 112 Windows tests passed. The regression suite checks signed values, optional sessions, row and proof order, empty and missing evidence, invalid row masks, CRC rejection and the compressed variant.

Run `python examples/logic/question_words_demo.py --compact-bindings`. [Paired measured results](experiments/results/compact-bindings-dev23.json)

## Compact logic questions · 0.2.0.dev24

The same bilingual location question was transmitted in both formats on the rhythmic original-speed carrier. Both files decoded to the identical canonical request. Body size fell from 69 to 50 bytes and playback from 103.56 to 83.20 seconds (19.7%). The independent western and eastern listeners returned different supported locations. The third listener had a different candidate domain and still returned `domain-mismatch`. The question and a reply were decoded separately from the resulting WAVs to produce subtitles.

All 115 Windows tests passed. The focused tests verify all 15 public domain codes against the published membership, custom full fingerprints, deeply nested variable scopes, numeric literals, invalid references and CRC failures. The targeted tests also decoded both the raw and zlib variants through WAV. These measurements cover local files and the original acoustic samples.

Run `python examples/logic/question_words_demo.py --compact-questions --compact-bindings`. [Question comparison and independent replies](experiments/results/compact-questions-dev24.json)

## Domain agreement across dialogue turns · 0.2.0.dev25

All 118 Windows tests passed. The added tests check independent scope agreement, rejection when candidate membership differs at opening or changes after a successful turn, rejection of an unnegotiated domain, and a valid close after a mismatched request.

Two independent processes on open PCM pipes completed five exchanges in the matched run. The listener confirmed the scope, requested evidence about the west lab, identified the west lab after receiving the clue, answered a new quantified question, and closed. In the mismatched run the listener returned `domain-mismatch` to the first message. Separate scans of the two original-speed cat-call recordings recovered all twelve complete frames and reproduced their canonical bytes. The matched WAV lasted 675.583 seconds and the rejected opening lasted 98.447 seconds.

Run `python examples/logic/scoped_dialogue_demo.py` and repeat with `--mismatch`. [Recorded messages and timings](experiments/results/scoped-dialogue-dev25.json)

## Binding-table updates · 0.2.0.dev26

In the open-pipe dialogue, the sample's location became supported after the initiator supplied the missing west-lab evidence. The responder sent one changed row. The initiator restored all four candidates with the correct evidence. On the same original-speed cat carrier, the measured update took 67.39 seconds and a full optimized encoding of that exact reconstructed reply took 122.15 seconds. The reference decoding confirmed equal canonical bytes.

A separate scan recovered all ten messages from the 625.973-second dialogue. With `--expand-dialogue`, the result table reconstructed by the scanner matched the initiator's full answer, and the raw update was retained. All 121 Windows tests passed. Tests cover a chain of updates, CRC and erroneous-base rejection, duplicate rows, deterministic retry, full scalar fallback, and a recording that begins after the necessary base reply.

Run `python examples/logic/scoped_dialogue_demo.py --delta`. [Decoded frames and matched playback measurements](experiments/results/binding-deltas-dev26.json)

## Interactive dialogue originator · 0.2.0.dev27

All 124 Windows tests passed. Two production commands running in separate processes exchanged five turns over local PCM pipes. The reply states were `ready`, `bindings`, `bindings`, `true`, and `closed`. An ambiguous question stayed at the initiator for clarification. Independent scans recovered all ten frames from the two endpoint WAVs. The recordings lasted 294.46 and 327.57 seconds. The timeout test compared the retried PCM with the original byte for byte. Microphone switching was tested with a simulated device.

Run `python examples/logic/console_dialogue_demo.py`. [Measured durations and decoded events](experiments/results/console-dialogue-dev27.json)

### Listening check

The archived `fast` sample contains one recorded call followed by 2.464 seconds of samples that exactly match the 1000 and 2000 Hz BFSK symbols. The replacement short chat sample lasted 8.04 seconds. Each of its six slots matched a softened original-speed recording followed by digital silence, and WAV decoding recovered `我看到窗帘在动。你觉得是风吹的吗？`. A separate 34.38-second `rhythmic-meow` packet recovered the free-text utterance `雨停了吗？` through both direct WAV decoding and scanning. All 33 slots in that file matched the cat-call templates sample for sample.

The production `chat` command also uses the softer recordings. With `--sound knock`, the two processes produced seven decoded turns in 44.88 seconds and agreed to inspect the window. With `--sound patter`, they produced five decoded turns in 28.13 seconds and decided to keep listening. The regression test verifies the recorded-and-silence content of each slot and decodes an earlier unsoftened rendition. These listening checks used local files.

## Lossless Han text · 0.2.0.dev28

All 127 Windows tests passed. An exhaustive character-level check round-tripped all 1,112,064 Unicode scalar values. Envelope tests verify exact text and context, a fixed byte vector, malformed input rejection, the canonical CRC and live PCM decoding.

Eight fixed utterances were encoded as both `--compact-text` and `--han-text` on the same `rhythmic-meow` carrier. An independent WAV receiver recovered identical canonical bytes in all 16 clean trials. Five utterances used fewer calls. The English, Japanese and rare-character samples kept their earlier envelopes. The rain question went from 33 calls and 34.38 seconds to 29 calls and 31.76 seconds. The conditional sentence went from 37 calls and 39.92 seconds to 29 calls and 32.39 seconds. With both encoding options, all 16 G.711 captures recovered the original messages at the two specified noise and clock-drift settings. These hand-selected cases do not estimate performance over general language or a live call.

Install `experiments/requirements-meow-prep.txt` and run `python experiments/benchmark_han_text.py --audio-dir runs/han-benchmark --out runs/han-benchmark/results.json`. [Paired WAV timings and simulated channel results](experiments/results/han-text-dev28.json)

## References across dialogue turns · 0.2.0.dev29

Two independent processes exchanged seven requests and seven replies over PCM using the same softened original-speed recordings. The initiator resolved 「那里」 to the supported location and 「它」 to the named sample. When the receiver returned two possible owners, the ambiguous follow-up stayed in the local clarification log. Independent WAV scans recovered all 14 frames and verified the canonical bytes. The extracted 44.52-second follow-up also decoded as the complete question `not closed(lab)` with the prior reply ID. A separate run on the short recorded-call carrier reproduced all 14 frames with a dev28 receiver. These checks used local pipes and WAV recordings.

All 131 Windows tests passed. Tests exercise incomplete and duplicate binding rows, unresolved and contradictory candidates, precedence for mentions within the current question, named objects in a negative answer, and a delayed reply during an evidence update. The original evidence follow-up scenario also completed with all ten frames verified.

Run `python examples/logic/console_dialogue_demo.py --referents`. [Recorded states, timing and exact decoded messages](experiments/results/referents-dev29.json)

## Premise correction · 0.2.0.dev30

Two independent endpoints exchanged eight requests and eight replies in PCM. The active answer went from unknown to true after supply, back to unknown after withdrawal, then from true to false after an atomic reversal. A subsequent question returned the responder's independent evidence `private-close`. Separate scans recovered all 16 canonical frames. A 43.50-second withdrawal clip and a 53.02-second correction clip each independently decoded to the original structured request.

A dev30 initiator completed standard questions with an installed dev29 responder. The revision capability was absent in the ready reply, and an attempted revision produced a local `revision-not-negotiated` diagnostic with no request frame. All 134 Windows tests passed. The targeted tests exercised invalid or unnegotiated corrections, exact retries, stale contexts and preservation of private evidence. These checks used local pipes and WAV recordings.

Run `python examples/logic/console_dialogue_demo.py --revision`. [Recorded states, timing and exact decoded messages](experiments/results/revision-dev30.json)

## Relative dialogue identifiers · 0.2.0.dev31

Two independent PCM runs each produced 16 CRC-verified frames and the same sequence of reply states. Total WAV playback including session opening was 1012.58 seconds with ordinary headers and 832.79 seconds with negotiated relative headers. The opening exchange alone took 303.18 and 313.09 seconds, respectively. These runs had independently assigned session IDs and report audio duration, not wall-clock processing time.

A separate controlled comparison re-encoded the same 14 post-opening messages from the negotiated run with both header choices. All 28 WAV files independently decoded to identical canonical messages for their pair. Total playback fell from 695.49 to 519.70 seconds. The correction request fell from 51.06 to 38.71 seconds. All 136 Windows tests passed, including identifier wraparound, a gap after an error, an exhausted offset range, bad offsets and CRC failures. An installed dev30 responder also completed ordinary turns when it did not confirm the capability. Physical call behavior remains unverified.

Run the `--revision` demo with and without `--compact-turns`. Pass the two output directories containing `decoded.json` as `--baseline` and `--negotiated` to `python experiments/benchmark_compact_turns.py`, and set `--audio-dir` and `--out` for the paired WAV files and report. [Measured timings and canonical messages](experiments/results/compact-turns-dev31.json)

## Compact session opening · 0.2.0.dev32

Two independent PCM runs with revision and relative turn IDs used the same vocabulary, domain and carrier. The ordinary opening occupied 317.58 seconds of WAV playback and the compact opening occupied 64.17 seconds. Full playback including subsequent turns was 841.41 and 591.71 seconds. Both runs completed all eight exchanges and independently scanned all 16 frames. Session IDs were independently assigned. These are audio durations rather than computation times.

In a byte-for-byte controlled comparison, the two opening messages from the compact run were also encoded using the generic envelope. All four WAV files decoded independently to the corresponding original canonical message. On this fixed pair, the generic envelope including the new capability field took 566.51 seconds and the compact representation took 64.17 seconds. The installed dev31 decoder recovered the ordinary opening and rejected the explicit dev32 compact opening. All 138 Windows tests passed. The targeted cases cover public and custom fingerprints, unscoped and scoped openings, unknown capability flags and CRC failure. Physical calls were outside this local experiment.

Run the `--revision --compact-turns` demo with and without `--compact-open`. Measure the two output directories with `python experiments/benchmark_compact_turns.py --opening`. [Measured openings and exact decoded messages](experiments/results/compact-open-dev32.json)

## Voice channel reception · 0.2.0.dev33

Five fixed messages cover session opening, confirmation, correction, a grounded follow-up and Han text. Both decoder versions received the same WAV files. The experiment added leading/trailing silence, applied a deterministic gain pattern, and compared Opus in `voip` mode at nominal 8 or 12 kbit/s. Separate trials inserted, deleted or replaced 20 ms at 5.73 seconds in each file. The replacement kept the playout duration. Opus was decoded to 16 kHz, and sample edits used the 24 kHz source.

| Trial | Direct WAV, dev32 → dev33 | Scan, dev32 → dev33 | Incremental PCM, dev32 → dev33 |
|---|---:|---:|---:|
| Opus 8 kbit/s plus gain | 2/5 → 5/5 | 3/5 → 5/5 | 3/5 → 5/5 |
| Insert 20 ms | 0/5 → 5/5 | 0/5 → 5/5 | 0/5 → 5/5 |
| Delete 20 ms | 0/5 → 5/5 | 5/5 → 5/5 | — |
| Padded, gain only, mute or Opus 12 kbit/s | 20/20 → 20/20 | 20/20 → 20/20 | — |

The evaluator checks every decoded message against the original canonical bytes and rejects duplicate or altered output. All 140 Windows tests passed. These figures concern the given samples, edit position and FFmpeg settings. Recovery on a physical phone call remains unverified.

Install `experiments/requirements-meow-prep.txt` and run `python experiments/benchmark_voice_channel.py --audio-dir runs/voice-trials --out runs/voice-trials.json`. To repeat the version comparison, pass the executable of an environment with dev32 installed as `--reference-python`. [Parameters and per-message results](experiments/results/voice-channel-dev33.json)

## Automatic retransmission · 0.2.0.dev34

Two independent console processes exchanged only PCM. The relay removed the second outgoing request and the third outgoing reply. The initiator automatically resent each affected request once. The two retransmitted requests and the cached evidence response matched the original PCM bytes exactly. Independent WAV scans verified seven emitted requests, six emitted replies, six delivered requests and five delivered replies. The accepted states were ready, unknown, true, false and closed. The confirmed premise was subsequently corrected successfully.

All 142 Windows tests passed. The focused cases cover a timeout measured after playback, the retry limit, recovery with `/retry`, and termination after a matched error response. The demonstration uses 15 seconds of wall-clock reply timeout on a non-real-time PCM pipe. Physical audio tests must account for reply playback duration.

Run `python examples/logic/retry_dialogue_demo.py`. [Recorded counts, timings and decoded messages](experiments/results/retry-dialogue-dev34.json)

## Composable definitions · 0.2.0.dev35

The 140.71-second rhythmic-meow question carries definitions for “can enter” and “can hand over”. Four independent receiver processes decoded that WAV against separate local facts. Their reply WAVs decoded to true, false, both and unknown with the correct request reference. The reply evidence identified the actual local facts. The unknown reply requested `closed(lab)`.

An independent duplex run sent the same definitions as part of a structured `/ask`. This receiver initially lacked `authorized(lab)`. A subsequent `/supply` sent that fact and the receiver answered true with the original local facts and `premise:0` as its proof. Both endpoint recordings independently decoded to the eight expected messages, with zero transfer of definition or knowledge files between the processes.

All 147 Windows tests passed. The focused tests cover definition ordering, scope leakage, argument binding, all four states, rejecting redefinition and unsupported premises, domain hashes and exact canonical bytes across compact encoding and decoding.

Run `python examples/logic/definitions_demo.py` and `python examples/logic/console_dialogue_demo.py --definitions --compact-turns --compact-open`. [Recorded timings, evidence and decoded messages](experiments/results/definitions-dev35.json)

## Single recorded calls · 0.2.0.dev36

All 151 tests passed in 94.316 s on Windows with Python 3.13.7. The focused tests verify sample equality to one softened call plus silence for each cue, codebook mappings, gain and onset offset with seeded 12 dB Gaussian noise in a 16 kHz stereo WAV, and rejection of silence, an electronic tone, unenrolled recordings, two equally strong calls and an overlong capture.

An independent receiver process decoded the same question waveform in two runs. The receiver with private readiness returned `acknowledged`. The other returned `wait`. The initiator decoded both reply files. The request lasted 1.050 s including padding and the replies lasted 1.293 s and 1.240 s. The example writes captions from the decoded cues.

Separate CLI receipts recovered four enrolled calls at both 8 and 12 kbit/s Opus VOIP and rejected four other recordings at both rates. These are controlled file trials at 16 kHz output. Hardware, live calls, and recordings of cats outside the supplied test assets remain unmeasured.

Run `python examples/logic/single_meow_demo.py --out runs/single-meow` and `python experiments/benchmark_single_meow.py --out runs/single-meow-opus`. [Decoded cues and timing](experiments/results/single-meow-dev36.json) · [Opus trials](experiments/results/single-meow-opus-dev36.json)

## Reusable dialogue definitions · 0.2.0.dev37

Two paired Windows CPython 3.13.7 runs used independent production dialogue processes and 24 kHz duplex PCM. Each sent the same three queries and evidence to the same local knowledge base. One registered two declarations first. The other sent those declarations in every question. The receiver initially requested `authorized(lab)`, proved the first question after receiving it, refuted the second, and requested the missing authorization again in the third. Both runs produced the same proofs and requests for evidence. A separate scan confirmed all 26 canonical frames from the four captured WAV tracks.

The first question was 43.84 s with the confirmed reference and 141.98 s with inline declarations. All three queries took 138.04 s with references and 435.55 s with inline declarations. Across both directions and all stages, including setup, evidence and closure, the paired recordings lasted 616.40 s and 739.25 s. These are playback durations for this fixture, measured from the emitted PCM.

All 154 source tests passed in 95.808 s. Focused tests check handshake negotiation, exact canonical round trips in both header forms, CRC rejection, forged confirmation, scope rejection, duplicate requests, replacement and stale references, and the lifetime of temporary evidence. No live phone or direct Dot test was run.

Run `python examples/logic/console_dialogue_demo.py --compare-shared-definitions`. [Decoded messages, proofs and sample counts](experiments/results/shared-definitions-dev37.json)

## Indexed definitions · 0.2.0.dev38

Two independent-process PCM runs used the same two declarations, three queries, one supplied premise and the same receiver knowledge. Both independently scanned recordings matched all 28 canonical packets. Expanding the indexed predicates recovered the same formulas. Both runs produced the same unavailable facts, proof and refutation.

The named questions occupied 27, 32 and 27 body bytes including CRC. The indexed questions used the new packed layout at 14, 20 and 15 bytes. The shorter bodies reduced the calls for these questions from 131 to 83. Playback duration of the queries was 140.18 s and 89.86 s in this pair. The first question was 44.76 s and 27.00 s. Across both directions and all stages, the recordings lasted 628.39 s and 567.80 s. Timing depends on the transmitted identifiers and call lengths.

All 157 source tests passed in 95.732 s on Windows. The focused cases cover capability confirmation, slot resolution and rejection, proof equality, scope under quantifiers, preserved arithmetic, identifier wraparound, malformed bytes and CRC errors. The first indexed WAV also decoded to the same canonical packet after Opus VOIP compression at 8 and 12 kbit/s, decoded back to 16 kHz PCM16. No phone or Dot run was performed.

Run `python examples/logic/console_dialogue_demo.py --compare-indexed-definitions`. The paired clip can be processed with `opus` from `experiments/benchmark_voice_channel.py`. [Paired sample counts and decoded replies](experiments/results/indexed-definitions-dev38.json) · [Opus results](experiments/results/indexed-definitions-opus-dev38.json)

## Explicit bilingual scopes · 0.2.0.dev39

Nine Chinese–English pairs produced byte-identical canonical requests in Windows CPython 3.13.7. The case set covers quantifier order, cardinality, negation, conditioned location and task queries, free answer bindings, and missing delivery evidence. Independent processes used the question WAV and receiver-owned knowledge to generate answers. All 18 WAV frames decoded as expected. The ownership questions took 95.22 s and 95.76 s. Their decoded replies used private evidence for true and false respectively. A separate dev38 receiver decoded the same question WAVs and returned the same proof and refutation.

An independent truth oracle exhausted the four positive/negative states for each of six ownership facts. All 8,192 evaluations across 4,096 assignments agreed with the oracle. This is an exhaustive test of that finite fixture. The audio run used nine selected question-and-reply cases.

All 160 source tests passed in 90.559 s. The focused tests include variable name normalization across languages, type and scope rejection, compact wire round trips, and preserving distinctions among counting, negation and free result bindings. Phone and Dot tests remain open.

Run `python examples/logic/scoped_intent_demo.py --out runs/scoped-intent` and `python experiments/benchmark_scope_semantics.py --out runs/scoped-intent/model-check.json`. [Decoded WAV results](experiments/results/scoped-intent-dev39.json) · [Exhaustive finite evidence results](experiments/results/scope-semantics-dev39.json)

## Packed questions · 0.2.0.dev40

On Windows with CPython 3.13.7, paired independent endpoints ran the nine scoped bilingual cases with the same IDs, private receiver data and rhythmic cat carrier. All 36 question and reply WAVs were decoded. Paired questions recovered identical canonical frames and paired replies matched in status, evidence and context. Every question recording matched the selected payload's emitted PCM bytes.

The total selected body length including CRC fell from 499 to 195 bytes. The questions went from 717 to 321 calls and from 813.51 to 361.95 s of audio. “Does each person own some item?” went from 85 to 37 calls and from 95.22 to 41.26 s. “Does everyone own the same item?” went from 95.76 to 41.59 s and gave the same refutation. Both shortened questions recovered exact frames after simulated file transport with Opus VOIP at 8 and 12 kbit/s, decoded to 16 kHz PCM16. Phone and Dot tests remain open.

The 165-test source suite passed in 99.085 s. Focused tests establish the fixed packed byte layout, Unicode and custom fingerprints, signed limits and arithmetic, fallback for unsupported fields, rejection of CRC or layout errors, and equality across direct WAV decoding, scanning, and incremental PCM reception.

Run `python examples/logic/scoped_intent_demo.py --compare-packed-questions --out runs/packed-questions`. The two packed WAV samples can be processed with `opus` from `experiments/benchmark_voice_channel.py`. [Paired WAV results](experiments/results/packed-questions-dev40.json) · [Opus file trials](experiments/results/packed-questions-opus-dev40.json)

## Packed replies · 0.2.0.dev41

Ten independent Windows CPython 3.13.7 reasoner runs produced confirmed, refuted, conflicting and unresolved conclusions and a table of candidates. Each packed reply's exact canonical frame was then re-encoded with the previous options. Both WAV variants decoded to identical bytes, preserving the reply ID, context, evidence, refutations, and requested facts. The recorded PCM of each variant matched the selected payload.

Total reply time fell from 487.21 to 363.28 s, total calls from 442 to 334, and selected body length including CRC from 280 to 201 bytes. The two-fact clarification fell from 67.30 to 40.07 s. The result table fell from 67.43 to 40.27 s. The conflicting closure reply with a custom proof identifier fell from 72.57 to 68.90 s. The table and clarification recovered exact canonical messages after 8 and 12 kbit/s Opus VOIP file compression, decoded to 16 kHz PCM16.

A separate bidirectional PCM run with independently executing endpoints decoded eight frames. It selected two packed relative replies with the states `unknown` and `true`. The first requested missing authorization, and the second cited that temporary premise along with private receiver facts. The full suite passed 170 tests in 98.001 seconds. Focused cases cover all result states, exact proof lists, Unicode proof references, table columns and values, identifier wraparound, malformed bytes, and both file and incremental reception. Phone and Dot remain unverified.

Run `python examples/logic/packed_reply_demo.py --out runs/packed-replies` and `python examples/logic/console_dialogue_demo.py --definitions --compact-turns --compact-open --packed-replies`. The packed WAV samples can be processed with `opus` from `experiments/benchmark_voice_channel.py`. [Paired WAV results](experiments/results/packed-replies-dev41.json) · [Duplex run](experiments/results/packed-replies-dialogue-dev41.json) · [Opus file trials](experiments/results/packed-replies-opus-dev41.json)

## Brief original-speed clips · 0.2.0.dev42

Six equal-payload comparisons on Windows CPython 3.13.7 used the same message bytes, codec options and number of calls. Playback time fell from 287.54 to 172.92 s. The nested ownership question fell from 41.26 to 24.42 s, with 37 calls on both carriers. The single-call preview of recording 7 fell from 0.715 to 0.420 s. Unit tests verify that the center of every new excerpt matches a contiguous segment of the existing softened recording and that both edges reach zero.

Direct and scan reception each recovered all 48 trials covering both carriers, six payloads and four conditions. The conditions were clean WAV, 300–3400 Hz with seeded 20 dB Gaussian noise and padding, and padded Opus VOIP at 8 and 12 kbit/s decoded at 16 kHz. Streaming was checked on the clean and 8 kbit/s cases, with all 24 frames matching. A separate randomized sequence of the 64 brief symbols recovered all 64 through 8 kbit/s with known alignment. These are file and PCM trials. Room acoustics, phone calls, and listening preference remain unverified.

Two independent live endpoints exchanged eight verified frames over duplex PCM with `brief-meow`. The receiver requested missing authorization and subsequently cited the supplied fact in its reply. All 173 source tests passed in 144.509 seconds. Tests include every acoustic symbol, the exact cropped waveform, the preview command, and mixed recordings using the short and full-length carriers.

Run `python experiments/benchmark_brief_meow.py --out runs/brief-benchmark` and `python examples/logic/console_dialogue_demo.py --definitions --compact-open --compact-turns --packed-replies --carrier brief-meow`. [Channel comparison](experiments/results/brief-meow-dev42.json) · [Duplex run](experiments/results/brief-meow-dialogue-dev42.json)

## Protected short original-speed clips · 0.2.0.dev43

Three equal-payload comparisons on Windows CPython 3.13.7 exercised ownership, missing evidence and conflicting evidence. There were 66 direct WAV trials, 66 scan trials and 18 incremental trials, including deliberately undecodable frames. For each protected frame, both file methods recovered the exact message after two muted header slots, six or twelve consecutive muted body slots, combined header and body muting, or a one-symbol substitution. The tested preamble mute, three header erasures, thirteen consecutive body erasures and removal of an entire timed slot were rejected. The ordinary brief carrier recovered the clean controls and rejected the damaged frames.

With FFmpeg 9.0.2, all three protected messages recovered exactly in direct, scan and incremental reception after combined muting, padding and 8 kbit/s Opus VOIP compression. All three ordinary brief frames with the same fault conditions were rejected. Parity increased the short frames from 37 to 51 calls and from 24.42 to 33.66 s. The conflicting evidence frame went from 65 to 91 calls and from 42.90 to 60.06 s.

Two independent subprocesses sent and received eight matching canonical frames over duplex PCM. With two header slots and twelve consecutive body slots muted in the question, the receiver recovered the query and requested missing authorization. After an evidence update it returned true with the premise reference. Six slots were muted in that reply. Both frames passed integrity verification without retransmission. File and PCM trials leave room acoustics, telephone calls and Dot capture unverified.

All 175 source tests passed in 175.498 s. Focused tests verify waveform identity across the two short carriers, erasure and error correction, and rejection above capacity. Run `python experiments/benchmark_protected_brief.py --out runs/protected-brief/comparison` and `python examples/logic/protected_brief_demo.py --out runs/protected-brief/dialogue`. [Channel comparison](experiments/results/protected-brief-dev43.json) · [Duplex run](experiments/results/protected-brief-dialogue-dev43.json)

## Original-speed audio at first run · 0.2.0.dev44

On Windows CPython 3.13.7, `awlp-demo --no-browser` gave the receiver only a `brief-meow` request WAV. The independent receiver decoded the exact request `(32, 56, 0.93)` and returned an accepted reply with the correct context. The initiator decoded that reply. Every slot of both WAVs matched an original-speed acoustic template at the sample level. The request took 77 calls and 50.82 s of audio. The reply took 45 calls and 29.70 s. The request's canonical frame occupied 55 bytes and the same message as compact JSON occupied 131 bytes. A separate 21.78 s starter sample reproduced the exact Chinese text through direct and scan decoding.

The isolated cue measured 1.218 s including edge silence and had a peak of −22.281 dBFS. In two independent-process dialogues, the same check-in WAV elicited `acknowledged` or `wait` using the receiver's private readiness. The Opus VOIP file experiment used FFmpeg 9.0.2 to encode at 8 and 12 kbit/s and decode to 16 kHz PCM. Each of the four cue WAVs decoded correctly at both rates. All eight trials with unenrolled recordings were rejected. Telephone capture, room acoustics and listening preference remain unverified.

All 175 source tests passed in 219.620 s. The integration test independently re-decodes both default-demo tracks, and the cue tests cover new and legacy recordings, time offset, stereo resampling, noise and rejection.

Run `awlp-meow cue-send acknowledged cue.wav`, `awlp-meow cue-hear cue.wav`, `python examples/logic/single_meow_demo.py --out runs/quiet-cues` and `python experiments/benchmark_single_meow.py --out runs/quiet-opus`. [Default demo and blind samples](experiments/results/quiet-entry-dev44.json) · [Independent cue dialogue](experiments/results/quiet-cue-dialogue-dev44.json) · [Opus trial data](experiments/results/quiet-cue-opus-dev44.json)

## Compound assumptions and grounded references · 0.2.0.dev45

Two Windows CPython 3.13.7 processes exchanged five requests and five replies over duplex PCM using `brief-meow`. The initiator read only its own questions and the public vocabulary. The responder evaluated its private knowledge file. The first binding table returned the west laboratory as the unique known sample location. The subsequent route question referred to "there" and carried two ordered ground premises about authorization and a folder. The responder cited both premises, its private fact about the site being open and its private rule for the route. The same route question then returned `unknown` when asked without temporary premises.

Both entire tracks matched the ten canonical frames. The isolated assumption question used 45 calls and 29.70 s, and the isolated proof response used 65 calls and 42.90 s. An independently installed dev44 receiver decoded both isolated WAVs to the exact same messages. A separate replay of the previous referent scenario decoded fourteen messages and still withheld the ambiguous follow-up from transmission. The 17 intent tests passed, including Chinese and English byte equality, preserving explicit negation, using an entity named in an assumption, and asking for clarification on ambiguous referents, disjunctive assumptions or unresolved variables.

The full 177-test source suite passed in 194.661 s. Run `python examples/logic/console_dialogue_demo.py --assumptions --carrier brief-meow --compact-turns --compact-open --packed-replies`. The two isolated WAVs and SRTs are written beside the complete recordings. [Duplex and compatibility results](experiments/results/assumptions-dialogue-dev45.json)

## Open semantic codebook · 0.2.0.dev46

The machine-readable export validated 133 shared relation signatures in 15 groups and nine accepted speech act shapes. A new offline index built on Windows CPython 3.13.7 from four checksum-pinned source archives contained 107,519 English sense concepts, 127,311 English spelling keys and 88,075 hypernym links. The aligned Simplified Chinese, Japanese and Spanish layers contained 58,020, 86,098 and 70,167 spelling keys respectively. Language counts overlap in their underlying concepts.

Independent program invocations encoded and decoded a new moisture-related term and an explicit lexical classification over `brief-meow`. The moisture reply cited the received temporary premise and two private evidence identifiers. The lexical reply cited five exact sense identifiers. Source labels in four languages compiled to one byte-identical question. The entire moisture question took 211.86 s and its answer 50.82 s. The lexical question took 124.74 s and its answer 42.90 s. These timings reflect the current generic transport of open speech-act fields.

A separate two-process run expanded short Chinese and English follow-ups while preserving negation. All ten frames matched independent decode. The ambiguous utterance was clarified locally. The full 184-test source suite passed in 170.430 s. Coverage for the codebook includes all nine act schemas, codebook and domain mismatch, definition scope, separation of reports from evidence, and 80 comparisons of the five connectives over two independent four-valued facts. [Index and recorded exchanges](experiments/results/open-codebook-dev46.json) · [Short follow-up run](experiments/results/follow-ups-dev46.json)

## Open-codebook evidence dialogue · 0.2.0.dev47

Two Windows CPython 3.13.7 pairs independently received and sent raw PCM using `brief-meow`. The initiator used the same formal goal and explicit disclosure list in both pairs. It sent the definition once and the peer acknowledged it before the indexed question. The receiver with a sensor record and a private threshold rule requested authorization. The receiver with authorization evidence requested the moisture fact. Each initiator selected the requested ground evidence using what it decoded, and each receiver proved the same goal after one supplement. All 20 frames independently recovered from the recorded streams matched the canonical messages.

The sensor scenario took 219.78 s of request audio and 172.26 s of reply audio. The authorization scenario took 203.94 s and 137.94 s respectively. These are PCM simulation durations. Windows CLI validation uncovered a shutdown race involving buffered input in the reader thread. The production CLI now reads raw input on the initiator, and the successful results were recorded after that fix.

All 188 source tests passed in 162.383 s. Focused cases verify request-driven branching, unresolved facts, explicit disclosure, and retention of conflicting signs. Run `python examples/language/session_demo.py --out runs/open-session`. [Duplex evidence and traces](experiments/results/open-session-dev47.json)

## Natural-language goals · 0.2.0.dev48

On Windows CPython 3.13.7, one case used `collaborate --text` to ask about a newly defined condition for a film and a seal. A second case used `draft --out` followed by `collaborate --draft` to verify a count across a public set of prints. In both cases the endpoints ran independently, compared definitions or domain membership and supplied just the fact requested by the receiver. Both conclusions cited a receiver-owned fact and the received premise. All 18 protocol frames independently re-decoded as exact canonical messages. The first exchange used 307.56 s of total PCM and the second used 303.60 s.

Loopback connections were blocked in the execution environment. The reproducible test replaced `urllib.request.urlopen` in each drafting subprocess with a scripted HTTP transport substitute. It inspected three actual request payloads for the chat adapter, including absence of fixture-private facts and domains. The ambiguous case returned a clarification and no PCM. These checks exercise the integration and validation behaviour. The translation quality of a live model and a live HTTP connection remain unverified.

All 193 source tests passed in 178.190 s. Draft tests cover duplicate fields, unknown predicates, invalid arity, unbound variables, unauthorized domain names, ordered definitions, explicit temporary facts and lexical identity. Run `python examples/language/natural_session_demo.py --out runs/open-natural`. [Model-interface and PCM trace](experiments/results/open-draft-dev48.json)

## Compact open-codebook sessions · 0.2.0.dev49

On Windows CPython 3.13.7, four archived duplex conversations supplied 38 canonical messages. The benchmark wrote and independently decoded 76 WAVs with the same original-speed `brief-meow` carrier. Both encoders recovered all messages byte-for-byte. The legacy replay matched all four recorded durations. The new mode was selected on 31 messages. Total playback fell from 1,345.08 to 1,086.36 s, or 19.2%. An unscoped public opening went from 32 to 9 payload bytes and from 32.34 to 11.22 s. Scoped openings preserved the original domain fingerprints. The two default-mode opening WAVs also decoded exactly using a separately installed dev48.

Two new independent PCM sessions with the opt-in flag completed the same newly defined condition and counting tasks in 238.92 and 232.32 s of audio. All 18 frames re-decoded exactly, and the two proofs retained their private evidence and temporary premise. The model used the same disclosed scripted transport substitute as dev48. Four opted-in opening and query samples also decoded exactly by direct, scan and incremental reception after FFmpeg 9.0.2 Opus VOIP file compression at 8 kbit/s and conversion to mono 16 kHz PCM16. These measurements cover the recorded and simulated channels.

All 197 source tests passed in 181.921 s. Focused coverage includes public opening capabilities, a custom-opening fallback, signed integers, non-adjacent context, identifier wraparound, and direct and streaming audio on both ordinary and protected short carriers.

Run `python experiments/benchmark_session_wire.py --out runs/open-comparison.json` and `python examples/language/natural_session_demo.py --compact-session --out runs/open-compact`. The Opus trials used the `opus` helper from `experiments/benchmark_voice_channel.py` with the opening and query from both dev48 trace cases, encoded using the compact-session option on `brief-meow`. [Paired measurements](experiments/results/session-wire-dev49.json) · [Duplex trace](experiments/results/session-wire-duplex-dev49.json) · [Opus trials](experiments/results/session-wire-opus-dev49.json)

## Trace missing facts through rules · 0.2.0.dev50

On Windows CPython 3.13.7, two independent pairs used the same named goal, local proof rules and initiator evidence list. The default peer asked to confirm machine readiness and ended unknown because the sender only had the primary facts. With rule tracing enabled, the receiver matched the machine-specific rule, expanded the fixture rule and requested cover integrity and fixture verification. The sender supplied those two atoms in a single round. The receiver proved the result and cited both supplied premises, both local rule identifiers and its own power record.

All 18 frames from both independent PCM streams re-decoded exactly using the original-speed `brief-meow` carrier and compact session mode. Baseline playback was 200.64 s, and the session with the successful evidence round used 310.20 s. A separate standalone WAV round trip with `receive --askable` returned both exact grounded evidence requests in the decoded reply. Focused coverage includes allowed requests, cycles, refuted rule conditions, repeated head variables, domain membership, negative proof, query bindings and the tracing budget.

All 201 source tests passed in 185.094 s. Run `python examples/language/trace_session_demo.py --out runs/open-trace`. [Matched protocol traces](experiments/results/trace-needs-dev50.json)

## Conditional question plans · 0.2.0.dev51

On Windows CPython 3.13.7, two independent process pairs ran the same plan using original-speed `brief-meow` with compact session encoding. The receiver with an intact parcel requested verification evidence, proved the release condition and proceeded to the reinspection question. The second question independently requested the same evidence. The damaged parcel path refuted release using its own inspection and answered the replacement question. Both pairs sent one definition catalog and reused its confirmed reference in both transmitted questions. The unchosen question remained local.

All 24 frames from both PCM exchanges re-decoded as exact canonical messages. Simulated playback lasted 418.44 s for the intact branch with two supplementation turns and 275.88 s for the damaged branch. An additional local oracle crossed all 16 positive/negative evidence assignments to two conjuncts and verified selection of the exact true, false, unresolved or conflicting branch. Focused coverage checks skipped dependencies, early validation, union of referenced domains, question-local evidence and reservation of room for later questions and closure.

All 205 source tests passed in 180.935 s. Run `python examples/language/plan_demo.py --out runs/open-plan`. [Paired plan traces](experiments/results/open-plan-dev51.json)

## Conditional plans drafted from natural language · 0.2.0.dev52

On Windows CPython 3.13.7, the same Chinese request produced a checked plan via `collaborate --text` and via `draft --out` followed by `collaborate --draft`. The initiator selected the intact branch in the first exchange and the damaged branch in the second based on each independent receiver's answer. The mock provider was an HTTP transport substitute. Each receiver saw the generated cat-audio PCM and its own knowledge. Independent decoding recovered all 14 and 10 frames respectively, with 418.44 and 275.88 seconds of normal-speed audio. A plan with a circular reference was rejected before producing audio or a report. The three requests to the model substitute excluded the local evidence files.

All 207 source tests passed in 179.894 s. Run `python examples/language/natural_plan_demo.py --out runs/open-natural-plan`. [Draft and duplex traces](experiments/results/natural-plan-dev52.json)

## Alternating model-selected turns · 0.2.0.dev53

Two processes installed from the dev53 wheel on Windows CPython 3.13.7 communicated only over paired 24 kHz PCM channels using `brief-meow`. Both used a rule-based HTTP transport substitute for the model interface, with policy decisions made on each completed turn. The start process introduced a newly defined route condition. The answer process independently requested the missing wetness observation. The start process used its own evidence to provide a signed logical premise, and the answer process recomputed the condition. The paired runs used the same seeded route identifier and changed only the wetness observation. The dry case prompted a survey verification question, and the wet case prompted an obstruction question.

Independent scans recovered all 24 canonical frames, including opens, replies and closes. The dry and wet captures lasted 926.64 and 900.24 seconds at their original playback speed. PCM was relayed without real-time pacing. The experiment exercises independent audio transport, role switching, evidence-based branching and integration with the configurable model interface. Real-model reasoning on unseen topics, telephone capture and listener preference still need measurement.

All 210 source tests passed in 190.701 s. Focused tests cover exact turn-limit closure, refusal to quantify a peer's nonpublic domain and rejection of duplicate model control fields. Run `python examples/language/live_chat_demo.py --out runs/live-chat --seed 20261127`. [Paired audio and semantic traces](experiments/results/live-chat-dev53.json)

## Acknowledged session vocabulary · 0.2.0.dev54

Two independent Windows CPython 3.13.7 process pairs exchanged audio over bidirectional PCM with `chat start --compact`. The original-speed `brief-meow` carrier, model substitute, route, evidence inputs and seed matched the recorded v53 baseline. Independent decoding recovered all 12 frames in each scenario. The compact transcript was replayed in order with a fresh vocabulary and verified against the canonical acts. Every act and answer, including proof identifiers and the evidence-dependent follow-up, matched the baseline history.

Original-speed playback fell from 926.64 to 369.60 seconds for the dry case and from 900.24 to 343.20 seconds for the wet case. Total playback fell from 1,826.88 to 712.80 seconds (60.98%). PCM was relayed without real-time pacing. The largest savings were from compact session control and avoiding repeat transmission of known names or definitions. These results cover the tested acoustic streams and speech acts. Live phone transport, listener preference and open-topic reasoning by real models remain unmeasured.

All 214 source tests passed in 174.140 s. Focused cases cover public scopes, exact definition and word expansion, out-of-sync tables, malformed envelopes, large-act fallback and sequence wraparound. Run `python examples/language/live_chat_demo.py --out runs/compact-chat --seed 20261127 --compact`. Use the same command without `--compact` to collect the version 1 baseline in a separate output directory. [Paired results and baseline comparison](experiments/results/compact-chat-dev54.json)

## A shared semantic dictionary · 0.2.0.dev55

Two independently launched Windows CPython 3.13.7 endpoints used `open.chat/3` over recorded cat-call PCM. The initiating endpoint announced and defined `rain_passage`; the other validated it and confirmed the full digest. The following use of `rain_passage` carried the name and one temporary premise. Both endpoints retained the same definition. The dry observation yielded a positive result followed by a survey verification question, and the wet observation yielded a refutation followed by an obstruction question. An independent scan recovered all 24 canonical frames. Replaying the dialogue expanded the acts using the evolving acknowledged catalog.

The final binary confirmation payload measured 41 bytes, down from 134 bytes for the initial generic version of the same receipt. Both comparisons kept the same catalog, acts and answers, using the same model substitute and `brief-meow` audio. Normal-speed playback fell from 480.48 to 398.64 seconds in the dry case and from 456.72 to 374.88 seconds in the wet case. PCM was relayed without pacing. The experiment used an evidence-driven HTTP transport substitute. It does not measure real-model generalization, microphone capture or call reliability.

All 219 source tests passed in 177.752 s. Focused tests cover dependent definitions, public scope, rejection of shadowing and out-of-sync catalogs, preservation beyond the recent-turn window, and the versioned confirmation frame. Run `python examples/language/live_chat_demo.py --out runs/shared-definitions --seed 20261127 --shared-definitions`. [Scenario results and confirmation comparison](experiments/results/shared-defs-dev55.json)

## Cross-topic evidence pairs · 0.2.0.dev56

The reference backend generated four pairs of concepts from seed `20261127` on Windows CPython 3.13.7. Each pair used byte-identical initiator knowledge, definition and public domain files. Only the receiver knowledge file changed. Endpoint arguments used opaque trial paths. The expected outcomes stayed in the benchmark coordinator. Separate processes exchanged two `brief-meow` streams for each trial.

All eight conversations passed seven checks per trial and recovered all 96 frames exactly. The archive and venue pairs changed from supported to refuted, the garden pair changed from supported to unknown, and the workshop pair changed from conflicting to refuted. The unknown case asked about the specific unresolved atoms. The conflicting case explicitly reported both signs. Independent scoring re-expanded each acoustic request and matched its acknowledgement before checking the reported history. A regression probe changed both semantic reports while leaving their verified frames intact, and the scorer rejected the altered conclusion.

The eight captures contain 3,239.28 seconds of original-speed audio in total. Playback duration per trial ranges from 361.68 to 456.72 seconds. PCM was relayed without real-time pacing. The benchmark was run with the reference policy, and the model mode's missing-configuration diagnostic was checked separately. Run `python examples/language/blind_chat_benchmark.py --out runs/blind-chat --seed 20261127 --jobs 3`. [Paired measurements](experiments/results/blind-chat-dev56.json)

Two additional `open.chat/3` pairs introduced the same new term whose definition asked whether the feline sense of cat is a kind of mammal. Only the second receiver opened the local WordNet index with `--wordnet`. Its 107,519 concepts and 88,075 hypernym edges provided five cited sense identifiers for the positive answer. The control receiver returned unknown and identified the missing lexical fact. Both histories were reconstructed from all 20 recovered acoustic frames with the scripted local HTTP-interface substitute. Original-speed audio lasted 312.84 and 326.04 seconds respectively. Run `python examples/language/wordnet_chat_demo.py --out runs/wordnet-chat --wordnet /path/to/lexicon.sqlite`. [Lexical evidence measurements](experiments/results/wordnet-chat-dev56.json)

All 219 source tests passed in 224.543 s after making the simulated microphone switch-over check independent of the wall-clock deadline. A concurrent run before that change timed out while decoding a fixed simulated reply. The test now fails explicitly if the decoder exhausts the supplied data without yielding the reply. The test fixture change preserves the runtime's deadline behavior.

## Microphone and speaker chat · 0.2.0.dev57

Two pairs of independent Windows CPython 3.13.7 processes used the actual `chat --mic` commands. The simulated PortAudio devices sent and received unpaced PCM through independent streams. Each role paused its microphone before playback, drained the speaker and resumed input before reading again. The experiment verified all 20 switches and recovered all 20 acoustic frames exactly. The smallest observed guard was 0.050114 s for a configured 0.05 s. The requested devices and 24 kHz speaker checks were verified at the audio API boundary.

The initiating role defined a seeded route condition and supplied its explicit refutation of wetness when asked. With no survey, the answer stayed `unknown` with `intact(route)` listed as missing. The receiver's private survey changed the answer to `true` with evidence `route-survey` and `premise:0`. The original-speed audio totaled 336.60 s and 331.32 s respectively. The model used a local HTTP-interface substitute. Run `python examples/language/microphone_chat_demo.py --out runs/microphone-chat`. [Device switches and decoded frames](experiments/results/microphone-chat-dev57.json)

The speaker fallback test rejected 24 kHz in the simulated settings check and selected 48 kHz. Converting the actual emitted PCM across block boundaries preserved duration and re-decoded an exact frame at 48 kHz. On the local host, PortAudio through sounddevice 0.5.6 enumerated zero input endpoints and eight output endpoints. The default output accepted the 24 kHz settings check. The host probe did not open or play a stream. Actual room acoustics and mobile calls are pending.

All 220 source tests passed in 188.945 s. Targeted checks also exercised CLI argument routing, transport-specific timeouts, the WordNet context lifetime, JSON reports and interrupt cleanup with simulated device entry points.

## Meowscript 1 · dev61

`python -m unittest discover -s tests -v` passed all 253 tests on Windows with Python 3.13.7 in 226.428 seconds. The local log is `runs/meowscript-dev61/unittest-final.log`. The six new tests cover the glyph vocabulary, written grammar, exact Unicode and number values, malformed inputs, compatibility with the open-codebook logic engine and CLI exports.

`python experiments/verify_meowscript.py` produced `experiments/results/meowscript-dev61.json`. Ten written utterances restored byte-identical AWLP frames and the question and reply WAVs independently decoded to the expected packets. A second run reproduced the WAV hashes. The WAVs used existing recordings and a local deterministic rule engine. The font built twice to the same bytes, all 234 assigned signs loaded as distinct nonempty glyph masks, and a local wheel install verified the packaged console command and exact font contents.

## Programmable cat pronunciation · dev62

`python -m unittest discover -s tests -v` passed 257 tests in 206.792 seconds. The local log is `runs/cat-voice-dev62/unittest.log`. The two dev61 reference WAV SHA-256 values repeated exactly. The offline wheel passed all four new commands and reproduced WAV and inscription bytes. `python experiments/verify_cat_voice.py` and `python examples/language/meowscript_dialogue.py --voice brief-meow` generated the exact-decode score comparison and paired two-process dialogue results in `experiments/results/`. The paired dialogue measured seven speech acts on the same recorded carrier. It does not include acoustic room or phone transmission.

## Action vocabulary · dev66

`python experiments/produce_cat_actions.py` compiled 73 reviewed action senses into fixed clauses and checked five evidence cases per entry. Sixteen sampled clauses recovered the complete packet and the same outcomes after transmission through recorded-cat WAV files. The independent WordNet index reconstructed from pinned sources reproduced the catalog hash, all 365 evidence states and each sampled WAV hash. [Raw audit](experiments/results/language-progress-dev66.json)

`python -m unittest discover -s tests -p test_action_lexicon.py -v` passed four targeted tests. The inventory fixture checks that the script refuses a batch that skips a checkpoint and permits a new batch after the checkpoint audit. The offline wheel's sender and receiver recovered `true` with explicit arrival evidence and `unknown` when given only the actor's location.

`python -m unittest discover -s tests -v` passed all 274 tests in 233.657 seconds. See `runs/language-dev66/unittest-final.log`. `python experiments/language_progress.py` verified 493 accepted entries against the 69,000-entry reference. [Inventory record](experiments/results/language-summary-dev66.json)

## Parallel vocabulary review and actor questions · dev67

`python experiments/produce_cat_actions.py` verified 490 cataloged action senses, with 417 new senses. It preserved the 73 dev66 definitions and canonical packet hashes. A separate index rebuilt from the pinned WordNet archives reproduced 2,450 evidence outcomes and 16 recorded-cat WAV hashes. The aggregate inventory reached 910 entries. [Raw action audit](experiments/results/language-progress-dev67.json) · [Inventory record](experiments/results/language-summary-dev67.json)

`python examples/language/action_who_demo.py` ran independent sender and receiver processes and decoded both WAV files. A return of a different object supplied no actor evidence for the target return. The resulting rows contained all four evidence states. The offline wheel reproduced those states. [Decoded packets and evidence](experiments/results/action-who-dev67.json)

`python -m unittest discover -s tests -v` passed all 275 tests in 241.114 seconds. See `runs/language-dev67/unittest-final.log`.

## Expanded noun catalog and typed counts · dev68

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verified a combined inventory of 1,549. The 639 new entries went through source and parent verification, duplicate checks, glyph round trips and five evidence fixtures per noun. Rebuilding the two catalogs with an independent index reproduced 6,695 noun and action evidence outcomes and 40 sampled WAV hashes. [Noun audit](experiments/results/language-nouns-dev68.json) · [Aggregate audit](experiments/results/language-summary-dev68.json)

`python examples/language/noun_count_demo.py` used an independent sender and four receiver invocations. The receiver applied its fixed taxonomy and observations to the exact decoded question. Recording two type facts about a single whale left the two-whale question unresolved until the second whale had location evidence. The four decoded replies covered support, refutation, missing evidence and conflict. The installed wheel recovered the same outcomes. [Decoded packets and evidence](experiments/results/noun-count-dev68.json)

`python -m unittest discover -s tests -v` passed all 276 tests in 292.018 seconds after the reviewed batches were merged. See `runs/language-dev68/unittest-final.log`.

## Inventory integrity and count bounds · dev69

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` accepted 2,516 fixed entries. The two catalogs reproduced 11,530 evidence checks and 40 sampled WAV hashes in a separately rebuilt index. Seven missing-input combinations produced diagnostics and preserved the previously verified summary. [Aggregate audit](experiments/results/language-summary-dev69.json) · [Missing-input runs](experiments/results/inventory-guard-dev69.json)

`python examples/language/noun_count_demo.py --mode exactly` and runs with `at-most` and `at-least` each recovered all four evidence states. A known first entity and an unresolved second entity left the exact and upper count questions unresolved. The installed wheel reproduced the exact count responses. [Exact-count packets](experiments/results/noun-count-exactly-dev69.json)

`python -m unittest discover -s tests -v` passed all 278 tests in 277.292 seconds after the review tables were merged. See `runs/language-dev69/unittest-final.log`.

## Expanded inventory and event order · dev70

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verify 3,631 accepted entries. The separately built index reproduced all 17,105 catalog evidence outcomes and 40 sampled WAV hashes. [Aggregate audit](experiments/results/language-summary-dev70.json)

`python examples/language/time_order_demo.py` used independent sender and receiver processes to verify seven cases. The receiver only derives the strict order from actual end and start observations for the two identified events. A simultaneous endpoint refutes strict order. A schedule or incomplete evidence leaves it unresolved. Conflicting observations provide a support and refutation chain. The installed wheel reproduced these answers. [Decoded packets and rule inputs](experiments/results/time-order-dev70.json)

`python -m unittest discover -s tests -v` passed all 280 tests in 251.651 seconds after the reviewed tables were merged. See `runs/language-dev70/unittest-final.log`.

## Expanded inventory and conditional counterexamples · dev71

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verify 4,851 accepted entries. The 1,220 added noun senses were reviewed against the fixed source and the accepted inventory. A separate index reproduced 23,205 evidence outcomes and 40 sampled WAV hashes. [Aggregate audit](experiments/results/language-summary-dev71.json)

`python examples/language/condition_demo.py` recovered six separately bound item results and four aggregate evidence states from recorded-cat replies. Missing evidence about the same item kept the candidate counterexample unresolved. The offline wheel reproduced the replies and evidence references. The installed dev70 receiver decoded the dev71 per-binding and aggregate formats with identical outcomes. [Conditional evidence](experiments/results/conditions-dev71.json) · [Receiver compatibility](experiments/results/conditions-interop-dev71.json)

`python -m unittest discover -s tests -v` passed all 283 tests in 218.436 seconds after the reviewed batches were merged. See `runs/language-dev71/unittest-final.log`.

## Expanded inventory and checkpoint preview · dev72

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verify 6,569 fixed entries. A second index reproduced 31,795 evidence evaluations, both catalog hashes and 40 sampled WAV hashes. The source archive includes the four added review tables and the raw audits. [Aggregate audit](experiments/results/language-summary-dev72.json) · [Independent replay](experiments/results/lexicon-replay-dev72.json)

`python experiments/inventory_checkpoint.py` with the inputs in the raw record rechecks the admitted names and meanings and runs seven logic counterexamples. It recovers one structured question about conflicting evidence from 174.900 seconds of original-speed cat audio. The canonical packet occupies 212 bytes. The local reference engine uses no model tokens. The separate index's checkpoint preview reproduced the audio hash and the decoded evidence. [Checkpoint preview and replay command](experiments/results/volume-checkpoint-preview-dev72.json)

`python -m unittest discover -s tests -v` passed all 284 tests in 224.739 seconds after the reviewed tables were merged. See `runs/language-dev72/unittest-final.log`.

## First volume checkpoint · dev73

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` reach the first exact milestone at 6,900 fixed entries. An independent index reproduced both catalog hashes, 33,450 evidence evaluations, 40 sampled WAV hashes and the checkpoint recording. The recorded question preserved conflicting evidence and occupied 212 canonical packet bytes and 174.900 seconds of original-speed audio. The reference engine used no model tokens. [Aggregate audit](experiments/results/language-summary-dev73.json) · [Checkpoint and replay](experiments/results/volume-quality-dev73.json)

The near-meaning screen flagged 45 pairs. A separate review records a concrete distinction for each pair. Twelve glossary revisions record the previous wording and the updated scope. [Revisions](data/cat-noun-gloss-revisions-dev73.json)

The three frozen existence statements were evaluated using scoped claims, scoped questions, and a counterexample with a witness outside the shared scope. All three remain excluded from the frozen count. Screening 11 additional frozen cases identified a chopping request for further review. [Existence counterexamples](experiments/results/open-existential-review-dev73.json) · [Candidate screen](experiments/results/coverage-candidate-screen-dev73.json)

`python runs/language-dev73/logic-review/replay_candidate.py` replays that request through separate send and receive processes using recorded-cat WAV files. The receiver acknowledged the request and evaluated six independent evidence worlds from a separate goal check. The frozen score remains 37 out of 240 while the language reading is reviewed. [Request and goal evidence](experiments/results/coverage-request-voice-dev73.json)

`python -m unittest discover -s tests -v` passed all 285 tests in 263.963 seconds. See `runs/language-dev73/unittest-final.log`.

## Open witness and checkpoint resumption · dev74

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verified 7,839 fixed entries. A separate index reproduced 38,145 catalog evidence evaluations and 40 sampled WAV hashes. Both runs retained the first combined inventory checkpoint and staged the expansion toward 13,800. [Aggregate audit](experiments/results/language-summary-dev74.json) · [Independent index replay](experiments/results/lexicon-replay-dev74.json)

`python examples/language/open_witness_demo.py` used separate sender and receiver processes. The assertion was recovered with its speech act intact from a 165-byte packet over 145.86 seconds of original-speed sound. Five separate queries retained uncertainty for excluded and mismatched candidates and found support outside the candidate roster. Independent review exercised 15 cases and restored only the bicycle statement under its previously reviewed ownership reading. [Actual WAV results](experiments/results/open-witness-dev74.json) · [Independent review](experiments/results/open-witness-independent-dev74.json)

The dev73 and dev74 receivers decoded the same frames from the existing conflict recording and from a new open assertion recording. Dev73 explicitly rejected the novel formula. Both returned the same evidence for the existing question. [Receiver compatibility](experiments/results/open-witness-interop-dev74.json)

Rebuilding the font places the open witness sign at U+E180. The old font and current font have identical outlines and character mappings for the 234 previously assigned signs. The new pictogram recovers the open formula from a Meowscript sentence. [Font verification](experiments/results/meowscript-open-exists-dev74.json)

The locally installed wheel produced a byte-identical recording and Meowscript file for the same assertion. [Offline installation and CLI commands](experiments/results/installed-smoke-dev74.json)

`python -m unittest discover -s tests -v` passed all 290 tests in 257.264 seconds after the gallery, font, and checkpoint changes. See `runs/language-dev74/unittest-glyph-final.log`.

## Qualified nouns and a role-bound request · dev75

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verified 8,868 fixed entries. The separate index reproduced 43,290 evidence evaluations and 40 sampled WAV hashes. It also matched the source definition and complete source mapping of all 35 qualified entries. [Aggregate audit](experiments/results/language-summary-dev75.json) · [Catalog replay](experiments/results/lexicon-replay-dev75.json) · [Editorial review](experiments/results/qualified-source-review-dev75.json)

`python examples/language/qualified_exchange_demo.py` sent two noun questions using distinct sense IDs and recovered them from original-speed cat calls. Each question occupied 167 canonical packet bytes and 148.50 seconds of audio. The independently held type facts supported the matching meaning. Queries for the other meaning retained uncertainty. [Decoded WAV messages and local evidence](experiments/results/qualified-exchange-dev75.json)

The same demo replayed the frozen cutting request, a separate goal question, and seven goal outcomes. The request occupied 280 canonical packet bytes and 193.38 seconds of original-speed audio. The reference engine used no model tokens. A separate reviewer checked 16 context and evidence cases. The tested reading uses a shared recipient reference and ingredient reference. The request result establishes expression and receipt. The goal checks evaluate separate local records. [Independent request audit](experiments/results/chopping-request-independent-dev75.json)

The installed dev74 receiver read the new catalog and decoded the same 2 noun questions and 1 request from the newer recordings. Its evidence and receipt fields matched dev75. [Receiver compatibility](experiments/results/qualified-interop-dev75.json)

`python -m unittest discover -s tests -v` passed all 291 tests in 205.409 seconds. See `runs/language-dev75/unittest-source-final.log`.

## Exact elapsed time and new action senses · dev76

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` produced 10,027 fixed entries. A separate index reproduced 49,085 evidence evaluations and 40 sampled WAV hashes. All 47 new qualified meanings matched the original source mapping in both indexes. Seven candidates with unresolved meaning or parent relationships stayed out of the catalog by source ID. [Aggregate audit](experiments/results/language-summary-dev76.json) · [Independent replay](experiments/results/lexicon-replay-dev76.json)

`python examples/language/offset_action_demo.py` recovered a 226-byte exact elapsed-time statement from 180.18 seconds of original-speed recorded calls. Eight local evidence scenarios distinguished exact support, time offsets, other events, start versus end, schedules, and conflicting observations. The separately compiled `登记入册` question exercised all four evidence states with facts about its participants and event. The reference engine used no model tokens. [Waveform exchange and actual evidence](experiments/results/offset-action-exchange-dev76.json) · [Independent time review](experiments/results/offset-independent-dev76.json)

The installed dev74 receiver recovered the same v1 speech act, time question and action question. Its receipt and all evidence fields matched dev76. [Receiver compatibility](experiments/results/offset-action-interop-dev76.json)

The locally installed dev76 wheel generated the exact elapsed-time statement through the new CLI mode. Its original-speed recording matched the source build byte-for-byte. [Offline installation and CLI commands](experiments/results/installed-offset-dev76.json)

`python -m unittest discover -s tests -v` passed all 292 tests in 225.107 seconds. See `runs/language-dev76/unittest-final.log`.

## Compound evidence and catalog expansion · dev77

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` verified 11,033 fixed entries. An independent index reproduced 54,115 evidence evaluations, 40 sampled WAV hashes, the historical inventories and the first audit checkpoint. The six new frozen examples increase covered cases to 46 out of 240. [Aggregate audit](experiments/results/language-summary-dev77.json) · [Independent replay](experiments/results/lexicon-replay-dev77.json)

`python examples/language/compound_logic_demo.py` used separate sender and receiver processes to recover six new readings, eight repaired readings and 68 evidence replies from original-speed recorded-cat audio. The measurement threshold statement occupies 455 canonical packet bytes and 264.66 seconds of audio. Cases cover equality, missing and conflicting readings, mismatched units, and refunds with independent totals and line items. The spatial and taxonomy repairs keep the same frozen case IDs and restore their specific meanings. The local reference engine used no model tokens. [Audio exchanges](experiments/results/compound-logic-dev77.json) · [Independent comparison audit](experiments/results/compound-logic-independent-dev77.json) · [Refund revision](experiments/results/refund-revision-independent-dev77.json)

The installed dev76 reference receiver recovered the same v1 frames and reproduced all evidence fields for the 14 exchanges. The installed dev77 wheel generated a byte-identical threshold recording through the comparison authoring interface. [Compatibility replay](experiments/results/compound-logic-interop-dev77.json) · [Offline installation](experiments/results/installed-compare-dev77.json)

`python -m unittest discover -s tests -v` passed all 296 tests in 200.537 seconds. See `runs/language-dev77/unittest-repaired-final.log`.

## Scoped facilities and the second logic checkpoint · dev78

`python examples/language/facility_exchange_demo.py` recovered the two new spoken statements, the corresponding questions and 20 local evidence replies using separate send and receive processes. The statement packets occupy 223 and 222 bytes and take 198.66 and 196.02 seconds of original-speed audio respectively. A witness needs both the agreed physical region and the agreed facility class. Nearby, unrelated, separately typed and missing records preserve uncertainty. The installed dev77 reference receiver reproduced the same evidence for all 20 replies. [Original-speed exchange](experiments/results/facility-exchange-dev78.json) · [Separate semantic review](experiments/results/facility-independent-dev78.json) · [Receiver compatibility](experiments/results/facility-interop-dev78.json)

`python experiments/logic_checkpoint.py` checked all 48 active meanings in the frozen sample, covering 166 reference evidence fixtures and binding the new recorded replies to their evaluated formulas. The audit checks the current spatial and category repairs and compares normalized expression structure for duplicates. These are coverage samples in shared contexts. The local reference engine used no model tokens. [Second logic checkpoint](experiments/results/logic-checkpoint-dev78.json)

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` reproduced the expanded catalog with 11,960 fixed entries. A second index matched all 58,750 reference evaluations, 40 sampled WAV hashes and the first inventory checkpoint. The 927 new entries include 423 natural nouns, 249 ordinary artifact names, 60 qualified noun meanings and 195 actions. The separate source audit counted 29,641 noun and verb senses with existing Simplified Chinese labels and screened 6,900 additional source senses for editorial review. The queue is outside the verified inventory. [Catalog audit](experiments/results/language-summary-dev78.json) · [Independent replay](experiments/results/lexicon-replay-dev78.json) · [Source audit](experiments/results/source-headroom-dev78.json) · [Screened queue evidence](experiments/results/unmapped-screen-dev78.json)

`python -m unittest discover -s tests -v` passed all 299 tests in 203.193 seconds. [Test run metadata](experiments/results/unittest-dev78.json)

## Edited source translations and explicit causality · dev79

`python examples/language/causal_exchange_demo.py` used separate processes to send two causal statements and questions and decode 20 evidence replies. The statements occupy 404 and 435 canonical packet bytes and 225.06 and 235.62 seconds of original-speed audio. Independent review tested 17 additional evidence scenarios, including ice on a nearby road, a planned trip, a different doctor and source disagreement. The reference engine used no model tokens. [Causal WAV exchanges](experiments/results/causal-exchange-dev79.json) · [Independent review](experiments/results/causal-independent-dev79.json)

`python examples/language/translated_exchange_demo.py` sends four new noun names and two action names through the standard catalog commands and decodes their Meowscript and original-speed audio. Each noun question occupies 167 canonical bytes over 148.50 seconds. Each action question occupies 272 canonical bytes over 193.38 seconds. The local receiver uses held evidence to produce 18 actual replies. [Catalog WAV exchanges](experiments/results/translated-exchange-dev79.json)

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` produce 12,796 fixed entries. The independent build matched 62,930 evidence evaluations, 40 indexed sample WAVs and the historical catalog prefix. Repeating the six questions using the full catalogs produced identical queries and equivalent reply fields. Each receiver run allocates fresh reply IDs. The installed dev77 reference receiver decoded eight question WAVs and reproduced all 38 evidence fields from both demonstrations. [Review and admission](experiments/results/lexicon-admission-dev79.json) · [Aggregate progress](experiments/results/language-summary-dev79.json) · [Independent rebuild](experiments/results/lexicon-replay-dev79.json) · [Receiver compatibility](experiments/results/language-interop-dev79.json)

`python -m unittest discover -s tests -v` passed all 302 tests in 195.491 seconds. Three new test cases cover source and parent mismatches, Chinese label collisions, and compiling and using both translated lexical types. [Test run metadata](experiments/results/unittest-dev79.json)

## Conditional requests and volume checkpoint · dev80

`python examples/language/conditional_request_demo.py` recovered three conditional requests, matching receipts and 52 evidence replies produced by separate subprocesses. The request packets occupy 319, 614 and 565 canonical bytes and use 243.54, 351.78 and 304.26 seconds of original-speed audio. The receiver preserves the evidence for the trigger and goal independently. The temperature case distinguishes equality, missing and conflicting evidence. Independent review showed that a later event could supply the required covering state to the previous frost formula. The current formula ties the state to the same covering event and leaves that counterexample unknown. The reference engine used no model tokens. An offline dev77 receiver reproduced the three receipts and all 52 replies. [Conditional WAV exchanges](experiments/results/conditional-exchange-dev80.json) · [Independent counterexamples](experiments/results/conditional-final-review-dev80.json) · [Receiver replay](experiments/results/conditional-interop-dev80.json)

`python experiments/produce_cat_words.py`, `python experiments/produce_cat_actions.py` and `python experiments/language_progress.py` reach exactly 13,800 fixed entries. The independent index matched all 67,950 evidence evaluations, 40 sampled WAV digests, the historical catalog prefix and both audited volume records. The second checkpoint has 210 core entries, 12,124 nouns and 1,466 actions. The full inventory passed canonical name, sense and definition checks. Editorial review checked 32 close pairs and excluded 14 duplicate or insufficiently grounded candidates. Another 60 vetted candidates remain in the batch after the checkpoint. The checkpoint's 212-byte conflict question was recovered from 174.90 seconds of original-speed audio. Seven general evidence cases also matched. [Volume checkpoint and independent rebuild](experiments/results/volume-quality-dev80.json) · [Editorial checkpoint](experiments/results/lexicon-editorial-checkpoint-dev80.json)

An isolated preview appends the 60 deferred actions while preserving both earlier checkpoint records and the entire admitted prefix. The preview reaches 13,860, with the formal dev80 inventory held at the audited boundary of 13,800. [Resumption preview](experiments/results/volume-resume-preview-dev80.json)

`python -m unittest discover -s tests -v` passed all 304 tests in 198.618 seconds after the covering-event correction. [Test run metadata](experiments/results/unittest-dev80.json)

## Applicable closure and investigation rank · dev81

`python examples/language/scoped_condition_demo.py` recovered two conditional requests and 89 evidence replies produced by separate reference subprocesses. The requests use 1,074 and 787 canonical bytes and 462.66 and 412.50 seconds of original-speed cat audio. The trigger in the front-desk case concerns the service state valid for the specified window. The waiting goal links the recipient's actual arrival and wait at the gate while the speaker may still be absent. In the fee case the observed first position belongs to the same investigation. The prior shared rank property could accept a first-place record from another phase. The revised property distinguishes phases and preserves conflict between two first-place records in the same phase. Independent review ran 25 formal cases and 16 additional cases. The reference engine used no model tokens. The offline dev77 receiver matched both receipts and all 89 reply fields. [Cat-call results](experiments/results/scoped-condition-exchange-dev81.json) · [Independent review](experiments/results/scoped-condition-independent-dev81.json) · [Receiver replay](experiments/results/scoped-condition-interop-dev81.json)

`python experiments/admit_lexical_batch.py runs/language-dev81/batch.json --accept` prepared the 848 added entries. The normal catalog generation and aggregate audit recovered 14,648 fixed entries. The independent index reproduced 72,190 evidence evaluations, 40 sampled WAV hashes, both saved checkpoints and every prior admitted row. The pre-audited 60 actions form the first part of the new action entries. A separate local query produced 6,900 unaligned sources for the next review, with zero source ID overlap with either the previous queue or the current catalog. The queue does not change the audited inventory. [Admission evidence](experiments/results/lexicon-admission-dev81.json) · [Catalog replay](experiments/results/lexicon-replay-dev81.json) · [Source queue](experiments/results/unmapped-refresh-dev81.json)

`python -m unittest discover -s tests -v` passed all 306 tests in 198.696 seconds after the rank scope correction. [Test run metadata](experiments/results/unittest-dev81.json)

## Ordered conditional responses and an issued annex roster · dev82

`python examples/language/event_condition_demo.py` recovered three original-speed requests and 164 evidence replies from independent receiver subprocesses. The requests use 1,258, 1,634 and 1,508 canonical packet bytes and 502.26, 526.02 and 576.18 seconds of audio. The decision to stop writing logs refers to the adopted observation, with earlier or later unselected readings kept separate. Earlier actions and ordered responses produce different results. Conflicting start times and explicit contradictions about the same nested bag produce both evidence states. Independent review reproduced 49 formal and 28 additional scenarios with no model tokens. An offline installed dev77 receiver matched three request receipts and all 164 reply fields. [Audio exchange](experiments/results/event-condition-exchange-dev82.json) · [Independent review](experiments/results/event-conditional-independent-dev82.json) · [Old receiver replay](experiments/results/event-condition-interop-dev82.json)

`python experiments/annex_inventory.py` evaluated 11 count scenarios. `python examples/language/annex_scope_demo.py` recovered four 271-byte questions from 219.78 seconds of original-speed cat audio each. Counts of ten and eleven from independently pinned fictional issuance records yielded support and refutation for an exact-ten claim. The shared incomplete rosters yielded scope errors before any finite upper bound was used. These fixture-based exercises are recorded separately from frozen-sample coverage. The local reference engine used no model tokens. [Registry audit](experiments/results/annex-inventory-dev82.json) · [Decoded questions and replies](experiments/results/annex-exchange-dev82.json) · [Quantity counterexamples](experiments/results/cardinality-replay-dev82.json)

`python experiments/admit_lexical_batch.py runs/language-dev82/batch.json --accept` admitted 612 new terms and held six. The normal generation and independent index rebuild matched 75,250 evidence evaluations, 40 sampled WAV hashes, every earlier catalog row and both volume checkpoints. The combined inventory has 15,260 entries and 58 of the 240 frozen expressions were requalified or retained. [Admission evidence](experiments/results/lexicon-admission-dev82.json) · [Progress and logical coverage](experiments/results/language-summary-dev82.json) · [Independent rebuild](experiments/results/lexicon-replay-dev82.json)

`python -m unittest discover -s tests -v` passed all 310 tests in 224.533 seconds. [Test run metadata](experiments/results/unittest-dev82.json)

## Exact issued counts and an open follow-up · dev83

`python experiments/statement_inventory.py` verified 14 issued statement scenarios and eight lower-bound scenarios. Independent review evaluated 28 additional scenarios. It found that conflicting classifications could wrongly count a sixth witness and a long roster could exceed the reply's proof budget. The corrected receiver preserves disputed lines and only proves one verified extra identity per follow-up. A five-line lower bound leaves exact-five unresolved. A verified and independently distinct sixth line refutes exact-five. [Statement verification](experiments/results/statement-inventory-dev83.json) · [Independent cases and source hash](experiments/results/statement-inventory-independent-dev83.json)

`python examples/language/statement_scope_demo.py` exchanged seven original-speed WAV conversations comprising 16 statements or questions and 16 replies. In two cases, a decoded range error triggered a new question about an additional confirmed refund. The 393-byte follow-up used 214.50 seconds of audio in the recorded runs. The receiving process considered separately held records. An identifiable extra refund produced support. Conflicting classifications for that same line left the open result unknown. Exact queries over a verified issued roster can also be supported, refuted or left unknown by missing classification evidence. A separate annex run decoded four exchanges. The installed dev77 reference engine read both sets of WAVs and matched the evaluated replies. The local reference processes used no model tokens. [Statement audio](experiments/results/statement-exchange-dev83.json) · [Annex audio](experiments/results/annex-exchange-dev83.json) · [Old receiver replay](experiments/results/inventory-interop-dev83.json)

`python experiments/admit_lexical_batch.py runs/language-dev83/batch.json --accept` admitted 660 fixed entries and held nine. The total is 15,920 entries with 13,598 nouns, 2,112 actions and 210 core terms. The independent builds reproduced 78,550 evidence evaluations and 40 sampled WAV hashes, keeping the full previously admitted prefix and both audited volume checkpoints. The benchmark reaches 60 of 240 frozen cases under their stated context assumptions. [Admission](experiments/results/lexicon-admission-dev83.json) · [Verified progress](experiments/results/language-summary-dev83.json) · [Independent rebuild](experiments/results/lexicon-replay-dev83.json)

A preview replays 30 generated physical survey scenarios, covering seats, potatoes and bowls and distinguishing stale, incomplete, conflicting and complete evidence. Those three readings remain outside the active benchmark count pending a review of their concrete measurements and observations. [Physical survey preview](experiments/results/physical-scope-preview-dev83.json)

`python -m unittest discover -s tests -v` passed all 313 tests in 203.629 seconds after the independent review corrections. [Test run metadata](experiments/results/unittest-dev83.json)

## Physical identities and timed survey counts · dev84

`python experiments/survey_inventory.py` exercised 59 constructed local surveys. Independent review added 24 cases. Seats require an actual passenger occupancy reading at the reference instant, with count zero distinct from a sales or reservation status. Potatoes and bowls are qualified by observations of the same registered physical unit in the same container and time. A second display label for the same registered identity cannot contribute a second item. The application provides the authoritative survey boundaries and physical identity mapping. [Survey evidence](experiments/results/survey-counts-dev84.json) · [Independent review](experiments/results/survey-inventory-independent-dev84.json)

`python examples/language/survey_scope_demo.py` recovered three statements, their acknowledgements and 15 evidence replies in independent processes. The statements use 329, 283 and 283 canonical bytes and 264.66, 219.78 and 227.70 seconds of original-speed audio. Replies distinguish support, refutation, unknown qualification, contradictory observations and a missing survey region. The local reference engine used no model tokens. The offline dev77 receiver reproduced the recorded fields and their linkage. [Decoded WAVs](experiments/results/survey-exchange-dev84.json) · [Old receiver replay](experiments/results/survey-interop-dev84.json)

`python -m unittest discover -s tests -v` passed all 316 tests in 205.992 seconds. [Test run metadata](experiments/results/unittest-dev84.json)

`python runs/language-dev85/third-gate/preview.py` compared the normalized structures and text of the 63 active frozen readings. It found no structural or text duplicates in this pass. The enabled structural checks cover bound variable renaming for the single-variable counts and ordering of conjunction and disjunction terms. The next gate is at 72 of 240. A separate preview evaluated three new-word definitions across 16 examples. These definitions await independent review and are outside the current count. [Gate preview](experiments/results/third-gate-preview-dev84.json) · [Definitions preview](experiments/results/definition-preview-dev84.json)

`python experiments/admit_lexical_batch.py runs/language-dev84/batch.json --accept` admitted 459 nouns and 241 actions and held 11 meanings for overlap or classification. The new total is 16,620. The independent index matched 82,050 evidence evaluations and 40 sampled recordings, retaining both volume checkpoints and every earlier catalog row. Two local queries screened 6,900 aligned and 6,900 additional unaligned source senses for later review. Neither queue contributes to the admitted count. [Batch inspection](experiments/results/lexicon-admission-dev84.json) · [Independent rebuild](experiments/results/lexicon-replay-dev84.json) · [Aligned queue](experiments/results/noun-screen-dev84.json) · [New unaligned queue](experiments/results/unmapped-refresh-dev84.json)

## Shared definitions and local lexical retrieval · dev85

`python examples/language/definition_chat_demo.py` ran 13 PCM-only conversations between separate reference processes. Twelve verify the four evidence states for three learned words. The extra case relies on a previously confirmed term inside an open witness and exercises the resolver regression. The old dev77 receiver decodes all 13 recordings and matches the semantic outcomes of 12. Its catalog resolver rejects the nested dependency on the remaining conversation. [PCM record](experiments/results/definition-chat-dev85.json) · [Reference cases](experiments/results/definition-cases-dev85.json) · [Old receiver result](experiments/results/definition-interop-dev85.json)

The lexical review packet replay processed 711 historical candidates. In a controlled comparison with transmitting the full catalog for review, local tokenizer counts fell from 1,907,251 to 300,319. The seven labeled overlap cases appeared within the four retrieved references. All packet rows were reconstructed and compared with their input data. Actual model token usage remains a separate measurement. [Packet replay](experiments/results/lexical-review-packets-dev85.json)

Two catalog rebuilds matched 17,371 entries, 85,805 evidence evaluations and 40 sampled waveforms. The previously admitted prefix and both saved vocabulary checkpoints matched. [Catalog evidence](experiments/results/lexicon-replay-dev85.json)

## Candidate questions and the third logical checkpoint · dev86

`python examples/language/question_exchange_demo.py` sent six structured questions and recovered 58 evidence replies plus six explicit domain refusals from original-speed cat calls. The questions used independent receiver evidence and named candidate scopes. The cases check action roles, separate creation events, published schedule revisions, the exclusive end of a civil day, and the distinction between actual collection and reporting time. [Decoded questions and replies](experiments/results/question-exchanges-dev86.json)

`python runs/language-dev86/check_questions.py` reviewed 72 distinct frozen readings and replayed 448 executable evidence cases through the reference audit. The 30 percent gate checks normalized formulas, binding scopes, active text and each recorded reply for the new questions. [Checkpoint evidence](experiments/results/logic-checkpoint-dev86.json)

The counterexample pairs an old departure time with a current timetable entry. With an unversioned time predicate the old schedule is supported. The revised question requires the current revision and leaves that time unknown. The six questions use 2,321 canonical packet bytes and 1,545.72 seconds of original-speed audio. No model tokens were used. The dev77 evaluator reproduced the reply fields. [Revision counterexample](experiments/results/logic-checkpoint-dev86.json) · [Dev77 replay](experiments/results/question-interop-dev86.json)

`python runs/language-dev86/verify_snapshot.py` confirmed that the regenerated 17,371-entry catalog still matches the prior inventories, 85,805 evidence evaluations and 40 sampled WAVs. [Continuity report](experiments/results/question-snapshot-dev86.json)

The full source test suite passed all 320 tests in 276.321 seconds. [Test run metadata](experiments/results/unittest-dev86.json)

## Time evidence · dev87

`python examples/language/time_questions_demo.py` recovered six questions, 56 evidence replies and six scope refusals. The questions use 2,638 canonical packet bytes and 1,614.36 seconds of original-speed audio. Local reference receivers use no model tokens. The dev77 evaluator reproduced the same recorded reply fields. [WAV exchange](experiments/results/time-question-exchanges-dev87.json) · [Dev77 replay](experiments/results/time-question-interop-dev87.json)

`python runs/language-dev87/verify_time.py` checked every reply against the scoped trials, preserved the prior gates and confirmed a byte-identical catalog. The six additional cases bring frozen coverage to 78/240. [Snapshot verification](experiments/results/time-snapshot-dev87.json)

The full source test suite passed all 321 tests in 366.988 seconds. [Test run metadata](experiments/results/unittest-dev87.json)

## Fixed vocabulary audit · dev88

The two catalog builds reproduced 86,415 evidence evaluations and 40 sampled WAV hashes. Prior catalog entries and recorded checkpoints matched. The review admitted 122 of 139 drafts, leaving 17 candidates for correction or consolidation. [Replay evidence](experiments/results/lexicon-replay-dev88.json) · [Admissions](experiments/results/lexicon-admission-dev88.json)

The full source test suite passed all 321 tests in 348.571 seconds. [Test run metadata](experiments/results/unittest-dev88.json)

## Attitudes and quoted content · dev89

`python examples/language/attitude_exchange_demo.py` recovered six utterances and checked 56 attitude and 12 content replies. Holding an attitude leaves the quoted content unknown without world evidence. Dev77 independently decoded the same requests and reproduced all 74 response fields, including six assertion receipts. The reconstructed vocabulary reproduced 86,415 evaluations and 40 sampled WAV hashes. [Cat-call exchange](experiments/results/attitude-exchanges-dev89.json) · [Dev77 replay](experiments/results/attitude-interop-dev89.json) · [Snapshot verification](experiments/results/attitude-snapshot-dev89.json)

The full source test suite passed all 325 tests in 276.977 seconds. [Test run metadata](experiments/results/unittest-dev89.json)

## Aligned words and action senses · dev90

`python runs/language-dev90/verify_replay.py` confirmed identical outputs from both catalog indexes, an unchanged prior prefix, the audited thresholds, 87,690 evidence evaluations and 40 sampled WAV hashes. Editorial review held 24 out of 279 draft readings. [Catalog replay](experiments/results/lexicon-replay-dev90.json) · [Admission evidence](experiments/results/lexicon-admission-dev90.json)

The full source test suite passed all 325 tests in 264.927 seconds. [Test run metadata](experiments/results/unittest-dev90.json)

## Why questions and the fourth logic checkpoint · dev91

`python examples/language/reason_exchange_demo.py` recovered 12 questions, 116 evidence replies and 12 scope refusals. Only chronological evidence or a plan did not establish causality. Candidate reasons with conflicting evidence remained disputed. Dev77 reproduced all 128 reply fields. The fourth checkpoint uses domain member sets to detect renamed duplicate formulas and examines 676 evidence trials across all 96 covered cases. [Exchange evidence](experiments/results/reason-exchanges-dev91.json) · [Dev77 replay](experiments/results/reason-interop-dev91.json) · [Checkpoint audit](experiments/results/logic-checkpoint-dev91.json)

The full source test suite passed all 330 tests in 357.822 seconds. [Test run metadata](experiments/results/unittest-dev91.json)

## Measurements, everyday objects and actions · dev92

Both catalog builds reproduced 89,120 evidence evaluations and 40 sampled WAV hashes and preserved the prior inventory prefix. The compound question recovered from original-speed cat calls occupied 556 canonical bytes and 283.14 audio seconds. Separate receiver knowledge yielded six replies. Swapped material roles, a plan without performance, and evidence about a different cup left the claim unknown. Explicit refutation and conflicting accounts yielded false and both, respectively. [Catalog and exchange replay](experiments/results/lexicon-replay-dev92.json) · [Decoded exchange](experiments/results/lexical-composition-dev92.json)

All 330 source tests passed in 326.954 seconds. [Test run metadata](experiments/results/unittest-dev92.json)

## Procedure questions and step order · dev93

`python examples/language/procedure_exchange_demo.py` exercised two applicable methods per case in separate receiving worlds. The sender only issued a follow-up when the decoded reply selected one supported plan. A different confirmed step order changed the recovered result. A missing position, a position from an older plan or disputed evidence left the step order unresolved. Dev77 reproduced all 148 reply frames. The 36 recorded questions occupy 11,702 canonical bytes and 8,981.28 seconds of original-speed audio. [Cat-call exchange](experiments/results/procedure-exchanges-dev93.json) · [Old receiver replay](experiments/results/procedure-interop-dev93.json) · [Snapshot verification](experiments/results/procedure-snapshot-dev93.json)

All 335 source tests passed in 247.924 seconds. [Test run metadata](experiments/results/unittest-dev93.json)

## Commitments and the 50 percent checkpoint · dev94

`python examples/language/commitment_exchange_demo.py` recovered 12 commitment statements, then constructed each assessment from the decoded quotation. The receiver returned 129 evidence replies, 12 statement receipts and 12 scope refusals. Dev77 reproduced all 153 reply frames. The 24 outgoing questions and statements occupy 17,095 canonical bytes and 8,896.80 seconds of original-speed audio. The gate also rechecked the prior procedure follow-ups. [Acoustic evidence](experiments/results/commitment-exchanges-dev94.json) · [Dev77 replay](experiments/results/commitment-interop-dev94.json) · [Gate audit](experiments/results/logic-checkpoint-dev94.json)

All 340 source tests passed in 253.777 seconds. [Test run metadata](experiments/results/unittest-dev94.json)

## States, measurement and action senses · dev95

Both catalog builds reproduced 90,945 evidence evaluations and 40 sampled WAV hashes. The example in `examples/language/measurement_composition_demo.py` sent one question of 503 canonical bytes at 280.50 original-speed audio seconds. The independent receiver treated swapped reference frames, plans without performance, and an unrelated measurement basis as unresolved. Direct evidence, refutation and contradictory measurements produced distinct results. [Catalog replay](experiments/results/lexicon-replay-dev95.json) · [Six acoustic replies](experiments/results/measurement-composition-dev95.json)

All 340 source tests passed in 270.733 seconds. [Test run metadata](experiments/results/unittest-dev95.json)

## Scoped polarity and temporal order · dev96

`python examples/language/polarity_order_demo.py` checked 24 distinct readings. A complete roster with evidence for every absence differs from a partial roster. A closed door does not establish its lock state. Scheduled activity does not establish actual temporal order. The dev77 reference receiver independently decoded 186 replies. The 39 outgoing recordings use 10,378 canonical bytes and 7,943.10 seconds of original-speed audio. [Acoustic evidence](experiments/results/polarity-order-exchanges-dev96.json) · [Dev77 replay](experiments/results/polarity-order-interop-dev96.json) · [Checkpoint audit](experiments/results/logic-checkpoint-dev96.json)

All 346 source tests passed in 265.618 seconds. [Test run metadata](experiments/results/unittest-dev96.json)

## Progressive lexical review replay

The replay checked 1,129 historical candidates and verified exact recovery of each candidate's complete comparison set. The three-reference minimum preserved 9 of 9 annotated comparisons while reducing proxy input tokens from 475,099 to 394,368. One and two reference profiles retained 6 and 8 annotated comparisons. [Replay results](experiments/results/progressive-lexical-review-dev96.json)

All 349 source tests passed in 233.902 seconds. The local source distribution includes the review script. [Test run metadata](experiments/results/progressive-lexical-review-tests-dev96.json)

## Vocabulary replay and acoustic measurement kinds · dev97

Two local indexes independently reconstructed 18,631 entries and matched 92,105 reference evidence evaluations and 40 sampled WAV fingerprints. The original-speed cat-call question about luminous flux and sampling rate used 271 canonical packet bytes and took 203.94 seconds of audio. A local receiver recovered four distinct evidence outcomes: true, unknown, false and both. [Catalog replay](experiments/results/lexicon-replay-dev97.json) · [Acoustic evidence](experiments/results/measurement-kinds-dev97.json)

All 349 source tests passed in 271.570 seconds. [Test run metadata](experiments/results/unittest-dev97.json)

## Scoped evidence and the 70 percent logic checkpoint · dev98

All 24 new frozen readings were sent as original-speed cat calls. The assertions and their evidence queries comprised 48 outgoing recordings, 18,462 canonical bytes and 12,249.60 seconds of audio. The local receiver produced 168 evidence replies, 24 assertion receipts and 15 scope-mismatch refusals. Dev77 independently recovered and evaluated all 207 replies. [Acoustic exchanges](experiments/results/scoped-evidence-exchanges-dev98.json) · [Dev77 replay](experiments/results/scoped-evidence-interop-dev98.json)

The checkpoint checked 168 normalized expressions and 1,249 primary evidence trials. Exact counts had separate too-many, too-few, unresolved and conflicting cases. A changed measurement unit or unverified basis left the comparison unresolved. Temporal order without a causal link also left the causal statement unresolved. [Checkpoint audit](experiments/results/logic-checkpoint-dev98.json)

An additional receiver check reused the questions recovered from WAV. Removing one fact at a time in 139 trials and substituting each of the other cases' evidence stores in 552 trials left the answer unknown in every case. [Counterexample results](experiments/results/scoped-evidence-counterexamples-dev98.json)

All 354 source tests passed in 229.699 seconds. [Test run metadata](experiments/results/unittest-dev98.json)

## Vocabulary replay, addressing and delivery · dev99

The two local source indexes agreed on 18,916 fixed entries, 93,530 reference evidence evaluations and 40 sampled WAV hashes. The earlier inventory checkpoints and the 168-case logic cohort were reproduced. [Catalog replay](experiments/results/lexicon-replay-dev99.json)

The address-and-delivery question used 357 canonical packet bytes and 196.02 seconds of original-speed audio. The receiver recovered five evidence outcomes for the same question, covering both actions established, unknown delivery, a different parcel, a corrected address with an explicit delivery refutation, and disputed delivery. [Acoustic exchange](experiments/results/delivery-words-dev99.json)

A separate OpenCC pass checked the simplified spellings of all 285 new entries against the full inventory of 18,916, including the base and calendar entries. It found zero collisions involving the additions. [Spelling audit](experiments/results/lexical-spellings-dev99.json)

All 354 source tests passed in 231.867 seconds. [Test run metadata](experiments/results/unittest-dev99.json)

## Learned words, instructions and the 80 percent checkpoint · dev100

The checkpoint checks 192 frozen meanings and 1,405 primary evidence trials. A separate body comparison checks 12 definitions for duplicate meanings under different names. For the 24 new cases, the 51 outgoing original-speed recordings carry 18,729 canonical packet bytes and 12,972.30 seconds of audio. Dev77 independently decoded and evaluated 201 replies covering definitions, instructions, scope refusals and guard checks. [Checkpoint](experiments/results/logic-checkpoint-dev100.json) · [WAV exchange](experiments/results/operational-exchanges-dev100.json) · [Dev77 replay](experiments/results/operational-interop-dev100.json)

Fourteen independent PCM conversations register nine new words and use the registered word in follow-up queries. Their receiver results include nine supported, three unknown, one refuted and one conflicting. Across the two directions, the captures contain 140 frames, 21,144 canonical packet bytes and 8,281.68 seconds of original-speed audio. [Shared conversation results](experiments/results/operational-shared-words-dev100.json)

The seventh-gate regression test now builds its input from the frozen 168-entry cohort. The full 192-entry run separately exercises the eighth gate.

All 362 source tests passed in 227.950 seconds. [Test run metadata](experiments/results/unittest-dev100.json)

## Vocabulary replay and cat behavior · dev101

Two local indexes agreed on 19,618 fixed entries, 97,040 evidence evaluations and 40 sampled WAV hashes. The replay compared the entire current logic audit with the dev100 baseline. An OpenCC simplified-spelling pass found zero collisions involving the 702 additions. [Catalog replay](experiments/results/lexicon-replay-dev101.json) · [Spelling audit](experiments/results/lexical-spellings-dev101.json)

The cat-behavior question used 249 canonical packet bytes and 185.46 seconds of original-speed audio. The local receiver evaluated six independent evidence worlds. Confirmed pleasure purring supported the claim. An ordinary meow, purring without an identified emotional state, and purring by another cat left the claim unresolved. Explicit negative evidence and conflicting reports produced their own answers. [Acoustic exchange](experiments/results/cat-behavior-dev101.json)

All 362 source tests passed in 232.982 seconds. [Test run metadata](experiments/results/unittest-dev101.json)

## Volume checkpoint and editorial packing · dev102

Two source indexes agreed on 20,700 entries, 102,450 evidence evaluations, and 40 sampled WAV hashes. Simplified spellings checked across the entire inventory had zero collisions. The dev77 receiver decoded the original-speed checkpoint WAV and independently evaluated seven evidence cases. The gate admitted 1,082 entries and retained 253 eligible candidates for later admission. [Full replay](experiments/results/lexicon-replay-dev102.json) · [Spelling audit](experiments/results/lexical-spellings-dev102.json) · [Legacy receiver](experiments/results/volume-gate-voice-dev102.json)

The volume checkpoint passed all 362 tests in 241.670 seconds. [Test run metadata](experiments/results/unittest-dev102.json)

On the dev102 full review set of 1,370 candidates, local grouping and request-local row numbers reduced input from 614,464 to 430,200 tokenizer tokens. The decoded fields and order of the 5,480 reference links matched the input. The dev101 replay reduced 305,283 to 214,715 under the same tokenizer. This experiment measured input text locally. Model decisions and provider-reported usage have yet to be measured. [Full replay](experiments/results/lexical-repack-full-dev102.json) · [First-pass replay](experiments/results/lexical-repack-first-pass-dev102.json) · [Previous batch replay](experiments/results/lexical-repack-dev101-replay-dev102.json)

All 365 tests passed in 229.270 seconds after adding the packing experiment. The three new checks cover round-trip evidence, mismatched request indexes, and invalid reference pointers or duplicate candidate IDs. [Test run metadata](experiments/results/unittest-repack-dev102.json)

## Reviewed vocabulary carryover · dev103

The two source-index replays reproduced 103,515 evidence evaluations and 40 sampled WAV hashes. OpenCC found zero simplified spelling collisions across the entire 20,913-entry inventory. The frozen logic evidence and all three vocabulary gate records matched dev102. [Carryover replay](experiments/results/lexical-carry-replay-dev103.json)

An original-speed question carried the verified sense of the Nyquist rate. An independent local receiver returned the expected four-valued results across five settings, including equality at the supplied threshold, an observation from another sampler, and contradictory readings. [Sampling-threshold exchange](experiments/results/sampling-threshold-dev103.json)

All 365 tests passed in 236.473 seconds. [Test run metadata](experiments/results/unittest-dev103.json)

## Contextual speech and timing · dev104

The ninth gate compared 216 normalized readings and their 1,574 primary evidence trials. Both vocabulary files match dev103 byte for byte. The new cohort has 169 primary responses, 12 speech-act receipts, 15 rejected domain changes and seven checks that a quoted proposition did not become a receiver fact. The audit matched 246 original-speed recordings against their recorded SHA-256 and duration. They carry 53,741 canonical packet bytes over 25,530.12 seconds of original-speed audio. The dev77 receiver independently decoded and evaluated ten selected trials. [Gate evidence](experiments/results/logic-checkpoint-dev104.json) · [Legacy recheck](experiments/results/contextual-legacy-dev104.json)

After the amended WAV evidence was written, a fresh `python -m unittest discover -s tests -v` completed all 368 tests in 265.945 seconds. The earlier run had crossed the recording update and found five mismatches between its loaded formulas and the updated WAV evidence it read later. [Final test metadata](experiments/results/unittest-dev104.json)

## Hypothetical scenarios · dev105

Five more frozen readings reach 221/240 while both fixed catalogs and the previous 216 reviewed readings remain byte-for-byte or structurally equal. The audit now covers 1,614 primary evidence trials. The new cohort has 40 primary replies, ten actual-world isolation checks and five rejected changes to the world roster. The 80 checked WAV files carry 17,757 canonical packet bytes over 9,968.64 seconds of original-speed audio. Dev77 independently decoded the scenario questions and reevaluated fifteen trials. [Scenario audit](experiments/results/scenario-audit-dev105.json) · [Legacy reevaluation](experiments/results/scenario-legacy-dev105.json)

`python -m unittest discover -s tests -v` passed all 372 tests in 237.095 seconds. [Test run metadata](experiments/results/unittest-dev105.json)

## Frozen logic benchmark closure · dev106

The tenth gate verified all 240 normalized readings and their 1,737 primary evidence trials. It matched the 221 preceding readings and both fixed vocabulary files. The last 19 readings produced 123 primary evidence replies, 19 speech-act receipts, 25 policy-applicability replies, four consequence-isolation checks, and seven rejected scope changes. The audit checked 224 WAV files carrying 46,011 canonical packet bytes over 25,623.84 seconds of original-speed audio. The installed dev77 receiver independently reevaluated eleven selected trials. [Completed benchmark audit](experiments/results/logic-checkpoint-dev106.json) · [Legacy reevaluation](experiments/results/final-logic-legacy-dev106.json)

`python -m unittest discover -s tests -v` passed all 376 tests in 255.054 seconds. [Test run metadata](experiments/results/unittest-dev106.json)

## Vocabulary expansion · dev107

The batch admitted 893 noun senses and 81 action senses, reaching 21,887 fixed entries. Two distinct pinned source indexes reproduced 108,385 evidence evaluations and 40 sampled WAV hashes. The full spelling pass found zero simplified-spelling collisions. The previous three volume gate records and the frozen 240-reading logic audit match dev106. [Vocabulary replay](experiments/results/lexical-replay-dev107.json)

Two original-speed questions asked about the same word pair in different contexts. The receiver returned all four evidence states in six trials, including unknown when the only evidence applied to the other context. [Contextual synonym exchange](experiments/results/synonym-scope-dev107.json)

`python -m unittest discover -s tests -v` passed all 376 tests in 249.584 seconds. [Test run metadata](experiments/results/unittest-dev107.json)

## Translation review batching and resume

The 6,900-row queue round-tripped without evidence changes. Under the same local tokenizer, full source objects took 1,325,202 input tokens, compact rows with inline parents took 617,890, and batched shared parents took 533,943 in 308 requests. The configured 1,800-token input limit held for every emitted request. These are local counts of the generated prompts. [Prompt budget](experiments/results/translation-review-budget-dev107.json)

An offline replay reconstructed 777 previously admitted review records exactly. After 565 recorded decisions, repacking sent only the 212 pending items and used 19,940 input tokens against 67,415 for resending the complete compact batch. The reconstructed admission preview selected all 777 historical rows. A fresh 24-row packet also completed the staging and admission preview with 19 selected and five editorial holds. [Replay](experiments/results/translation-review-replay-dev107.json) · [Fresh packet preview](experiments/results/translation-review-fresh-dev107.json)

All 379 unit and integration tests passed in 282.707 seconds, including the new projection, packet budget and resume checks. [Test run metadata](experiments/results/unittest-translation-review-dev107.json)

## Batched editorial review · dev108

The original and alternate pinned WordNet indexes produced matching catalogs, 111,870 evidence evaluations and 40 sampled original-speed WAV hashes. All 22,584 spellings were distinct after simplified Chinese normalization. The 240 frozen logic results and the three completed vocabulary gate audits match dev107. Run `python runs/language-dev108/verify_inventory.py` after generating the primary and alternate audits. [Replay](experiments/results/lexical-replay-dev108.json)

Local preparation of the same 1,392 source candidates used 147,823 input tokens in compact packets, compared with 295,804 for source JSON. Staging retained 301 explicit holds and nine input conflicts. Editorial near-neighbor review held three further entries, and formal admission wrote 697 noun senses. Preparing from the new baseline skipped 1,010 existing decisions and produced 258 requests for the 5,890 remaining candidates. [Staging](experiments/results/editorial-staging-dev108.json) · [Admission](experiments/results/lexicon-admission-dev108.json) · [Resume](experiments/results/translation-review-next-dev108.json)

`python -m unittest discover -s tests -v` passed 381 tests in 250.958 seconds. [Test run metadata](experiments/results/unittest-dev108.json)
