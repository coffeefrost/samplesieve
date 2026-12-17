# Expanded synthetic benchmark results

**Run:** GitHub Actions [#49974598571](https://github.com/coffeefrost/samplesieve/actions/runs/49974598571)  
**Commit:** `3c1ba4faa9a0a18072905214d5cec431dbeff438`  
**Runtime:** Python 3.14.10; `gorillacompression==1.0.2`; `floatbungler==0.1.2`  
**Protocol:** Two warmups, five timed trials; medians reported  
**Datasets:** Five deterministic synthetic signals, 4,096 float64 samples each  
**Raw size:** 32,768 bytes per dataset  
**Artifact:** [Downloadable benchmark CSV](https://github.com/coffeefrost/samplesieve/actions/runs/49974598571) (artifact `samplesieve-benchmark-3c1ba4faa9a0a18072905214d5cec431dbeff438`; retained until 2027-03-17)

This report records the expanded artifact's measured values. It supersedes the older Gorilla-only table. These are reproducible CI observations, not publication-quality performance measurements. Hosted-runner hardware and load vary; do not generalize timings or treat this as proof that SampleSieve is better overall.

## Storage

All sizes are bytes. “Gorilla framed” adds the reference API's 8-byte sample count and 1-byte float-format tag to its values payload. SampleSieve sizes include its complete container, metadata, and registered mask.

| Signal | zlib(raw) | Gorilla framed | zlib(Gorilla framed) | Chimp | Chimp128 | SampleSieve | zlib(SampleSieve) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Smooth | 29,911 | 27,054 | 26,772 | 24,912 | 24,942 | 2,333 | 1,215 |
| Smooth + spikes | 29,911 | 28,848 | 27,791 | 24,921 | 24,951 | 2,477 | 1,301 |
| Periodic | 31,684 | 33,708 | 32,017 | 28,940 | 28,985 | 13,565 | 8,612 |
| Random noise | 31,505 | 33,803 | 33,014 | 32,843 | 32,831 | 62,749 | 40,548 |
| Rare spikes | 94 | 537 | 35 | 1,047 | 4,630 | 621 | 84 |

## Encode/decode time

Median milliseconds per 4,096-sample dataset. These figures are specific to this runner, Python version, dependency versions, and implementation choices.

| Signal | Gorilla encode | Chimp encode | Chimp128 encode | SampleSieve encode | Gorilla decode | Chimp decode | Chimp128 decode | SampleSieve decode |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Smooth | 3.898 | 0.258 | 0.734 | 7.051 | 55.165 | 0.333 | 0.336 | 0.453 |
| Smooth + spikes | 3.962 | 0.266 | 0.742 | 6.961 | 60.920 | 0.329 | 0.337 | 0.467 |
| Periodic | 3.795 | 0.292 | 0.763 | 13.421 | 64.771 | 0.369 | 0.379 | 0.808 |
| Random noise | 3.708 | 0.313 | 0.787 | 32.010 | 63.242 | 0.407 | 0.421 | 2.206 |
| Rare spikes | 1.670 | 0.037 | 0.071 | 1.179 | 1.509 | 0.084 | 0.120 | 0.448 |

## Error, event masks, and memory

| Signal | SampleSieve max absolute error | Registered mask exact |
|---|---:|---|
| Smooth | 0.149815525721 | Yes |
| Smooth + spikes | 0.149815525721 | Yes |
| Periodic | 0.099410329923 | Yes |
| Random noise | 0.495372552192 | Yes |
| Rare spikes | 45 | Yes |

The configured per-dataset tolerance is enforced by the benchmark; the recorded maximum error is not a universal error guarantee outside the encoded input and selected tolerance. All five registered masks matched exactly.

Peak RSS medians were similar across implementations and appear dominated by interpreter/process overhead at this small scale:

| Signal | Gorilla RSS | Chimp RSS | Chimp128 RSS | SampleSieve RSS |
|---|---:|---:|---:|---:|
| Smooth | 23.56 MiB | 23.56 MiB | 23.56 MiB | 23.56 MiB |
| Smooth + spikes | 23.93 MiB | 23.93 MiB | 23.93 MiB | 23.93 MiB |
| Periodic | 24.05 MiB | 24.20 MiB | 24.20 MiB | 24.20 MiB |
| Random noise | 24.84 MiB | 24.84 MiB | 24.84 MiB | 24.84 MiB |
| Rare spikes | 24.97 MiB | 24.97 MiB | 24.97 MiB | 24.97 MiB |

SampleSieve's separate `tracemalloc` peaks were 108,784; 109,144; 160,032; 495,760; and 99,544 bytes respectively. RSS includes the Python interpreter and imported libraries; this experiment does not establish a codec-only memory advantage.

## Interpretation and limitations

- SampleSieve's container is substantially smaller on these smooth and smooth-with-spikes examples, and smaller on the periodic example.
- It expands random noise to 62,749 bytes, larger than raw float64 storage and all listed lossless payloads.
- On rare spikes, Gorilla and Chimp are smaller as raw payloads; zlib(Gorilla) is the smallest representation in this run.
- SampleSieve is lossy within a configured maximum absolute-error bound and preserves masks for predicates registered before encoding. Gorilla, Chimp, and Chimp128 are intended as lossless comparators. Different guarantees mean size alone is not a complete comparison.
- SampleSieve encode time is slower than Chimp/Chimp128 on all five datasets. Its decode time is slower than Chimp/Chimp128, but much faster than the measured Gorilla decode in this particular run.
- zlib results are secondary container-compression experiments, not a proposed production wire format.
- Chimp/Chimp128 numbers come from the pinned `floatbungler` dependency and have round-trip checks in this harness; independent canonical conformance has not been established.
- Five synthetic datasets of 4,096 samples are not representative of production telemetry. No real-world compression ratio, throughput, memory, cost saving, or ROI claim is supported.

## Remaining research gates

1. Independently reproduce the results on another machine and inspect implementation/version parity for all comparators.
2. Execute and review the USGS real-data acquisition workflow; no real-world dataset is represented here yet.
3. Add event-fidelity and workload-specific evaluations, including irregular sampling and missing data.
4. Implement and validate an independent bounded-error baseline before making any Swinging Door comparison.
5. Measure larger datasets, streaming memory, framing/transport overhead, and end-to-end resource use.

See [benchmark methodology](README.md), [research issue #1](https://github.com/coffeefrost/samplesieve/issues/1), and the [technical roadmap](../TECHNICAL_ROADMAP.md).
