# ADR 0004: Experimental bounded-state online polyline prototype

**Status:** accepted as an experimental reference implementation for further evaluation; not approved for production use or as a stable wire format.  
**Date:** 2026-12-19  
**Related:** STC1 v1, `iter_encode_chunks`, [streaming profile](../STREAMING_CHUNKED_PROFILE.md)

## Context

The existing `iter_encode_chunks` helper is pull-based and bounds the sample buffer per chunk, but each chunk is still passed to the finite-batch STC1 encoder. The batch encoder chooses anchors by recursively splitting the largest observed deviation and requires the entire chunk before producing output.

A separate online algorithm is useful to test whether a bounded-state edge path can preserve the sampled-point error guarantee without buffering the full time series. It must not silently change STC1 or claim compatibility with a historian algorithm.

## Decision

Add a separate experimental greedy algorithm, `iter_encode_online`, which emits `OnlineSegment` objects. Each segment retains only its first and last numeric values, its global sample-index range, the registered predicates and their nonduplicated mask bits, and the configured error tolerance. It has no stable serialization and is not accepted by `ChunkJournal`.

For a current pending segment whose first value is a, propose a new endpoint b at the next sample. For each previously buffered interior sample x_i at local index i and candidate endpoint index m, compute:

`estimate_i = a * (1 - i/m) + b * (i/m)`

using the same binary64 expression as the existing v1 interpolation routine. Compare the measured absolute error using the exact-ratio tie-break helper already used by v1. Accept b only if every interior sample is within tolerance. If any sample fails, emit the previously accepted segment and start the next segment at the previous segment's final sample plus b. Also emit when the configured segment sample cap is reached or input ends.

The prototype defaults to a 64-sample segment cap and permits a configurable cap up to 4,096 samples. Candidate checks scan the pending segment, giving O(N × max_samples) worst-case work and at most 4,095 geometric comparisons for one incoming sample. There is no cumulative comparison ceiling, so a long-lived source is not stopped merely because it has processed many samples. This is a deliberately simple correctness-first algorithm, not an anchor-minimizing algorithm.

## Correctness invariant and verification

A segment may be extended only after all previously buffered interior samples have been checked against the proposed endpoint using the exact floating-point interpolation expression that the segment decoder uses. When the segment is emitted, its endpoints are exact stored input values. Thus each emitted segment carries the sampled-point error invariant by construction, subject to the checked binary64 operations and current verifier implementation.

`verify_online_segment` independently replays the segment decoder on the caller-supplied original values, verifies the configured maximum absolute error at every original sample index, verifies both stored endpoints, and checks every mask bit against its registered predicate.

Adjacent numeric segments share one boundary sample. The first segment owns mask bits from its first sample through its last. Later segments omit the shared left boundary from their masks, and `mask_start_index` records the first global index they own. This avoids emitting duplicate predicate truth values while keeping numeric continuity.

This is an executable invariant and regression-tested design. It is not yet a mathematical proof reviewed by an independent implementer. The new tests cover segmentation, one-sample lookahead, exact mask coverage, pending-state errors, resource ceilings, and deterministic randomized sequences. Adversarial floating-point differential testing and an independent review remain required.

## Resource and operational behavior

- Retained algorithm state is limited to the current segment (up to `max_samples`) plus one candidate sample, its predicate bits, and small metadata. The upstream iterator and the caller may retain additional memory; no process-wide RSS bound is claimed.
- A segment flushes when a candidate violates tolerance, the sample-count cap is reached, or input ends. There is no wall-clock flush timer.
- Candidate validation can be O(max_samples) for each input value. Since `max_samples` is capped at 4,096, this bounds geometric work per input sample; total work grows with stream length and there is no fixed lifetime input ceiling.
- The iterator fixes predicates and tolerance at creation and accepts finite binary64 numeric samples only.
- Invalid values and source failures preserve pending samples and mask bits in explicit exceptions, but the prototype does not automatically retry or persist them.

## Consequences and non-goals

Positive: a consumer can process a long finite or live source incrementally without retaining the entire history; it can verify each emitted segment before deciding whether to persist it; the existing finite-batch encoder and STC1 bytes remain unchanged.

Tradeoffs: greedy segmentation may use more anchors than the batch encoder; there is computational scanning overhead; segment output has no standard binary format; masks use explicit boundary ownership metadata.

This ADR does not approve timestamp semantics, irregular sampling, missing/gap records, multi-channel identity, quality/unit/type preservation, asynchronous backpressure, network sinks, durable acknowledgements, idempotent retry/replay, raw-source fallback, restart recovery, performance/ROI claims, or a production edge agent. It must not be described as a historian replacement or used in safety/control paths.

## Exit criteria before production consideration

1. Independent review of the proof argument and implementation.
2. Property/differential tests over adversarial binary64 values, extreme ranges, subnormals, signed zero, tolerance boundaries, and randomized long sequences.
3. Benchmarks against the finite-batch encoder and appropriate lossless/deadband baselines, including anchor count, encode CPU, max work, peak RSS, and p50/p95/p99 time-to-segment.
4. Evaluation on multiple real datasets including irregular cadence and missing-data behavior once timestamp semantics exist.
5. A separately specified segment wire format and explicit source timestamp, channel, unit, quality, sequence, and raw-fallback rules before any operational integration.
6. Backpressure, sink acknowledgement, retry/idempotency, crash recovery, and sustained-load fault tests for one selected integration.
