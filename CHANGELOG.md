# Changelog

## Unreleased
- Rebranded the project as SampleSieve and clarified its core promise: error-bounded numeric approximation with exact registered event masks.
- Added the `samplesieve-demo` CLI entry point while retaining `semtrace-demo` as a compatibility alias.
- Retained the `semtrace` distribution and import names for 0.2.x compatibility pending package-index name verification and a separately tested migration.
- Added a deterministic encoder comparison-work ceiling and regression coverage.
- Hardened predicate metadata parsing against duplicate keys, noncanonical entries, boolean thresholds, and excessively nested JSON.
- Added an optional pinned Gorilla benchmark, synthetic signal-shape coverage, encode/decode timing, allocation measurement, and CI benchmark artifacts.
- Recorded the first CI synthetic comparison with explicit limitations; real-world data and additional codec baselines remain open.

## 0.2.0
- Added deterministic binary serialization and parsing.
- Added exact bit-packed predicate masks and CRC-32 corruption detection.
- Added stream validation, expanded tests, a format specification, and reproducible synthetic benchmarks.

## 0.1.0
- Initial bounded-error numeric trace and exact predicate-mask prototype.
