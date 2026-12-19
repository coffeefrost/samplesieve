# SampleSieve

[![Tests](https://github.com/coffeefrost/samplesieve/actions/workflows/tests.yml/badge.svg)](https://github.com/coffeefrost/samplesieve/actions/workflows/tests.yml)

**Approximate the signal. Keep the events exact.**

SampleSieve is an experimental codec for sampled numeric time series. The current package supports Python 3.11–3.15 (Python 3.10 reached end of life in October 2026). It stores two deliberately separate channels:

1. A piecewise-linear numeric reconstruction with a verified maximum absolute error bound at every original sample.
2. Exact, bit-packed Boolean masks for predicates registered before encoding.

A short spike may be smoothed out of the approximate waveform while its registered event mask still records the exact samples at which the condition was true.

This is not lossless numeric compression. Original numeric samples between retained anchors are discarded. The current Python distribution and import name remain `semtrace` for 0.2.x compatibility. The `samplesieve-demo` command is the branded entry point; `semtrace-demo` remains as a compatibility alias. The distribution name will only change after its package-index availability and migration path are verified.

## Install and run

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
samplesieve-demo  # semtrace-demo remains available as a compatibility alias
```

## Local evaluation workbench

An optional browser-based CSV workbench is available for offline, single-column experiments.
Install it with `python -m pip install -e ".[studio]"`, then run `samplesieve-studio`.
It binds to localhost, processes the selected CSV locally, and exports a row-aligned
verification CSV plus a JSON report. It is an experimental evaluation aid, not a
production application. See [the Studio guide](docs/LOCAL_STUDIO.md) for its workflow
and limitations.

## Minimal API

```python
from semtrace import Predicate, encode, decode_numeric, query_mask, to_bytes, from_bytes

samples = [65, 66, 67, 92, 67, 66]
stream = encode(samples, [Predicate("overheat", "ge", 85)], tolerance=10)

approximate = decode_numeric(stream)          # lossy numeric reconstruction
alarm_truth = query_mask(stream, "overheat")  # exact original Boolean sequence
blob = to_bytes(stream)
restored = from_bytes(blob)
```

For bounded pull-based processing, iter_encode_chunks yields independently
encoded chunks and does not read the next chunk until the consumer asks for it:

```python
from semtrace import Predicate, iter_encode_chunks

for chunk in iter_encode_chunks(
    sample_source(),
    [Predicate("overheat", "ge", 85)],
    tolerance=0.25,
    max_samples=1024,
):
    send_or_store(chunk.to_bytes())
```

This is a finite chunk iterator over the batch encoder, not a complete edge
agent. The caller remains responsible for durable writes, sequence metadata,
acknowledgements, retries, restart recovery, and upstream backpressure. It
bounds the source buffer by sample count, not total process memory.

A separate `iter_encode_online` prototype uses a greedy bounded-state strategy rather than calling the finite-batch STC1 encoder:

```python
from semtrace import (
    Predicate,
    decode_online_segment,
    iter_encode_online,
    verify_online_segment,
)

samples = [65, 66, 67, 92, 67, 66]
for segment in iter_encode_online(
    iter(samples),
    [Predicate("overheat", "ge", 85)],
    tolerance=1,
    max_samples=64,
):
    original_segment = samples[segment.start_index : segment.end_index + 1]
    assert verify_online_segment(segment, original_segment)["passed"]
    approximate = decode_online_segment(segment)
```

This experimental API emits `OnlineSegment` objects with global sample indices and exact registered masks. Adjacent numeric segments share one endpoint; later segments' masks omit that already-owned boundary, with `mask_start_index` identifying mask ownership. Its default segment cap is 64 samples (maximum 4,096), which bounds candidate-scan work per new sample without imposing a lifetime input limit. It uses a sample-count flush, not a wall-clock latency flush. It has no stable binary format, is not compatible with STC1 or `ChunkJournal`, and does not add timestamps, gaps, async backpressure, durable delivery, raw fallback, or restart recovery. It is a research prototype, not a production ingestion path.

## Local chunk journal

An experimental local append-only journal is available through `ChunkJournal`:

```python
from semtrace import ChunkJournal, iter_encode_chunks

with ChunkJournal("telemetry.ssj") as journal:
    for chunk in iter_encode_chunks(sample_source(), max_samples=1024):
        journal.append(chunk)
```

Each journal frame contains a sequence number, a complete STC1 payload, and CRC-32. Appends flush and fsync before returning. Incomplete final writes are rejected unless the caller explicitly opts into truncating only the final partial frame. See [SSJ1 journal documentation](docs/JOURNAL_V1.md) for recovery and single-writer limitations. This remains an experimental local persistence primitive, not a production streaming agent.

## Guarantees

- Numeric reconstruction is piecewise linear between retained anchors.
- The encoder subdivides segments until every original sample's interpolation error is within the requested absolute tolerance.
- Registered predicate masks preserve the exact sample-by-sample Boolean result from the original values.
- Serialization is deterministic and validated with a CRC-32 checksum.

See [DESIGN.md](DESIGN.md) for the mathematical invariants, correctness argument, complexity bounds, and open research questions.

## Limitations

- Unregistered predicates cannot be recovered exactly.
- This is not lossless numeric compression and says nothing about unknown behavior between samples.
- The core encoder and STC1 parser are finite-batch and in-memory. `iter_encode_chunks` still calls that batch encoder per chunk. `iter_encode_online` is a separate experimental sample-index prototype with no stable serialization or journal integration; neither API provides a production timestamp-aware ingestion pipeline, end-to-end backpressure, durable delivery, or total process-RSS limits.
- The reference implementation caps streams at 1,000,000 samples, 256 predicates, 4,000,000 total predicate-mask cells, 50,000,000 encoder sample comparisons per call, 1,024 characters per predicate name, 1 MiB of predicate metadata, and 64 MiB per serialized container.
- No entropy coding is implemented.
- High-entropy/noisy inputs can become larger than raw storage.
- CRC-32 detects accidental corruption; it is not cryptographic authentication.
- The binary format is a reference implementation, not a finalized interoperability standard.

## Preliminary synthetic benchmark

Run `python -m pip install -e ".[benchmark]"` followed by `python benchmarks/bench.py`. The reproducible harness compares raw float64, zlib(raw), Gorilla, Chimp, Chimp128, SampleSieve, and zlib(SampleSieve) across deterministic synthetic signal shapes. Chimp/Chimp128 use a pinned third-party reference implementation with exact local round-trip checks; canonical implementation conformance is not yet independently verified. It reports encoded sizes, encode/decode times, SampleSieve allocation peak, numeric error, and exact registered-mask verification. Gorilla is a lossless baseline; SampleSieve is bounded-error, so their guarantees differ. See [benchmark methodology](benchmarks/README.md) for accounting details and limitations.

Historical raw/zlib-only measurements from an earlier local run (Python 3.13; retained for context, not directly comparable to the newer CI run) produced:

| Dataset | Anchors | Raw float64 | zlib(raw) | SampleSieve | zlib(SampleSieve) |
|---|---:|---:|---:|---:|---:|
| Smooth | 109 | 32,768 B | 29,911 B | 2,337 B | 1,222 B |
| Smooth + 3 spikes | 118 | 32,768 B | 29,911 B | 2,481 B | 1,306 B |
| Random noise | 3,885 | 32,768 B | 31,505 B | 62,753 B | 41,070 B |

These are illustrative synthetic measurements, not general performance claims. For the current comparison and raw CI artifact, see [benchmarks/RESULTS.md](benchmarks/RESULTS.md). They show both the intended case (geometrically simple signals under a chosen tolerance) and an important failure mode (high-entropy signals). The benchmark now includes pinned Chimp/Chimp128 baselines; the latest CI artifact is linked from the results page. A separately implemented bounded-error Swing/Swinging Door baseline remains outstanding. The first USGS real-data comparison is now documented in [benchmarks/REAL_DATA_RESULTS.md](benchmarks/REAL_DATA_RESULTS.md), with acquisition and provenance requirements in [benchmarks/REAL_DATA.md](benchmarks/REAL_DATA.md).

## Rare-event example

The [rare-event example](examples/rare_event.py) demonstrates the central design: a one-sample spike can be absent from the approximate waveform while its pre-registered alarm bit remains exact.

```bash
python examples/rare_event.py
```

See [SECURITY.md](SECURITY.md) for the parser threat model and responsible reporting guidance.

## Commercial direction

The most plausible initial market is industrial and IoT telemetry preprocessing: reduce the amount of numeric history sent to or retained by an existing historian while keeping explicitly registered alarm conditions exact at the sampled input points. SampleSieve is not a historian, alerting system, or drop-in replacement for InfluxDB, Apache IoTDB, TimescaleDB, or an industrial PI system.

The commercial hypothesis is an edge-side SDK/agent plus paid deployment, integration, validation, and support—not a paywall around the current reference codec. Before making a savings claim or charging for a production deployment, the project needs a production-grade timestamp-aware ingestion path, end-to-end backpressure and durable recovery, permissioned customer telemetry evaluations, event-fidelity studies, operational observability, and an independently reproducible benchmark. See [COMMERCIALIZATION.md](COMMERCIALIZATION.md) for customer hypotheses, monetization options, validation gates, and risks, and [TECHNICAL_ROADMAP.md](TECHNICAL_ROADMAP.md) for the engineering standards and evidence-gated execution plan; [PILOT_OFFER.md](PILOT_OFFER.md) describes a paid, offline evaluation engagement without promising production readiness or savings.

## Prior art and research status

The broad problem area is established: lossy compression can affect downstream event detection, and semantic compression of numeric data has prior implementations. SampleSieve does not claim absolute first-ever novelty, patentability, or freedom to operate. Its narrower engineering hypothesis is that a separately addressable exact truth-mask channel paired with an error-bounded geometric reconstruction may be useful. Whether that combination is distinct or useful remains unproven.

Starting points:
- [MILTON: quantifying the impact of lossy transformations on event detection](https://dbis.ipd.kit.edu/english/722_2411.php)
- [Evaluation of lossy compression and change-detection combinations](https://www.sciencedirect.com/science/article/pii/S0306437916300266)
- [Sempress Core: semantic compression for numeric tabular data](https://github.com/jalyper/sempress-core)
- [Progressive Bounded Error Piecewise Linear Approximation / Swing-RR](https://pmc.ncbi.nlm.nih.gov/articles/PMC11722988/) — directly relevant to the piecewise-linear bounded-error numeric channel.
- [Gorilla: A Fast, Scalable, In-Memory Time Series Database](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf)
- [Chimp: Efficient Lossless Floating Point Compression](https://www.vldb.org/pvldb/vol15/p3058-li.pdf)

See [TECHNICAL_ROADMAP.md](TECHNICAL_ROADMAP.md) for the detailed, current engineering roadmap and production-readiness gates.

## Roadmap

- [x] Piecewise-linear bounded-error numeric reconstruction
- [x] Exact registered predicate masks
- [x] Bit-packed masks and checksummed binary container
- [x] Deterministic serialization round-trip and corruption tests
- [x] Reproducible synthetic benchmark against raw float64, zlib, Gorilla, Chimp, and Chimp128
- [x] Experimental bounded-state online segmentation reference
- [ ] Production timestamp-aware ingestion with backpressure, durable sink acknowledgements, raw fallback, and restart recovery
- [ ] Stateful predicates (hysteresis, dwell time, rate-of-change)
- [ ] Independently implemented bounded-error Swinging Door baseline and real-database native compression/deadband comparisons
- [x] Property-based round-trip tests and malformed-metadata regression cases
- [ ] Dedicated fuzzing campaign and independent format review
- [x] Acquire and benchmark a first real USGS continuous-data sample with raw-page and CSV checksums
- [ ] Expand real-data evaluation across multiple sites, seasons, missing-data patterns, and database-native baselines
- [ ] Package namespace migration from the legacy `semtrace` import

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please include reproducible tests and benchmark methodology with performance claims.

## License

MIT
