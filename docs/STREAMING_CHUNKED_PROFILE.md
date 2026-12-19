# Chunked processing and local journal profile

**Status:** experimental v1 building blocks are implemented. This is not a production streaming agent, approved historian format, or safety case.

## 1. What exists today

Two independent public APIs now compose:

- `iter_encode_chunks(values, predicates, tolerance, max_samples=1024)` is a pull-based adapter that buffers at most the configured number of samples, then calls the existing finite-batch STC1 encoder for that chunk. It validates samples immediately and retains pending samples in explicit input/source/encoding exceptions.
- `ChunkJournal(path)` is a local append-only file that stores complete STC1 payloads as SSJ1 frames with a contiguous sequence number, payload length, CRC-32/IEEE checksum, and fsync per successful append.

A synchronous caller can connect them by requesting one encoded chunk, appending it, and only then asking the iterator for the next chunk. That gives simple caller-driven pacing. It is not a general asynchronous queue or upstream flow-control protocol.

## 2. Guarantees within each chunk

For each successfully encoded chunk:

- The chunk contains no more than the configured number of input samples.
- The existing v1 sampled-point numeric error bound is retained.
- Every registered stateless predicate mask is exact for the samples in that chunk.
- The journal returns a record only after the complete STC1 payload and its SSJ1 frame checksum have been validated.
- The chunk's sample indices are local to that chunk. No interpolation is performed across chunk boundaries.

These guarantees do not cover unknown behavior between samples, unregistered predicates, continuity of the reconstructed curve's slope at a chunk boundary, or events re-detected by thresholding the approximate waveform.

## 3. Experimental bounded-state online encoder

The separate `iter_encode_online(values, predicates, tolerance, max_samples=64)` prototype is a greedy, sample-index-based reference algorithm. It is **not** the STC1 encoder and its `OnlineSegment` output has no stable binary representation and cannot be appended to `ChunkJournal`.

The algorithm keeps the current segment's normalized samples and registered predicate bits. For each proposed new endpoint, it checks every buffered interior sample against the candidate line using the same binary64 convex-weight interpolation and exact tolerance-boundary comparison used by the v1 verifier. If all points pass, the candidate is accepted. If any point fails, the prior accepted segment is emitted and the previous endpoint becomes the first anchor of the next segment. A segment is also emitted at the configured sample-count cap or end of input.

**Sampled-point invariant:** every emitted multi-sample segment was accepted only after each interior sample was checked against the precise reconstruction expression used by `decode_online_segment`; its first and last observations are stored as exact endpoints. Therefore the implementation can assert the sampled-point error bound independently with `verify_online_segment`. This is an implementation-level invariant supported by regression tests, not an independent formal proof or interoperability standard.

Adjacent segments share one numeric boundary sample so the decoded numeric sequence remains contiguous. Predicate masks do not duplicate that boundary: the first segment owns its first sample, later segments' masks begin one sample after their shared left endpoint, recorded by `mask_start_index`. Consumers must preserve the global `start_index` and mask ownership when collecting segments.

Unlike the batch encoder, this greedy algorithm does not promise the fewest anchors. Its candidate check scans the current segment, so worst-case work is O(N × max_samples), bounded per input sample because `max_samples` is capped at 4,096. The default segment cap is 64 samples. There is no cumulative comparison ceiling, so the iterator is not forced to stop after a fixed lifetime amount of input. A cap-triggered flush is sample-count-based only; it is not a wall-clock latency flush. The iterator uses at most the configured pending segment plus one candidate sample, but does not bound upstream-generator memory, caller-retained segments, or total process RSS.

The prototype uses sample indices, finite binary64 values, fixed predicates/tolerance for one iterator, and contiguous input. It has no timestamps, gap/late/duplicate semantics, asynchronous queue, upstream backpressure, cancellation, journal integration, durable acknowledgements, raw fallback, restart protocol, or production wire format. Input, source, and work-limit exceptions expose the pending segment and un-emitted predicate bits for an explicit recovery decision.

## 4. Chunk and journal boundaries

The v1 chunk adapter is deliberately finite-batch:

