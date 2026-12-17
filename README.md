# SemTrace

**Approximate the waveform. Preserve the decisions.**

SemTrace is an experimental Python codec for sampled numeric streams. It stores a piecewise-linear approximation of the numeric signal with a verified maximum absolute error bound, alongside exact bit-packed Boolean masks for predicates registered before encoding.

A short spike may be smoothed out of the approximate waveform while its exact alarm truth value remains preserved in the corresponding mask.

## Install

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
semtrace-demo
```

## Example

```python
from semtrace import Predicate, encode, decode_numeric, query_mask

samples = [65, 66, 67, 92, 67, 66]
stream = encode(samples, [Predicate("overheat", "ge", 85)], tolerance=10)
approximate = decode_numeric(stream)
exact_alarm_history = query_mask(stream, "overheat")
```

## Scope and limitations

- Numeric values between anchors are lossy; the configured absolute error bound is checked.
- Registered predicate masks preserve the exact original Boolean sequence.
- Unregistered predicates cannot be reconstructed exactly.
- The reference implementation is in-memory, not a bounded-memory streaming codec.
- It may be larger than raw storage on noisy/high-entropy signals.
- This is an experimental engineering project, not a claim of first-ever novelty, patentability, or freedom to operate.

See [FORMAT.md](FORMAT.md) for the binary container specification and [benchmarks](benchmarks/bench.py) for reproducible synthetic comparisons. Related work includes event-preserving lossy compression and semantic numeric compression; systematic baseline comparisons and independent prior-art review remain open work.

## License

MIT
