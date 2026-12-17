# SemTrace

[![Tests](https://github.com/coffeefrost/new/actions/workflows/tests.yml/badge.svg)](https://github.com/coffeefrost/new/actions/workflows/tests.yml)

**Approximate the waveform. Preserve the decisions.**

SemTrace is an experimental codec for sampled numeric streams. It keeps two representations separate:

1. A piecewise-linear numeric trace reconstructed from selected anchors, with a verified maximum absolute error bound.
2. Exact, bit-packed Boolean masks for explicitly registered predicates (for example, `temperature >= 85`).

A short critical spike can disappear from the approximate waveform without disappearing from its registered alarm history. This is not lossless signal compression: original numeric samples between anchors are intentionally discarded.

## Install and run

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
semtrace-demo
```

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

## What is guaranteed

- Numeric reconstruction is piecewise linear between retained anchors.
- The encoder recursively subdivides segments until sampled interpolation error is within the requested absolute tolerance.
- Registered predicate masks preserve the exact sample-by-sample Boolean result from the original values.
- Serialization is deterministic and validated with a CRC-32 checksum.

See [DESIGN.md](DESIGN.md) for the mathematical invariants, correctness argument, complexity bounds, and research questions.

## Limitations

- Unregistered predicates cannot be recovered exactly.
- This is not lossless numeric compression.
- The prototype is in-memory, not a bounded-memory streaming codec.
- The reference implementation caps streams at 1,000,000 samples, 256 predicates, 1,024 characters per predicate name, 1 MiB of predicate metadata, and 64 MiB per serialized container.
- No entropy coding is implemented.
- High-entropy/noisy inputs can become larger than raw storage.
- CRC-32 detects accidental corruption; it is not cryptographic authentication.
- The binary format is a reference implementation, not a finalized interoperability standard.

## Preliminary synthetic benchmark

Run `python benchmarks/bench.py` after installing the package. The benchmark uses deterministic synthetic signals (4,096 float64 samples) and reports raw, zlib, SemTrace, and zlib(SemTrace) sizes, encoding time, and error-bound verification.

One local run (Python 3.13) produced:

| Dataset | Anchors | Raw float64 | zlib(raw) | SemTrace | zlib(SemTrace) |
|---|---:|---:|---:|---:|---:|
| Smooth | 109 | 32,768 B | 29,911 B | 2,337 B | 1,222 B |
| Smooth + 3 spikes | 118 | 32,768 B | 29,911 B | 2,481 B | 1,306 B |
| Random noise | 3,885 | 32,768 B | 31,505 B | 62,753 B | 41,070 B |

These are illustrative synthetic measurements, not general performance claims. They show both the intended case (geometrically simple signals under a chosen tolerance) and an important failure mode (high-entropy signals). The benchmark is included so users can reproduce and challenge the result. No comparison against Gorilla, Chimp, Swing, or other specialized codecs has yet been completed.

## Rare-event example

The shortest way to see the design is the [rare-event example](examples/rare_event.py): a one-sample spike can be absent from the approximate waveform while its pre-registered alarm bit remains exact. Run it after installation with:

```bash
python examples/rare_event.py
```

See [SECURITY.md](SECURITY.md) for the parser threat model and responsible reporting guidance.

## Prior art and research status

The broad problem area is established: lossy compression can affect downstream event detection, and semantic compression of numeric data has prior implementations. SemTrace does not claim absolute first-ever novelty, patentability, or freedom to operate. Its narrower engineering hypothesis is a separately addressable exact truth-mask channel paired with an error-bounded geometric reconstruction. Whether that combination is distinct or useful remains unproven.

Starting points:
- [MILTON: quantifying the impact of lossy transformations on event detection](https://dbis.ipd.kit.edu/english/722_2411.php)
- [Evaluation of lossy compression and change-detection combinations](https://www.sciencedirect.com/science/article/pii/S0306437916300266)
- [Sempress Core: semantic compression for numeric tabular data](https://github.com/jalyper/sempress-core)
- [Progressive Bounded Error Piecewise Linear Approximation / Swing-RR](https://pmc.ncbi.nlm.nih.gov/articles/PMC11722988/) — directly relevant to SemTrace's piecewise-linear bounded-error numeric channel.
- [Gorilla: A Fast, Scalable, In-Memory Time Series Database](https://www.vldb.org/pvldb/vol8/p1816-teller.pdf)
- [Chimp: Efficient Lossless Floating Point Compression](https://www.vldb.org/pvldb/vol15/p3058-li.pdf)

## Roadmap

- [x] Piecewise-linear bounded-error numeric reconstruction
- [x] Exact registered predicate masks
- [x] Bit-packed masks and checksummed binary container
- [x] Deterministic serialization round-trip and corruption tests
- [x] Reproducible synthetic benchmark against raw float64 and zlib
- [ ] Bounded-memory streaming encoder
- [ ] Stateful predicates (hysteresis, dwell time, rate-of-change)
- [ ] Benchmarks against established event-preserving and time-series codecs
- [ ] Property-based fuzzing and independent format review
- [ ] Real-world telemetry datasets and independent replication

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please include reproducible tests and benchmark methodology with performance claims.

## License

MIT