1. The caller fixes the predicates and tolerance for an iterator.
2. The iterator normalizes each incoming value to binary64 and rejects invalid values immediately.
3. It fills a sample-count-limited buffer, calls the batch encoder, and yields one independent EncodedStream.
4. The caller may append that stream to a ChunkJournal. A successful append returns only after the frame has been written, flushed, and fsynced.
5. The caller should retain source data until the append returns successfully.

SSJ1 frames are big-endian and contain:

| Field | Size | Meaning |
|---|---:|---|
| magic | 4 bytes | ASCII SSJ1 |
| sequence | 8 bytes | Contiguous unsigned sequence starting at zero |
| payload length | 4 bytes | STC1 payload length |
| payload | variable | Complete serialized STC1 stream |
| checksum | 4 bytes | CRC-32/IEEE over header plus payload |

See [JOURNAL_V1.md](JOURNAL_V1.md) for the exact format and parser/recovery behavior.

## 5. Failure and recovery behavior

- Invalid source values raise `ChunkInputError`, carrying the valid buffered prefix and the rejected value.
- Source iterator failures raise `ChunkSourceError` when samples are pending.
- Batch encoder failures raise `ChunkEncodingError` with the uncommitted normalized samples.
- An incomplete final journal header, payload, or checksum raises `IncompleteJournalError` with the last valid byte offset and truncated component.
- The journal refuses an incomplete tail by default. `repair_trailing_partial=True` explicitly truncates only that final incomplete frame to the last fully validated frame boundary.
- Bad magic, sequence gaps, checksum mismatch, over-limit payloads, and invalid embedded STC1 payloads are corruption errors. The repair flag never truncates complete corruption.
- A write or fsync failure raises `JournalWriteError` and makes that writer instance unusable. Its persistence outcome is uncertain; reopen and scan before deciding whether to retry, to avoid duplicate sequence records.
- Appends made through the same `ChunkJournal` instance are serialized across threads. A persistent sibling lock file uses OS advisory locking to reject a second cooperating writer instance or process for the same resolved path. The lock file is intentionally retained after close. Read-only scans do not acquire the writer lock and may report an incomplete final frame if they race an append.

The journal stores encoded STC1 payloads, not a lossless copy of the original input samples. It is not a raw fallback mechanism.

## 6. Resource limits and operational caveats

- The chunk adapter defaults to 1,024 samples and cannot exceed the codec's existing one-million-sample ceiling. The existing predicate-mask cell budget also applies.
- SSJ1 payloads are capped at 64 MiB by default.
- The iterator bounds its own input-sample buffer by count, not total process RSS. Python object overhead, source-generator internals, decoded masks, and caller-retained results still consume memory.
- The journal is local and single-writer among cooperating processes. The advisory lock is intended for local filesystems; direct external writes or filesystems with unreliable locking semantics remain outside the guarantee. There is no replication, network transport, external sink acknowledgement, or distributed replay protocol.
- Successful append flushes and fsyncs the file. It does not claim directory-entry durability for a newly created file or power-loss guarantees beyond the host filesystem's fsync contract.
- CRC-32 detects accidental corruption; it is not cryptographic authentication.
- No timestamp, channel/source identity, unit, quality flag, irregular-cadence, late/duplicate record, or stateful-predicate semantics are added.

## 7. Work that remains before a production edge agent

- A separately reviewed timestamped, multi-channel, quality-aware v2 data model.
- Independent review and larger correctness testing of the experimental online algorithm; benchmark its anchor-count, CPU, worst-case work, memory, and latency tradeoffs against the batch encoder on representative signal shapes.
- End-to-end bounded queues, upstream pause/reject/backpressure, latency flushes, cancellation, and shutdown semantics.
- Explicit external sink acknowledgement, retry/idempotency, replay, and restart recovery against an actual integration.
- Lossless/raw fallback and original-source-type preservation where required.
- Peak RSS, CPU, throughput, p50/p95/p99 latency, disk-full, kill/restart, and slow-sink measurements under sustained realistic workloads.
- Independent format, parser, numeric, and operational review plus design-partner telemetry validation.

Do not call the current components a production streaming feature, safety-suitable telemetry path, or historian replacement. They are testable experimental primitives for validating the next design decisions.
