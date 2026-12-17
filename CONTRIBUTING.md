# Contributing

SampleSieve is an experimental reference implementation. Contributions should prioritize correctness, explicit guarantees, and reproducibility over headline compression ratios.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python benchmarks/bench.py
```

## Pull requests

- Add tests for every behavior change, including malformed-input cases for parser changes.
- Preserve exact registered predicate truth values.
- Do not weaken numeric error-bound verification.
- Include deterministic benchmark inputs and report both wins and regressions.
- Compare against relevant established codecs before making comparative performance claims.
- Document format changes and compatibility implications.
- Never include private, sensitive, or proprietary telemetry in tests or examples.

The current implementation is an in-memory Python reference codec. Streaming, entropy coding, stateful predicates, and interoperability guarantees are not implemented.
