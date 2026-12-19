# Chunked streaming profile — research proposal

**Status:** design proposal only; not implemented, benchmarked, or approved as a wire format.  
**Scope:** a conservative path from the current finite-batch STC1 reference codec toward bounded-memory edge processing.

## 1. Decision under investigation

Do not rewrite the current subdivision encoder as an online algorithm yet. First evaluate a chunked adapter that buffers a bounded number of normalized binary64 samples, calls the existing finite-batch encoder, verifies the result, emits one independently recoverable chunk, and releases the buffer.

This reuses the current numeric and predicate invariants without claiming that the existing encoder is itself streaming. It is a candidate architecture, not a production design.

## 2. Guarantees that can be retained

For each successfully encoded chunk:

- Every input sample in that chunk is represented at its original chunk-local sample index.
- The reconstructed numeric value at every sample is within the configured absolute tolerance, subject to the exact binary64 boundary check in the corrected encoder.
- Every predicate registered for that chunk has an exact Boolean result for every sample in that chunk.
- A chunk is emitted only after encoding, serialization, and verification all succeed.
- No interpolation is performed across chunk boundaries. Each chunk is independently decodable.

These are per-chunk, sampled-point guarantees. They do not imply anything about unknown behavior between samples, and they do not guarantee that the joined piecewise-linear curve is continuous in slope at a chunk boundary.

## 3. Explicit limitations

The current STC1 payload is sample-index based. A chunked wrapper around it does not add:

- timestamps, timestamp units, source/device/channel identity, or irregular-cadence semantics;
- duplicate, late, out-of-order, missing, or clock-adjustment handling;
- quality flags, units, source numeric-type preservation, or stateful predicates;
- cross-chunk interpolation or a global anchor-minimality guarantee;
- a finalized container/envelope format, network protocol, or durable journal.

Those require a separately reviewed v2 logical and wire-format design. Do not change STC1 bytes or reinterpret existing fields to carry this information.

## 4. Proposed lifecycle

1. **Open an epoch.** Fix the channel identity, normalized numeric representation, tolerance, and immutable predicate definitions for the epoch. A predicate/configuration change closes the current epoch and opens a new one.
2. **Accept samples.** Append each validated finite binary64 sample to the active buffer. Reject invalid records explicitly; never silently skip them.
3. **Trigger flush.** Flush when the sample cap is reached, an explicit flush is requested, the epoch closes, or a configured latency deadline is reached.
4. **Encode atomically.** Encode the complete buffered window with the existing batch encoder. Do not publish a partial STC1 payload.
5. **Verify before commit.** Verify numeric bound, exact predicate masks, anchors, and serialized round-trip. If any check fails, do not label the chunk as successfully encoded.
6. **Commit one complete frame.** The eventual outer framing layer must identify epoch and chunk sequence, payload kind, lengths, and integrity check. Its exact schema is not specified here.
7. **Release memory.** Release chunk buffers only after the sink confirms durable acceptance, or after an explicit retry/retention policy takes ownership.
8. **Recover.** On restart, recover only fully committed frames. A partially written frame must be detectable and ignored or replayed idempotently; it must never be mistaken for a valid chunk.

## 5. Resource and backpressure rules

The implementation must enforce independent hard limits for:

- samples per chunk;
- registered predicate count and total predicate-mask cells;
- estimated in-memory bytes and serialized frame bytes;
- pending output queue depth / bytes;
- maximum encode work and maximum flush duration.

The existing codec's one-million-sample ceiling is a defensive parser/encoder ceiling, not a suitable default streaming buffer size. Select a much smaller initial cap only after measuring peak RSS on supported platforms. Python object overhead means a packed-mask size estimate alone is not a memory bound.

Backpressure must be explicit. When the output sink is slower than ingestion, the adapter must either pause/reject upstream input, retain a bounded number of complete frames, or fail closed. It must not grow an unbounded queue or silently discard records. Cancellation and shutdown must flush or explicitly report the uncommitted sample range.

## 6. Failure and raw fallback policy

The adapter must distinguish at least:

- invalid input;
- configured resource limit reached;
- encoder work budget exhausted;
- serialization or verification failure;
- sink unavailable / partial write;
- process interruption during commit.

A future raw fallback may preserve normalized binary64 samples when encoding fails or is larger than the agreed threshold. However, raw fallback is not currently implemented, and binary64 fallback would not preserve higher-precision source types that were converted before reaching this codec. Until a separately specified raw frame exists, the safe behavior is to return an explicit failure with the affected sequence range and retain or reject the data according to the caller's durable-ingestion contract. Never claim lossless fallback that has not been implemented.

## 7. Chunk-boundary semantics

A chunk boundary is a semantic reset for the current proposal:

- the final sample of chunk N and first sample of chunk N+1 are distinct consecutive observations unless an upstream protocol explicitly identifies a duplicate;
- no segment is interpolated across the boundary;
- each chunk carries its own tolerance and predicate-definition identity;
- a predicate change requires a new epoch or an explicit versioned predicate-set transition;
- downstream consumers concatenate sample records by sequence, not by connecting anchor segments across frames.

This deliberately trades some compression efficiency and curve smoothness for simpler independent verification, bounded buffering, and restart isolation. Benchmark that trade-off; do not assume it is commercially worthwhile.

## 8. Validation plan before implementation

1. **Reference model:** implement a simple test-only chunk splitter that feeds each finite chunk to the current encoder. Compare concatenated decoded sample values and masks with the batch reference.
2. **Boundary corpus:** test empty input, one sample, exact-cap and cap-plus-one inputs, spikes on both sides of boundaries, tolerance zero, extreme finite values, subnormals, signed zero, predicate threshold equality, and predicate-set changes.
3. **Fault injection:** interrupt before encode, during serialization, during partial sink write, after durable commit but before acknowledgement, and during restart/replay.
4. **Backpressure:** use a deliberately slow sink and prove queue and buffer limits remain bounded while every accepted record is either committed or explicitly reported as uncommitted.
5. **Resource measurement:** report peak RSS, Python allocation peak, throughput, and p50/p95/p99 flush latency across realistic chunk sizes and predicate counts.
6. **Differential checks:** compare every chunk against the current batch encoder and independent exact-rational checks for numeric boundary cases.
7. **Independent review:** review frame framing, atomicity, replay/idempotency, and error semantics before any interoperability or production claim.

## 9. Open decisions

- What is the first real integration boundary, and does it provide backpressure or durable acknowledgements?
- Is the input already normalized to binary64, or must the adapter preserve original source types?
- What maximum flush latency is acceptable to a design partner?
- What is the sink's atomic-write and idempotency contract?
- Should a full chunk be emitted immediately, or should a time-based flush also be supported?
- What raw fallback representation is required to preserve the customer's actual source semantics?
- Does the customer prefer a single channel per epoch, or is a multi-channel envelope required before the first pilot?

## 10. Exit criteria

Do not call this a streaming feature until an implementation demonstrates bounded RSS under sustained load, explicit backpressure, restart-safe complete-frame recovery, no silent record loss, and the same per-chunk numeric/mask guarantees as the batch reference. Do not call it production-ready or safety-suitable without independent review and the other gates in issue #3.
