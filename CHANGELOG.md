# Changelog

## Unreleased

- Added experimental greedy `iter_encode_online` with bounded per-segment state, exact sampled-point validation, explicit shared-boundary mask ownership, and pending-state errors. The segment cap bounds per-sample comparison work without imposing a lifetime stream limit; the output is not STC1/journal-compatible and is not production-ready.

- Added ADR 0003, a design-only v2 interoperability crosswalk for OPC UA source/server timestamps and 10-picosecond adjustments, Sparkplug metric/transport timestamps plus Quality/sequence semantics, and UCUM special/arbitrary-unit rules. No v2 schema or wire format is approved.

- Made SSJ1 lock-file first creation race-safe: missing files are created exclusively and initialization writes byte zero without append mode. Added an eight-iteration simultaneous two-process regression test.

- Added advisory cross-process writer exclusion for local SSJ1 journals using a persistent sibling lock file (`flock` on POSIX, one-byte `msvcrt` lock on Windows). Separate cooperating writers for the same resolved path are rejected; this is not a distributed lock.

- Added an experimental SSJ1 local append-only chunk journal with sequenced STC1 frames, CRC-32 validation, explicit incomplete-tail detection, opt-in trailing-partial repair, per-instance thread safety, and persistent advisory writer exclusion for cooperating local processes. This is not a production or distributed durability guarantee.

- Added sample-level and contiguous-event fidelity metrics to the USGS benchmark, comparing exact registered masks with the same predicates re-applied to reconstructed numeric values. The matching algorithm is exhaustively tested against an independent dynamic-programming oracle for every pair of Boolean masks up to six samples (5,461 pairs). This distinguishes exact registered-mask preservation from downstream detection on the approximate waveform; no v1 API or binary-format change.

- Added experimental pull-based `iter_encode_chunks` with sample-count chunk limits and explicit input/source/encoding failure objects that retain pending samples; this is not a durable timestamp-aware streaming agent.

- Reduced routine PR CI runner fan-out to two Ubuntu/Python test lanes while preserving the full cross-platform matrix and benchmark on scheduled/manual runs.

- Updated pilot and commercialization documentation for the public MIT repository and the current experimental chunk iterator; v1 limitations and non-production status remain explicit.

- Added a fixed 151-byte STC1 v1 golden vector, an independent test-side layout reader, and adversarial float tests for subnormals, signed zero, threshold adjacency, and extreme magnitudes. The format document records existing reference behavior; it is not a finalized interoperability standard.

- Aligned predicate-threshold input coercion with sample normalization and hardened the numeric error-bound check with an exact-ratio tie-break for ambiguous binary64 tolerance equality.

- Added a reproducible USGS same-series benchmark comparison between SampleSieve v1 and a separate fixed-deviation previous-Snapshot historian reference, using common timestamp/value framing, zlib byte counts, maximum-error verification, and recorded limitations. No vendor-equivalence or production-performance claim.

- Added a bounded, independently written previous-Snapshot archive reference for the PI/FactoryTalk-style fixed-deviation mode, with exact-rational maximum-error verification, timestamp-precision handling, and cross-platform regression/property tests. Research oracle only; no proprietary clone or production codec claim.

- Expanded SDT research to distinguish Bristol's 1987 patent endpoint variants, later 1995/2019 descriptions, and Rockwell FactoryTalk/PI's deployed Snapshot previous-value archival behavior with CompDev/CompMin/CompMax and Step/bypass semantics. Research only; no new SDT implementation or compatibility claim.

- Restored the complete standard MIT license text; GitHub now correctly identifies the repository as MIT-licensed.

- Added a reproducible USGS Water Data OGC API downloader with pagination, raw GeoJSON preservation, SHA-256 provenance manifest, bounded-memory CSV export, redirect-host validation, unit tests, and a manual GitHub Actions acquisition workflow. Acquired and reported the first 577-observation USGS real-data benchmark; results remain limited to one public hydrology series.
- Added isolated-process peak RSS measurements for Gorilla, Chimp, Chimp128, and SampleSieve, repeated per codec and reported as median/maximum alongside SampleSieve tracemalloc.
- Expanded CI to Python 3.11–3.15 on Ubuntu, macOS, and Windows; added CodeQL security-extended analysis, weekly Dependabot updates, and pip-audit.
- Pinned GitHub Actions dependencies to immutable commit SHAs and upgraded artifact uploads to the current Node 24-compatible action.
- Added pinned zizmor workflow auditing, disabled persisted checkout credentials in test/CodeQL/USGS workflows, and applied a seven-day cooldown to routine Dependabot version updates (security updates remain immediate).
- Fixed binary serialization to write predicate masks in metadata order, preserving named-mask identity for valid streams with reordered in-memory mask tuples.
- Hardened USGS benchmark validation: enforce one non-empty time series, safe raw-page paths, timezone-aware UTC coverage, and exact CSV projection from checksum-verified raw GeoJSON pages.
- Hardened the independent greedy-chord reference: malformed anchors and numeric overflow now produce controlled validation errors; decoder and verifier enforce the 512-sample bound; maximum work is capped at the derived 130,305 comparisons (quadratic worst-case). This remains a small-fixture reference, not canonical Swinging Door Trending.
- Raised the minimum supported Python version to 3.11 because Python 3.10 reached end of life in October 2026.
- Rejected boolean sample values in encoding and verification; added regression tests.
- Added an evidence-gated technical roadmap and commercialization plan focused on industrial/IoT edge telemetry, paid pilots, integrations, and enterprise support.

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
- Recorded synthetic and first single-site USGS real-data comparisons with explicit limitations; multi-site/industrial validation and additional independent codec baselines remain open.
- Tightened numeric error-bound verification and benchmark checks to use the exact requested tolerance.
- Normalized numeric conversion failures to clear validation errors and hardened validation of manually constructed streams against malformed fields, invalid bounds, anchor values, and predicate names that cannot be encoded as UTF-8.

## 0.2.0
- Added deterministic binary serialization and parsing.
- Added exact bit-packed predicate masks and CRC-32 corruption detection.
- Added stream validation, expanded tests, a format specification, and reproducible synthetic benchmarks.

## 0.1.0
- Initial bounded-error numeric trace and exact predicate-mask prototype.
