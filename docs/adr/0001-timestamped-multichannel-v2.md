# ADR 0001: timestamped multi-channel data model (v2)

- **Status:** Proposed; schema review required before implementation
- **Date:** 2026-12-17
- **Scope:** logical data model and invariants only; this ADR does not define a binary wire format
- **Compatibility:** v1 remains unchanged and sample-index based

## Context

The v1 stream represents one numeric sequence indexed by sample position. It does not encode timestamps, irregular sampling, channel identity, event time versus receive time, or source quality metadata. Adding those concepts directly to v1 would make old readers misinterpret new data.

The v2 design must support telemetry without silently inventing time semantics, losing source precision, or interpolating across outages. It must also retain the existing separation between bounded numeric approximation and exact registered predicate masks.

## Proposed logical model

A v2 record is a bounded batch for one source/device and one or more named channels. Each sample has:

- **event_time:** signed 64-bit integer timestamp, with an explicit time unit and UTC epoch definition;
- **receive_time:** optional signed 64-bit timestamp for ingestion/arrival time, distinct from event time;
- **sequence:** optional source sequence number for deterministic ordering and duplicate diagnosis;
- **channel values:** typed values with explicit channel identifier, unit, and quality/status metadata;
- **provenance:** source identifier and schema/version identifiers.

The interchange model uses UTC instants. Original timezone/source-clock metadata may be retained as provenance, but timezone offsets do not change the instant represented by event_time.

## Invariants requiring implementation tests

1. Event time and receive time are never conflated.
2. Timestamp unit and epoch are mandatory; no implicit seconds-versus-milliseconds inference.
3. Duplicate, decreasing, out-of-order, and late timestamps have explicit policies. The initial strict batch profile should reject decreasing event times; duplicate policy remains a caller-selected policy and must not silently deduplicate.
4. Missing values and outages are represented explicitly. No interpolation crosses an unknown gap by default.
5. Irregular intervals are first-class. Time-aware interpolation uses elapsed time, not sample index.
6. Numeric source type and precision are retained where binary64 conversion would be lossy; otherwise an explicit conversion and error policy is recorded.
7. Absolute error is expressed in the channel's declared unit. Per-channel error policies are required for heterogeneous units.
8. NaN, infinities, signed zero, null, and quality flags have canonical semantics.
9. Predicate definitions have canonical serialization and a version/hash. Exact masks refer to the exact ordered sample sequence and predicate version.
10. Segment boundaries, flush behavior, maximum batch size, and crash recovery are deterministic.
11. A decoder rejects unknown mandatory features and never silently drops unsupported metadata.
12. V1 parsing and serialization remain byte-for-byte compatible.

## Deliberately unresolved decisions

A standards crosswalk identifying additional source-time, transport-time, sub-nanosecond precision, quality-code, unit, and sequence semantics is recorded in [ADR 0003](0003-v2-standards-crosswalk.md). It is a review input, not an approved schema extension.

These require evidence or a separate decision record before implementation:

- Timestamp representation for leap seconds and clock uncertainty.
- Whether the first profile must preserve OPC UA's 10-picosecond source/server timestamp adjustment or may use a coarser value with explicit raw preservation.
- Whether source event time may be absent in a raw-only record, and how that differs from transport and receive time.
- Whether the first v2 profile permits only integer and IEEE-754 channels or includes decimal/fixed-point types.
- Canonical representation for nulls and quality flags.
- Whether a batch can contain multiple independent clocks, and whether source publication/transport time must be separate from first trusted gateway receive time.
- Duplicate timestamp policies for each channel.
- Whether predicates operate on raw values, normalized values, or both.
- How protocol-scoped source sequences, session epochs, and rollover semantics are represented without implying global order.
- Whether masks are stored per channel or per batch with explicit channel scope.
- Compression framing, checksums, authentication, and canonical byte order.
- Whether the v2 container is columnar, row-oriented, or hybrid.

## Rejected shortcuts

- Do not infer timestamp units from magnitude.
- Do not assume uniform sampling.
- Do not convert every numeric source type to binary64 without an explicit precision-loss analysis.
- Do not silently sort, deduplicate, fill gaps, or interpolate missing samples.
- Do not change the v1 format or package API in place.
- Do not select a wire format before comparing storage overhead, random access, streaming memory, and implementation complexity.

## Required evidence before implementation

- A machine-readable schema and canonicalization test vectors.
- Round-trip tests covering irregular intervals, duplicates, out-of-order records, gaps, nulls, quality flags, precision edge cases, and multi-channel alignment.
- Independent parser/serializer implementation or cross-language conformance vectors.
- Resource limits for batch size, channels, metadata, masks, and decoder allocation.
- Benchmarks that include timestamps, metadata, masks, indexes, framing, and transport overhead.
- A migration and compatibility plan proving v1 remains readable and unchanged.

## Consequences

This proposal gives v2 explicit time and channel semantics while preventing premature commitment to a binary layout. The current v1 codec remains the only implemented format. No v2 implementation or production-readiness claim follows from this ADR.
