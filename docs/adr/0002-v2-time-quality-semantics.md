# ADR 0002: first v2 time, quality, and predicate semantics profile

- **Status:** Proposed profile; independent schema review required before implementation
- **Date:** 2026-12-18
- **Scope:** logical semantics and conformance requirements only; no binary encoding, public API, or wire-format choice
- **Compatibility:** v1 and its `STC1` container remain unchanged

## Context

ADR 0001 establishes the need for explicit timestamps, channel identity, quality, provenance, and per-channel error policies, but leaves several behaviors unresolved. Those gaps are dangerous to leave to implementation discretion: timestamp sorting, duplicate removal, quality-to-Boolean coercion, or interpolation across missing data can change the meaning of telemetry while still producing a syntactically valid archive.

This profile proposes one conservative first-v2 behavior. It intentionally prefers rejecting or carrying data losslessly over silently guessing. It is a design proposal, not an assertion that the current codec implements any of these features.

## Proposed first-profile decisions

### 1. Batch and channel identity

A batch belongs to exactly one stable `source_id` and one `device_id`, and declares a `schema_id` plus schema version. It may contain multiple channel descriptors. Each channel has:

- a stable `channel_id` scoped to the source/device;
- a declared numeric type;
- a declared unit identifier (use an explicit dimensionless unit where appropriate; do not use an empty string to mean dimensionless);
- source quality/status mapping metadata;
- a per-channel numeric error policy when lossy encoding is enabled.

Each channel owns its own ordered sample sequence. Channels may have different timestamps, cadences, gaps, and sample counts. There is no implicit row alignment across channels and no assumption that sample index 17 on two channels represents the same instant. A cross-channel join must use explicit timestamps and a declared join policy.

A batch has a stable `batch_id` and optional source sequence/range metadata. These identifiers are provenance and replay aids; they do not replace timestamps or establish cross-device ordering.

### 2. Event time and receive time

Each sample has an `event_time`: when the source says the measurement/event occurred. An optional `receive_time` records when the first trusted ingestion gateway received it. The two fields are never substituted for one another. Missing receive time remains absent; it is not copied from event time.

For the logical profile, represent each instant as:

- signed 64-bit whole seconds from the Unix epoch; and
- an unsigned nanosecond fraction in the range 0 through 999,999,999.

The pair denotes a UTC POSIX instant with nanosecond resolution and avoids inferring seconds, milliseconds, microseconds, or nanoseconds from timestamp magnitude. Normalize negative instants using floor-based seconds and a non-negative fraction: for example, minus 0.5 seconds is represented as seconds = -1 and nanoseconds = 500,000,000, never seconds = 0 with a negative fraction. The eventual wire format may encode this pair differently only if it proves identical range and precision semantics. It must reject overflow and invalid fractional values.

POSIX time does not represent a leap second as a distinct instant. A source timestamp containing a leap-second label (for example, a seconds field of `60`) must not be silently folded, clamped, or shifted. The initial profile rejects it unless the upstream source has already applied a documented smear/normalization; in that case the transformation, source time scale, and original timestamp text must be retained as provenance.

Optional `event_time_uncertainty_ns` records a non-negative uncertainty supplied by the source or a documented clock-quality process. Absence means unknown, not zero. Source timezone, original timestamp text, clock identifier, synchronization state, and correction history are provenance fields; they do not alter the normalized instant.

### 3. Ordering, duplicates, and late data

The first strict batch profile requires event times to be strictly increasing within each channel.

- A decreasing timestamp rejects the batch; the codec does not sort samples.
- A duplicate event timestamp rejects the batch; the codec does not deduplicate, average, overwrite, or invent a tie-break.
- A late sample that belongs before an already sealed channel range is rejected from that range. A caller may retain it in a separate raw correction/replay path, but must not silently insert it into an encoded sequence.
- An optional `source_sequence` is preserved as source provenance and can aid diagnosis. It does not make equal timestamps valid in this strict profile, nor does it override event-time ordering.

A future explicitly versioned profile may preserve duplicate timestamps as separate ordered observations (with a required stable source sequence or arrival ordinal). That extension is not implied by v2's first strict profile and must have separate tests and semantics.

### 4. Gaps and discontinuities

Irregular sampling is valid. The codec must not assume a nominal interval or infer missing observations solely because an interval is longer than a neighboring interval.

The caller may mark an explicit discontinuity before a sample, with a reason such as source reset, known outage, missing interval, clock correction, or quality boundary. Start/end times and missing-count estimates are optional and must distinguish exact facts from estimates. A discontinuity starts a new approximation segment.

