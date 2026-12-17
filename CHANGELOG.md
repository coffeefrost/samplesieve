# Changelog

## Unreleased
- Rebranded the project as SampleSieve and clarified its core promise: error-bounded numeric approximation with exact registered event masks.
- Retained the `semtrace` distribution, import, and CLI names for 0.2.x compatibility; a package namespace migration requires a separately tested release.

## 0.2.0
- Added deterministic binary serialization and parsing.
- Added exact bit-packed predicate masks and CRC-32 corruption detection.
- Added stream validation, expanded tests, a format specification, and reproducible synthetic benchmarks.

## 0.1.0
- Initial bounded-error numeric trace and exact predicate-mask prototype.
