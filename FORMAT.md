# SampleSieve binary container v1

All multi-byte integers and IEEE-754 binary64 values are big-endian. The file is a concatenation of:

| Field | Width | Meaning |
|---|---:|---|
| Magic | 4 bytes | ASCII `STC1` |
| Sample count | 8 bytes | Unsigned sample count N |
| Anchor count | 4 bytes | Unsigned count A |
| Error bound | 8 bytes | Non-negative finite IEEE-754 binary64 absolute error bound |
| Metadata length | 4 bytes | Byte length M of UTF-8 JSON metadata |
| Mask section length | 4 bytes | Byte length B of all packed masks |
| Anchors | 16 × A bytes | Repeated unsigned 64-bit sample index, binary64 sample value |
| Predicate metadata | M bytes | UTF-8 JSON array of {name, op, value} objects |
| Predicate masks | B bytes | One bit-packed truth mask per predicate, in metadata order |
| Checksum | 4 bytes | Unsigned CRC-32 of every preceding byte |

The fixed header is Python struct format `>4sQIdII`. Each anchor uses `>Qd`. The checksum uses `>I`.

## Invariants

- For N = 0, there are no anchors. For N > 0, anchors include index 0 and N - 1; indices are strictly increasing and in range. A one-sample stream has one anchor.
- Each predicate mask contains exactly N bits. The first sample is the most-significant bit of the first byte. A set bit means true.
- Each mask occupies ceil(N / 8) bytes. Unused low-order bits in the final byte must be zero.
- B must equal predicate_count × ceil(N / 8).
- Supported operators are `gt`, `ge`, `lt`, `le`, and `eq`.
- Predicate names are unique. Thresholds, anchors, and the error bound must be finite.
- Predicate metadata entries must be JSON objects with exactly `name`, `op`, and numeric `value` fields; duplicate JSON keys are rejected.
- CRC-32 detects accidental corruption; it does not authenticate the file.

Metadata is UTF-8 JSON emitted without insignificant whitespace. The current in-memory Python reference implementation rejects sample counts above 1,000,000, more than 256 predicates, more than 4,000,000 total predicate-mask cells, more than 50,000,000 encoder sample comparisons per call, predicate names longer than 1,024 characters, metadata above 1 MiB, and containers above 64 MiB. These limits are checked before decoding or allocating derived masks. The total-cell ceiling is important because Python Boolean tuples can expand a compact bit-packed section into much larger memory use. This is an implementation resource limit, not a claim that the 64-bit field itself is limited by the format. Readers should validate structural invariants and apply their own resource limits before exposing decoded values. This is an experimental reference format, not a finalized interoperability standard.