No numeric interpolation, anchor selection, or event matching may cross an explicit discontinuity. A missing observation is represented as missing; the codec must not synthesize a value to fill it. If the source does not provide enough information to know whether a long interval is an outage, preserve the timestamps and leave the gap interpretation unknown.

### 5. Value and quality states

Every sample carries a normalized quality/value state and, where supplied, the original source quality code/flags. The first profile defines:

| State | Meaning | Approximation treatment |
|---|---|---|
| `GOOD` | Source declares a usable finite measurement | Eligible for the channel's declared bounded-error policy |
| `UNCERTAIN` | Source marks the measurement uncertain or suspect | Preserve raw; do not interpolate through it |
| `BAD` | Source declares the measurement invalid for ordinary use | Preserve raw/source flags; do not interpolate through it |
| `MISSING` | No measurement value was supplied | Null value; no numeric encoding |
| `NON_FINITE` | Source supplied NaN or positive/negative infinity | Preserve source representation; no numeric encoding or predicate evaluation |
| `INVALID` | Supplied representation cannot be interpreted under the declared type/profile | Preserve bounded original representation when available; do not coerce into the numeric path |
| `UNKNOWN` | Source quality code cannot be mapped by the configured source/channel mapping | Preserve raw code/flags; do not approximate or infer `GOOD` |

Unknown vendor quality codes map to `UNKNOWN`, never to `GOOD` or `BAD` by default. The original vendor code and flags remain attached to the sample. A configured, versioned source/channel mapping is required to map vendor-specific quality to `GOOD`, `UNCERTAIN`, or `BAD`.

Only finite `GOOD` values may enter the lossy numeric path in this first profile. Other states are pass-through boundaries. An encoder must not bridge across them. If it cannot preserve the source representation and quality metadata, it must reject the batch or invoke the caller's explicit raw-data fallback; it must not silently discard the sample.

### 6. Numeric types and units

The channel descriptor declares the source numeric type. The first lossy profile is limited to finite IEEE-754 binary64 values with a declared unit and a finite non-negative absolute tolerance expressed in that same unit.

Other numeric types (including integers, binary32, and decimal/fixed-point values) remain exact pass-through in the first profile. In particular, an integer must not be converted to binary64 merely because its magnitude appears small; a later typed lossy mode requires a separate precision and error proof. Unsupported types are not rejected if they can be preserved in the raw path.

A missing or unknown unit disables lossy approximation. No implicit unit conversion, normalization, or comparison between unlike units is allowed. Any future unit conversion must name the source and destination unit, conversion definition/version, and where rounding occurs.

For every lossy channel, the reported bound is in the channel's declared unit and applies at original event-time samples in each uninterrupted `GOOD` segment only. It provides no guarantee between observed samples or across a discontinuity.

### 7. Non-finite values and signed zero

NaN and positive/negative infinity do not enter the interpolation or predicate numeric path in the first profile. Mark them `NON_FINITE` and preserve their source bit representation when available, including NaN payload/sign bits. They are not malformed input, and NaN must not be treated as an ordinary false predicate result.

The raw path must preserve the sign bit of negative zero and, for binary floating-point inputs, the original NaN payload/sign bits when those bits are actually available from the source representation. Lossy segments must not cross a negative-zero or non-finite pass-through point. This conservative rule avoids erasing potentially significant source-level distinctions.

### 8. Predicate semantics and exact masks

A predicate is stateless and channel-scoped in the first profile. Its canonical definition includes at least:

- stable predicate identifier and definition version;
- channel identifier and declared unit;
- operator;
- threshold value and numeric type;
- comparison semantics/profile version.

The canonical bytes and a cryptographic digest of the definition are recorded with the mask. The digest identifies the definition; it is not a substitute for storing the definition or authenticating the container.

Predicates are evaluated on the original source values before approximation, never on reconstructed values. The threshold must use the channel's declared numeric type; no implicit numeric promotion, rounding, or unit conversion is permitted. The first profile defines exact signed/unsigned integer comparisons and IEEE-754 binary32/binary64 ordered comparisons. Decimal/fixed-point and opaque types may be stored raw but cannot register predicates until their comparison semantics are separately specified. `EQ` means source-type numeric equality (so positive and negative zero compare equal); it is not a bitwise-representation test. A unit mismatch, unsupported type, invalid threshold, or unknown comparison rule rejects predicate registration rather than silently converting.

The logical result is three-state: `TRUE`, `FALSE`, or `UNKNOWN`. `UNKNOWN` applies to `UNCERTAIN`, `BAD`, `MISSING`, `NON_FINITE`, `INVALID`, and `UNKNOWN` sample states. It must not be collapsed to `FALSE`. The eventual bit-level representation may use a truth bit plus a validity bit, two-bit codes, or another representation, but round-trip semantics must preserve all three states.

