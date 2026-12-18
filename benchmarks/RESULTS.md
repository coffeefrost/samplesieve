# Expanded synthetic benchmark results

**Run:** GitHub Actions [#49995191022](https://github.com/coffeefrost/samplesieve/actions/runs/49995191022)  
**Commit:** `e83fabc7f3ec0cd53f9382b43a9fb37fcc0ca776`  
**Runtime:** Ubuntu GitHub-hosted runner, Python 3.14.10  
**Dependencies:** `gorillacompression==1.0.2`, `floatbungler==0.1.2`  
**Protocol:** Two warmups, five timed trials; medians reported  
**Dataset:** Five deterministic synthetic signals, 4,096 float64 samples each (32,768 raw bytes)  
**Raw CSV:** downloadable [benchmark artifact](https://github.com/coffeefrost/samplesieve/actions/runs/49995191022)  
**Artifact:** `samplesieve-benchmark-e83fabc7f3ec0cd53f9382b43a9fb37fcc0ca776` (retained until 2027-03-17)

The complete 18-job CI run passed, including this benchmark, the cross-platform test matrix, 10,000-run fuzz smoke test, and dependency audit. The measurements below are copied from the run's uploaded CSV, not estimated from an earlier run.

These are reproducible CI observations, not publication-quality performance measurements. Hosted-runner hardware and load vary. The five signals are synthetic and short. Do not generalize the timings or treat this as proof that SampleSieve is better overall.

## Storage results

| Signal | zlib(raw) | Gorilla payload | Chimp payload | Chimp128 payload | Gorilla framed estimate | zlib(Gorilla framed) | SampleSieve container | zlib(SampleSieve) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Smooth | 29,911 B | 27,045 B | 24,912 B | 24,942 B | 27,054 B | 26,772 B | 2,333 B | 1,215 B |
| Smooth + spikes | 29,911 B | 28,839 B | 24,921 B | 24,951 B | 28,848 B | 27,791 B | 2,477 B | 1,301 B |
| Periodic | 31,684 B | 33,699 B | 28,940 B | 28,985 B | 33,708 B | 32,017 B | 13,565 B | 8,612 B |
| Random noise | 31,505 B | 33,794 B | 32,843 B | 32,831 B | 33,803 B | 33,014 B | 62,749 B | 40,548 B |
| Rare spikes | 94 B | 528 B | 1,047 B | 4,630 B | 537 B | 35 B | 621 B | 84 B |

Gorilla's values-only payload is measured directly; its framed estimate adds the 8-byte sample count and 1-byte float-format tag used by the reference API. The compressed Gorilla estimate compresses the values payload and then adds those 9 framing bytes. Chimp and Chimp128 columns are library payload lengths; no comparable container/framing estimate is included for them. SampleSieve sizes include its complete binary container, metadata, and registered mask. zlib is shown as an additional generic compression layer, not as a proposed production wire format.

## Median encode/decode time

Milliseconds; lower is faster. These are measurements from this hosted runner only.

| Signal | Gorilla encode | Chimp encode | Chimp128 encode | SampleSieve encode | Gorilla decode | Chimp decode | Chimp128 decode | SampleSieve decode |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Smooth | 7.217 | 0.366 | 0.770 | 12.138 | 31.262 | 0.427 | 0.448 | 0.809 |
| Smooth + spikes | 7.055 | 0.366 | 0.772 | 11.668 | 32.840 | 0.414 | 0.445 | 1.154 |
| Periodic | 6.839 | 0.406 | 0.807 | 21.755 | 28.317 | 0.459 | 0.493 | 1.330 |
| Random noise | 6.739 | 0.451 | 0.837 | 51.393 | 28.448 | 0.499 | 0.543 | 3.632 |
| Rare spikes | 3.038 | 0.053 | 0.093 | 2.513 | 2.417 | 0.128 | 0.171 | 0.767 |

SampleSieve encoding is materially slower than the tested lossless libraries on most of these cases, especially high-entropy noise. Its decode path is much faster than this Gorilla implementation but slower than Chimp/Chimp128 in this run. These measurements do not include a complete end-to-end transport, database, or customer pipeline.

## Process memory

Peak RSS median/max in bytes. The worker process includes the Python interpreter and imported libraries; this is not codec-only memory.

| Signal | Gorilla median / max | Chimp median / max | Chimp128 median / max | SampleSieve median / max | SampleSieve tracemalloc peak |
|---|---:|---:|---:|---:|---:|
| Smooth | 24,502,272 / 24,502,272 | 24,502,272 / 24,502,272 | 24,502,272 / 24,502,272 | 24,502,272 / 24,502,272 | 108,784 B |
| Smooth + spikes | 24,895,488 / 24,895,488 | 24,895,488 / 24,895,488 | 24,895,488 / 25,026,560 | 25,026,560 / 25,026,560 | 109,144 B |
| Periodic | 25,157,632 / 25,157,632 | 25,157,632 / 25,157,632 | 25,157,632 / 25,157,632 | 25,157,632 / 25,157,632 | 160,032 B |
| Random noise | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 495,760 B |
| Rare spikes | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 26,075,136 / 26,075,136 | 99,544 B |

The RSS measurements are clustered at the same process-level values, so this run does not establish a meaningful memory advantage for any codec. SampleSieve's tracemalloc number measures Python-tracked allocations only and is not directly comparable to process RSS.

## Correctness checks and interpretation

- All five SampleSieve cases passed the benchmark's numeric maximum-error check against the configured tolerance and returned the exact registered Boolean mask (`registered_mask_exact=True`).
- The configured tolerances were 0.15 for smooth and smooth-with-spikes, 0.10 for periodic, 0.50 for noise, and 50.0 for rare spikes. Observed maximum errors were approximately 0.149816, 0.149816, 0.099410, 0.495372, and 45 respectively.
- Gorilla, Chimp, and Chimp128 each passed exact round-trip checks in this harness. This is a local check of the selected library versions and input path, not independent conformance verification of their published specifications.
- SampleSieve's container was substantially smaller on smooth and smooth-with-spikes, and smaller on periodic. It expanded random noise beyond raw float64 storage, including after zlib.
- On rare spikes, Gorilla was the smallest representation in this comparison; zlib(Gorilla framed) was 35 B, while zlib(SampleSieve) was 84 B.
- Gorilla, Chimp, and Chimp128 are tested here as lossless codecs. SampleSieve is lossy within a sampled absolute-error bound and preserves masks for predicates registered before encoding. Their guarantees differ; byte size alone is not an apples-to-apples quality comparison.

## Remaining evidence requirements

This remains a synthetic harness, not a real-world performance claim. Outstanding work includes:

1. Independent review/conformance vectors for the lossless reference implementations and SampleSieve v1 format.
2. A separately implemented bounded-error Swinging Door baseline with a clearly specified sampled-point guarantee.
3. Expand the first USGS real-data benchmark across multiple sites/seasons and compare against database-native compression and deadband.
4. Report trial dispersion, CPU model, OS/kernel, compiler/dependency versions, and complete framing/transport overhead.
5. Compare against native database deadband and compression on a real target deployment.
6. Independent reproduction and customer-data evaluation.

See [benchmark methodology](README.md), [first real-data results](REAL_DATA_RESULTS.md), [real-data acquisition notes](REAL_DATA.md), and [research issue #1](https://github.com/coffeefrost/samplesieve/issues/1).
