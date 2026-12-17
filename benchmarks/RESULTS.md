# First synthetic comparison results

**Run:** GitHub Actions run [#49969672223](https://github.com/coffeefrost/samplesieve/actions/runs/49969672223)  
**Runtime:** Ubuntu GitHub-hosted runner, Python 3.12  
**Reference:** `gorillacompression==1.0.2`  
**Dataset:** Five deterministic synthetic signals, 4,096 float64 samples each  
**Raw output:** [ci-synthetic-python312.csv](results/ci-synthetic-python312.csv)

These are one-run CI observations, not publication-quality performance measurements. Hosted-runner hardware and load vary. Do not generalize the timings or treat this as proof that SampleSieve is better overall.

## Storage results

| Signal | Gorilla framed estimate | SampleSieve container | zlib(Gorilla payload)* | zlib(SampleSieve) |
|---|---:|---:|---:|---:|
| Smooth | 27,054 B | 2,333 B | — | 1,215 B |
| Smooth + spikes | 28,848 B | 2,477 B | — | 1,301 B |
| Periodic | 33,708 B | 13,565 B | — | 8,612 B |
| Random noise | 33,803 B | 62,749 B | — | 40,548 B |
| Rare spikes | 537 B | 621 B | — | 84 B |

*The benchmark currently reports Gorilla's encoded value payload and a framed estimate that adds the count and float-format fields. The table deliberately does not report a zlib(Gorilla) value because that transform has not been included in the harness yet.

The raw float64 size is 32,768 bytes in every row. zlib(raw) sizes were 29,911 B (smooth), 29,911 B (smooth + spikes), 31,684 B (periodic), 31,505 B (noise), and 94 B (rare spikes).

## What this says—and does not say

- SampleSieve's complete container was much smaller than the Gorilla values-only estimate on the smooth and periodic synthetic cases.
- SampleSieve expanded the random-noise data beyond raw float64 storage. Even after zlib, it remained larger than zlib(raw) for this case.
- On the rare-spike signal, Gorilla's lossless values-only representation was smaller than the SampleSieve container. zlib(SampleSieve) was slightly smaller than zlib(raw), but that is a narrow synthetic result.
- The benchmark verified Gorilla's exact value round-trip and SampleSieve's registered event masks and numeric error bounds on all five cases.
- Gorilla is lossless; SampleSieve is lossy within a sampled absolute-error bound and stores masks for predicates registered before encoding. Their guarantees differ, so size alone is not a complete comparison.

## Next research requirements

This is only a harness smoke test. It still needs repeated trials with medians and dispersion, peak process RSS for both codecs, Chimp/Chimp128, a separately implemented bounded-error Swing/Swinging Door baseline, zlib(Gorilla) measurements, and licensed real-world telemetry datasets with provenance. See [benchmark methodology](README.md) and [research issue #1](https://github.com/coffeefrost/samplesieve/issues/1).
