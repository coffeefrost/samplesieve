# Contributing

SampleSieve is an experimental reference implementation. The supported Python range is 3.11–3.14; Python 3.10 is end-of-life. Contributions should prioritize correctness, explicit guarantees, and reproducibility over headline compression ratios.

## Development

```bash
python -m pip install -e ".[dev,benchmark]"
python -m pytest -q
python benchmarks/bench.py --repeats 5
```

## Pull requests

- Add tests for every behavior change, including malformed-input cases for parser changes.
- Preserve exact registered predicate truth values.
- Do not weaken numeric error-bound verification.
- Include deterministic benchmark inputs and report both wins and regressions.
- Keep benchmark results reproducible; use isolated-process RSS measurements and record the exact runtime/dependency versions.
- Never claim real-data results until the USGS acquisition manifest, raw checksums, qualifiers, and preprocessing have been reviewed.
- Compare against relevant established codecs before making comparative performance claims.
- Document format changes and compatibility implications.
- Never include private, sensitive, or proprietary telemetry in tests or examples.

The current implementation is an in-memory Python reference codec. Streaming, entropy coding, stateful predicates, and interoperability guarantees are not implemented.
