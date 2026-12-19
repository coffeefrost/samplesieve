# SSJ1 local chunk journal

**Status:** experimental local persistence helper. SSJ1 is not a network protocol, replicated log, historian format, or production durability certification.

## Frame layout

A journal is a concatenation of independently framed records. All fields are big-endian.

| Field | Size | Meaning |
|---|---:|---|
| magic | 4 bytes | ASCII SSJ1 |
| sequence | 8 bytes | Contiguous unsigned sequence starting at zero |
| payload length | 4 bytes | Number of bytes in the STC1 payload |
| payload | variable | Complete serialized STC1 stream |
| checksum | 4 bytes | CRC-32/IEEE over header plus payload |

The parser validates frame magic, contiguous sequence numbers, payload-size limits, frame checksum, and the embedded STC1 payload before yielding a record. Writer ownership is protected separately by a persistent sibling lock file. Read-only scans do not acquire that lock; a scan concurrent with an append can observe an incomplete final frame, which is reported rather than hidden. The default payload limit is 64 MiB, matching the existing STC1 container ceiling.

## Append and recovery behavior

- ChunkJournal.append(stream) serializes one complete STC1 payload, writes one frame, flushes it, and calls fsync before returning a JournalRecord.
- Sequence numbers are assigned by the journal and begin at zero. On reopen, the writer scans and validates every complete prior frame before selecting the next sequence.
- A short final header, payload, or checksum raises IncompleteJournalError with the last valid byte offset and exact truncated component.
- Opening a writer with an incomplete tail fails by default. The caller must explicitly set repair_trailing_partial=True to truncate only that incomplete final frame to the last validated boundary.
- Checksum mismatch, invalid magic, sequence gaps, over-limit payloads, and malformed STC1 payloads are corruption errors. The repair flag never suppresses or truncates complete corruption.
- If a write or fsync fails, JournalWriteError includes the sequence and pending payload. The writer instance becomes unusable; reopen and scan the file before deciding whether to retry.

## Operational limits

- Local file only. One writer instance serializes concurrent calls from multiple threads. A persistent sibling `.lock` file uses a non-blocking OS advisory lock (`flock` on POSIX; one-byte `msvcrt` locking on Windows) to exclude a second cooperating `ChunkJournal` writer process. A `JournalLockError` is raised if another writer owns the path. The lock file is created exclusively when absent and initialized at byte zero without append mode, so simultaneous first-open attempts cannot grow it by appending duplicate bytes. The lock file is deliberately not deleted on close; deleting it while a process may hold it can split locks across different file objects. Do not delete it while writers may be active.
- The helper fsyncs file contents for each successful append. It does not claim transactional directory-entry durability for a newly created file, replication, remote storage, encryption, authenticated integrity, or power-loss guarantees beyond the host filesystem's fsync contract.
- CRC-32 detects accidental corruption; it is not cryptographic authentication.
- The journal stores only the existing STC1 data model. It does not add timestamps, channel/source IDs, units, quality flags, raw fallback, or cross-chunk interpolation.
- This is a persistence primitive, not a production-ready ingestion agent. It does not independently bound the caller's source, queue, or total process RSS.

Use one cooperating writer process per resolved journal path and keep the source data until the append has returned successfully. On JournalWriteError, do not assume the frame was absent or present; reopen and scan the file before retrying to avoid duplicate records.