Every mask is bound to one channel, one predicate-definition digest, and the exact ordered sample sequence in that channel. It cannot be detached and applied to another channel or a reordered/filtered sequence. Sample indices are channel-local positions within the batch; timestamps remain the durable sample identity. Hysteresis, dwell time, edge detection, windows, and other stateful predicates are out of scope for the first profile.

### 9. Segment fallback and decoder behavior

A lossy segment is permitted only when all inputs meet the channel profile and the numeric error can be verified. If any condition fails—unsupported type, missing unit, quality boundary, time discontinuity, numeric overflow, exceeded resource ceiling, or verification failure—the affected segment is retained raw or the batch is rejected according to an explicit caller-selected policy.

A decoder must validate version, lengths, channel/sample references, ordering, timestamp ranges, quality states, predicate digests, and resource ceilings before allocating large structures. Unknown mandatory fields/features reject decoding. Unknown optional extension fields must be preserved by a pass-through reader or cause a clearly reported unsupported-feature outcome; they must never be silently discarded in a read-modify-write path.

## Standards cross-check findings (non-normative)

The proposed profile has been cross-checked against OPC UA DataValue semantics, Sparkplug 3.0, and UCUM 2.3. This review does not approve a v2 schema or override the decisions below. See [ADR 0003](0003-v2-standards-crosswalk.md) for the source references and required conformance matrix.

The cross-check found three gaps that must be resolved before implementation:

1. **Time roles:** a source event timestamp, a source message publication timestamp, and a first trusted gateway receive timestamp can all differ. The current event_time/receive_time pair may need a separate transport_time.
2. **Time precision and absence:** OPC UA includes an additional timestamp component in 10-picosecond increments, beyond the proposed nanosecond fraction. OPC UA sourceTimestamp can also be null. The profile must not silently round the former or substitute serverTimestamp for the latter.
3. **Sequence and quality provenance:** protocol sequence values may wrap or reset and must be namespaced by source/session. Quality normalization must preserve original codes and must follow source-specific semantics; an absent status field is not globally equivalent to GOOD.

No implementation should select a wire representation or discard the additional source fields until these questions are resolved against a named integration.

## Conformance cases required before implementation

The logical schema and test vectors must cover, at minimum:

1. Nanosecond timestamps across UTC offsets, epoch boundaries, negative epochs, and the signed-second limits.
2. Leap-second-labelled input, invalid nanosecond fractions, and timestamp arithmetic overflow.
3. Event time versus receive time, unknown clock uncertainty, and source clock metadata.
4. Per-channel independent ordering and different sample counts/cadences.
5. Duplicate, decreasing, and late timestamps; verify there is no hidden sorting or deduplication.
6. Irregular cadence, explicit gaps, source resets, and no interpolation across segment boundaries.
7. Every quality state, unknown vendor codes, missing values, and invalid raw representations.
8. Binary32, signed/unsigned integers above 2^53, decimal values, infinities, NaN payloads, positive and negative zero; verify raw preservation and source-native predicate equality where supported.
9. Per-channel units, missing units, incompatible units, and tolerance equality/boundary cases.
10. Predicate digest stability, three-state masks, channel/sample-sequence binding, and stateless-only behavior.
11. Raw fallback on every unsupported or failed path, including crash/partial-write fault injection.
12. Cross-implementation conformance vectors before any public wire-format claim.

## Open decisions deliberately not made here

ADR 0003 expands the unresolved time/quality/unit/sequence crosswalk. In particular, do not freeze a nanosecond-only timestamp representation or event_time/receive_time-only model before review.

- JSON Schema, CBOR, Protocol Buffers, FlatBuffers, or another interchange/schema technology.
- Binary layout, compression framing, indexes, checksums, cryptographic authentication, and encryption.
- Exact mapping from OPC UA, MQTT, Modbus, historian, and vendor-specific quality codes into the normalized states.
- Whether a later duplicate-preserving profile uses source sequence, receive time, or a dedicated ordinal as its tie-break.
- Clock correction authority, PTP/NTP synchronization claims, drift estimation, and uncertainty propagation.
- Typed lossy codecs for integers, binary32, and decimal/fixed-point data.
- Cross-channel predicates, stateful predicates, and multi-source batches.

## Consequences

This proposal makes the first v2 semantic profile conservative and testable: independent channel timelines, explicit time scale, strict unique ordering, quality-aware three-state predicates, per-channel unit-aware error budgets, and raw fallback at semantic boundaries. It deliberately does not pick a schema technology or binary format. V1 remains byte-for-byte unchanged. No v2 implementation, interoperability, throughput, or production-readiness claim follows from this ADR.
