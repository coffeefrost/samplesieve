# STC1 v1 binary container

**Status:** description of the existing v1 reference implementation, not a finalized interoperability standard. The format is experimental. A future incompatible change requires a new magic/version; do not silently reinterpret STC1.

## Byte layout

All multi-byte integers and IEEE-754 binary64 values are big-endian.

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | magic | ASCII `STC1` |
| 4 | 8 | sample_count | Unsigned 64-bit number of samples |
| 12 | 4 | anchor_count | Unsigned 32-bit number of numeric anchors |
| 16 | 8 | max_error_bound | IEEE-754 binary64, finite and non-negative |
| 24 | 4 | metadata_length | Unsigned 32-bit byte length of UTF-8 JSON metadata |
| 28 | 4 | mask_section_length | Unsigned 32-bit byte length of packed predicate masks |
| 32 | 16 × anchor_count | anchors | Repeated anchor records |
| following | metadata_length | predicate metadata | UTF-8 JSON array |
| following | mask_section_length | predicate masks | Packed Boolean masks in metadata order |
| final 4 | 4 | checksum | CRC-32/IEEE over every preceding byte, unsigned big-endian |

Each anchor record is an unsigned 64-bit sample index followed by one IEEE-754 binary64 value. For a non-empty stream, indices are strictly increasing, in range, and include both index zero and the final sample index. A one-sample stream has exactly one anchor. An empty stream has no anchors.

## Predicate metadata and masks

Metadata is a UTF-8 JSON array. Each entry has exactly three fields:

```json
{"name":"high","op":"ge","value":1.0}
```

The supported operators are `gt`, `ge`, `lt`, `le`, and `eq`. Names are non-empty valid UTF-8 strings. Thresholds are finite numbers interpreted as binary64 by v1. Duplicate predicate names and unknown metadata fields are rejected.

The v1 writer emits compact JSON with entries in registration order and keys in the order `name`, `op`, `value`. Readers parse JSON and validate the required fields; JSON whitespace is not part of the semantic value. This is not a general canonical-JSON standard.

For (N) samples, each predicate occupies (lceil N/8ceil) bytes. Predicate masks are concatenated in metadata order. Sample zero is the most significant bit of the first byte; sample (i) is bit (7-(i\bmod 8)) of byte (\lfloor i/8\rfloor). Unused low-order bits in the final byte must be zero. The section length must equal predicate_count × (lceil N/8ceil). For an empty stream, each predicate has a zero-byte mask.

CRC-32 detects accidental corruption only. It does not authenticate the data or protect against a malicious replacement.

## Reader validation and current implementation limits

A reader validates magic, exact total length, checksum, anchor ordering/ranges, finite numeric values, metadata structure, supported operators, exact mask length, zero padding, and consistency between predicate metadata and masks. It must reject malformed or over-budget input rather than silently repair it.

The current Python implementation applies these limits:

- 1,000,000 samples;
- 256 registered predicates;
- 4,000,000 total predicate-mask cells;
- 1 MiB of predicate metadata; and
- 64 MiB per serialized container.

The encoder also has a separate 50,000,000-sample-comparison work ceiling. These are implementation limits, not fields encoded in the container.

STC1 contains no timestamps, channel or source identifiers, units, quality flags, missing-value states, provenance, or cryptographic authentication. Numeric inputs are represented as binary64. It is not a timestamp-aware or multi-channel wire format.

## Fixed compatibility vector

The following vector represents samples `[0.0, 1.0, 2.0]`, a zero error bound, and two predicates in this order:

1. `high = (x >= 1.0)` → `[false, true, true]`
2. `negative = (x < 0.0)` → `[false, false, false]`

The two anchors are `(0, 0.0)` and `(2, 2.0)`. The metadata is the compact JSON array described above. The one-byte masks are `0x60` and `0x00`; the final four bytes are the CRC-32.

```text
5354433100000000000000030000000200000000000000000000005100000002
0000000000000000000000000000000000000000000000024000000000000000
5b7b226e616d65223a2268696768222c226f70223a226765222c2276616c7565
223a312e307d2c7b226e616d65223a226e65676174697665222c226f70223a22
6c74222c2276616c7565223a302e307d5d6000164d412c
```

The golden-vector regression test checks both that the v1 writer emits these exact bytes and that the current reader accepts them with the expected decoded samples and masks.
