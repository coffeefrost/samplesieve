# First synthetic comparison results

**Run:** GitHub Actions [#49970020651](https://github.com/coffeefrost/samplesieve/actions/runs/49970020651)  
**Runtime:** Ubuntu GitHub-hosted runner, Python 3.12.16  
**Reference:** `gorillacompression==1.0.2`  
**Protocol:** Two warmups, five timed trials; median encode/decode times  
**Dataset:** Five deterministic synthetic signals, 4,096 float64 samples each  
**Raw output:** [ci-synthetic-python312.csv](results/ci-synthetic-python312.csv)  
**Downloadable CI artifact:** [benchmark CSV artifact](https://github.com/coffeefrost/samplesieve/actions/runs/49970020651)

The storage table below is retained from the earlier Gorilla-only CI run; it does not include Chimp/Chimp128 values. The expanded benchmark ran successfully in GitHub Actions run [#49972606768](https://github.com/coffeefrost/samplesieve/actions/runs/49972606768) on commit `2b6f15bda7e25cdb1ce7ea4722b16b6af3d72ba8`. Its uploaded artifact is named `samplesieve-benchmark-2b6f15bda7e25cdb1ce7ea4722b16b6af3d72ba8` and contains the expanded CSV schema. The artifact is retained until 2027-03-17. The connector exposed artifact metadata but not the binary CSV contents, so no Chimp/Chimp128 measurements are reproduced here. Do not infer their results from the historical table.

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

The CSV reports median timings after two warmups and five trials. SampleSieve's memory column is Python allocation peak from `tracemalloc`, not process RSS, and Gorilla's allocation peak is not measured. Timings remain dependent on the shared hosted runner and should not be read as production throughput.

## Next research requirements

This remains a synthetic harness. Chimp/Chimp128 are now included in the expanded benchmark, but their numerical results still need extraction and review from the CI artifact, and canonical conformance remains unverified. Remaining work: a separately implemented bounded-error Swing/Swinging Door baseline, licensed real-world telemetry datasets with provenance, process RSS for every codec, event-fidelity analysis, and independent reproduction. See [benchmark methodology](README.md) and [research issue #1](https://github.com/coffeefrost/samplesieve/issues/1).
