# First synthetic comparison results

**Run:** GitHub Actions [#49970020651](https://github.com/coffeefrost/samplesieve/actions/runs/49970020651)  
**Runtime:** Ubuntu GitHub-hosted runner, Python 3.12.16  
**Reference:** `gorillacompression==1.0.2`  
**Protocol:** Two warmups, five timed trials; median encode/decode times  
**Dataset:** Five deterministic synthetic signals, 4,096 float64 samples each  
**Raw output:** [ci-synthetic-python312.csv](results/ci-synthetic-python312.csv)  
**Downloadable CI artifact:** [benchmark CSV artifact](https://github.com/coffeefrost/samplesieve/actions/runs/49970020651)

The storage table below is retained from the earlier Gorilla-only CI run; it does not include Chimp/Chimp128 or RSS values. The expanded benchmark passed in GitHub Actions run [#49974598571](https://github.com/coffeefrost/samplesieve/actions/runs/49974598571) on commit `3c1ba4faa9a0a18072905214d5cec431dbeff438`. Its uploaded artifact is named `samplesieve-benchmark-3c1ba4faa9a0a18072905214d5cec431dbeff438` and contains the expanded CSV schema: Gorilla, Chimp, Chimp128, SampleSieve, and repeated isolated-process RSS median/maximum measurements. The artifact is retained until 2027-03-17. Download the artifact for the raw measurements; do not infer new values from the historical table.

These are reproducible CI observations, not publication-quality performance measurements. Hosted-runner hardware and load vary. Do not generalize the timings or treat this as proof that SampleSieve is better overall.

## Storage results

| Signal | zlib(raw) | Gorilla framed estimate | zlib(Gorilla framed estimate) | SampleSieve container | zlib(SampleSieve) |
|---|---:|---:|---:|---:|---:|
| Smooth | 29,911 B | 27,054 B | 26,772 B | 2,333 B | 1,215 B |
| Smooth + spikes | 29,911 B | 28,848 B | 27,791 B | 2,477 B | 1,301 B |
| Periodic | 31,684 B | 33,708 B | 32,017 B | 13,565 B | 8,612 B |
| Random noise | 31,505 B | 33,803 B | 33,014 B | 62,749 B | 40,548 B |
| Rare spikes | 94 B | 537 B | 35 B | 621 B | 84 B |

The raw float64 size is 32,768 bytes in every row. Gorilla's values-only payload is measured directly; its framed estimate adds the 8-byte sample count and 1-byte float-format tag needed by the reference API. The compressed Gorilla estimate compresses the payload and then adds those 9 framing bytes. SampleSieve sizes include its complete binary container, metadata, and registered mask.

## What this says—and does not say

- SampleSieve's complete container was much smaller than Gorilla's framed estimate on the smooth and smooth-with-spikes synthetic cases.
- SampleSieve was also smaller than Gorilla on the periodic case, though its advantage was narrower.
- SampleSieve expanded the random-noise data beyond raw float64 storage. Even after zlib, it remained larger than zlib(raw) and zlib(Gorilla).
- On the rare-spike signal, Gorilla's lossless representation was much smaller than the SampleSieve container. zlib(SampleSieve) was slightly smaller than zlib(raw), while zlib(Gorilla) was smallest.
- The benchmark verified Gorilla's exact value round-trip and SampleSieve's registered event masks and numeric error bounds on all five cases.
- Gorilla is lossless; SampleSieve is lossy within a sampled absolute-error bound and stores masks for predicates registered before encoding. Their guarantees differ, so size alone is not a complete comparison.

## Timing and memory

The historical CSV reports only SampleSieve's Python allocation peak from `tracemalloc`. The expanded artifact now reports repeated isolated-process peak RSS for all four codec implementations (median and maximum) plus SampleSieve's separate tracemalloc peak. RSS includes interpreter and imported-library overhead, so it is a process-level comparison rather than codec-only memory. Hosted-runner timing and memory remain environment-dependent and are not production throughput or memory guarantees.

## Next research requirements

This remains a synthetic harness. Chimp/Chimp128 and isolated-process RSS are included in the expanded benchmark artifact, but the numerical results still need review before being copied into a static results table, and canonical Chimp/Chimp128 conformance remains unverified. Remaining work: a separately implemented bounded-error Swing/Swinging Door baseline, execute and review the USGS real-data acquisition workflow, event-fidelity analysis, and independent reproduction. See [benchmark methodology](README.md) and [research issue #1](https://github.com/coffeefrost/samplesieve/issues/1).
