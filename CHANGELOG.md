# Changelog

## Unreleased

- Added pinned Chimp and Chimp128 lossless baselines to the synthetic benchmark, with exact round-trip checks and explicit implementation-conformance caveats.

- Reject invalid UTF-8 predicate names in manually constructed encoded streams.
- Validate manually constructed streams before dictionary export.
- Rebranded the project as SampleSieve and clarified its core promise: error-bounded numeric approximation with exact registered event masks.
- Added the `samplesieve-demo` CLI entry point while retaining `semtrace-demo` as a compatibility alias.
- Retained the `semtrace` distribution and import names for 0.2.x compatibility pending package-index name verification and a separately tested migration.
- Added a deterministic encoder comparison-work ceiling and regression coverage.
- Hardened predicate metadata parsing against duplicate keys, noncanonical entries, boolean thresholds, and excessively nested JSON.
- Added an optional pinned Gorilla benchmark, synthetic signal-shape coverage, two warmups and five-trial median timings, allocation measurement, and CI benchmark artifacts.
- Added an optional Atheris parser fuzz target and a 10,000-iteration CI smoke run; a sustained fuzz campaign and independent security audit remain open.
- Hardened parser input sizing by checking memoryview byte length before copying and added regression tests for oversized views and invalid input types.
- Recorded the first CI synthetic comparison with explicit limitations; real-world data and additional codec baselines remain open.
- Tightened numeric error-bound verification and benchmark checks to use the exact requested tolerance.
- Normalized numeric conversion failures to clear validation errors and hardened validation of manually constructed streams against malformed fields, invalid bounds, anchor values, and predicate names that cannot be encoded as UTF-8.

## 0.2.0
- Added deterministic binary serialization and parsing.
- Added exact bit-packed predicate masks and CRC-32 corruption detection.
- Added stream validation, expanded tests, a format specification, and reproducible synthetic benchmarks.

## 0.1.0
- Initial bounded-error numeric trace and exact predicate-mask prototype.
