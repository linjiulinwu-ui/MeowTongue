# Modem and measurement method

For bit b the transmitted samples are s[n] = round(12000 sin(2π f_b n / 8000)), 0 ≤ n < 32. Each symbol contains four or eight cycles. Over that integer window the tones are orthogonal. For each candidate tone compute Z_b = Σ r[n] exp(−j2π f_b n / 8000). Choose the larger |Z_b|. Magnitude removes dependence on a fixed carrier phase within the window. A clock offset or unknown symbol boundary changes the window and can break detection.

At 32 samples/bit the gross rate is 250 bit/s. A payload of L bytes occupies 8L/250 seconds. RIFF headers and shared codebook distribution are excluded from the benchmark payload count. The control report gives PCM airtime and measured wall time separately. File-mode computation can finish faster than playback.

## Four experiments

A generates the same recoverable request for controlled English, compact UTF-8 JSON, ordinary MessagePack and AWLP. Count 8 × serialized bytes, including AWLP's version and CRC. No codec uses compression. The baseline formats have no added CRC. Counts describe this schema and do not estimate entropy or model-token costs.

B computes sample power P over each clean signal, adds independent normal variates with variance P × 10^(−SNR/10), rounds and clips to PCM16. Requested SNR is a pre-clipping power ratio. Heavy clipping at low SNR changes the distribution. Report Hamming errors divided by all transmitted bits, and count any bit difference as a failed frame. Zero observed errors has a finite denominator.

C uses known format selection and a separate spawned receiver. Only a PCM array and public format name cross to the receiving process. The evaluator checks the returned decision and exact decoded request against the sender-side oracle. The acceptance region is [0,99]² and confidence ≥ 0.80. Every trial counts, including parse and CRC failures. All codecs receive the same seeded noise prefix per trial. Mean computation covers request serialization through the worker's decision and local result delivery. The reply transport is measured separately in the WAV demo. Dataset IDs follow trial order. Coordinates are uniform integers from −20 through 119, confidence is sampled from 0.60 through 1.00 in hundredths.

D times encoding, decoding, modulation and demodulation in batches with perf_counter_ns and process_time_ns. A separate pass records peak tracemalloc bytes. This measures traced allocations, with incomplete coverage of native allocations. It is not RSS or energy usage. Results are single local runs with system load and timer granularity effects. Raw data include all generated inputs and software versions.
