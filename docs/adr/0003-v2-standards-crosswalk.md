# ADR 0003: v2 interoperability and source-semantics crosswalk

- **Status:** Review findings; no schema or wire-format decision approved
- **Date:** 2026-12-19
- **Scope:** map the proposed v2 logical model against relevant industrial telemetry standards
- **Compatibility:** STC1 v1 remains unchanged

## Purpose

ADR 0001 and ADR 0002 define a conservative logical direction for timestamped, multi-channel telemetry. Before implementing a v2 model, the project must account for existing source protocols whose timestamps, quality codes, units, and sequence fields have more precise or different meanings than a generic `event_time`, `receive_time`, `quality`, or `sequence` field might suggest.

This crosswalk records implementation hazards and conformance requirements. It is not an adoption or certification statement for OPC UA, Sparkplug, or UCUM, and it does not approve a v2 schema.

## Standards observations

### OPC UA DataValue

The current OPC UA Part 4 DataValue model includes a value, StatusCode, sourceTimestamp, sourcePicoSeconds, serverTimestamp, and serverPicoSeconds.

- The `sourceTimestamp` is applied by the source of the value and is not changed as that value instance passes through other OPC UA servers.
- A `serverTimestamp` represents when a server received the value or knew it to be accurate. Each server in a chain may apply its own serverTimestamp.
- The pico-second fields express additional time in increments of 10 picoseconds. OPC UA explicitly describes a 100-nanosecond UtcTime implementation that needs a pico-second field large enough to hold 10,000 increments to achieve 10-picosecond timestamp resolution.
- StatusCode distinguishes Good, Uncertain, and Bad severity. If the status indicates an error, the value is to be ignored and the server sets it to null. A server that does not support status information returns Good severity.

**Design implications:**

1. Do not map OPC UA `sourceTimestamp` and `serverTimestamp` into one field. They describe different clock events.
2. Do not assume `serverTimestamp` is the first trusted gateway receipt time. It may be refreshed at every server hop. Preserve the relevant server identity and hop semantics if the profile carries more than one receipt timestamp.
3. Do not silently round sourcePicoSeconds to nanoseconds. ADR 0002's current seconds-plus-nanoseconds proposal is insufficient to preserve all OPC UA 10-picosecond timestamp information.
4. A null sourceTimestamp is not permission to substitute serverTimestamp and call it event time. The v2 profile must decide whether an untimed sample is raw pass-through with an explicit unknown-time state or is rejected from the time-indexed lossy path.
5. Preserve the raw StatusCode and its source mapping/version alongside normalized quality. Do not turn a Bad status with a null value into an ordinary MISSING measurement. Conversely, an absent status field cannot be treated as Good for every protocol; only a source adapter whose documented semantics say status is unsupported may apply that source's default.

Reference: [OPC UA Part 4, section 7.11 — DataValue](https://reference.opcfoundation.org/specs/OPC-10000-4/7.11).

### Sparkplug 3.0

Sparkplug 3.0 distinguishes the payload timestamp from each metric timestamp. The payload timestamp denotes message publication time; a metric timestamp denotes the timestamp associated with that metric's data acquisition. The metric also carries a datatype and can explicitly indicate a null value.

The metric timestamp is required for NBIRTH, DBIRTH, NDATA, and DDATA metric entries; it is optional for NCMD and DCMD metric entries. Sparkplug's standard `Quality` property is optional when quality is GOOD and required when it is not GOOD. The defined codes are BAD (0), GOOD (192), and STALE (500), encoded as a signed 32-bit integer property value.

Sparkplug's Edge Node sequence field is not a durable unbounded counter. The specification requires values in the range 0 through 255 and requires the next sequence to wrap to zero after 255.

**Design implications:**

1. Preserve the metric acquisition timestamp as event time and the payload publication timestamp as a separate transport/message time. Do not treat publication time as sample acquisition time.
2. Keep the first trusted ingestion gateway's receive time separate from both source metric time and source message publication time.
3. Preserve the metric datatype and explicit null indicator; do not coerce a typed value or null into a generic binary64 sample without an explicit conversion policy.
4. Store Sparkplug sequence values as protocol-scoped provenance. Namespace them by Edge Node and the relevant birth/session epoch, and preserve their wrap policy. Do not use the 0–255 field as a global ordering key, durable journal sequence, or cross-device tie-break.
5. A consumer must distinguish a metric timestamp from the envelope timestamp even when a sample happens to copy the same value into both.
6. Preserve the raw Sparkplug Quality code and its protocol/version provenance. An absent Quality property means GOOD under Sparkplug's defined optionality; do not apply that inference to other source protocols. Keep STALE distinct from BAD, MISSING, and SampleSieve's other normalized states.

References: [Eclipse Sparkplug specification project and version history](https://sparkplug.eclipse.org/specification/); [Sparkplug 3.0 payload metric and sequence requirements](https://sparkplug.eclipse.org/specification/version/3.0/documents/sparkplug-specification-3.0.0.pdf).

### Unified Code for Units of Measure (UCUM)

The UCUM specification is intended to provide unambiguous electronic communication of quantities and units. The published version visible on 2026-12-19 is version 2.3, dated 2026-12-08. UCUM includes non-ratio-scale units and arbitrary units; a unit string alone does not authorize arbitrary conversion or imply that every unit is a simple multiplicative scale.

**Design implications:**

1. Prefer a machine-readable UCUM unit term when the source unit is representable in UCUM, and record the UCUM version used to validate it.
2. Preserve the original source unit text/code and the source adapter's mapping/version. A unit identifier is not a license to silently normalize values.
3. Do not infer a unit from a channel name, tag, or numeric range. Dimensionless must be explicit.
4. No conversion between source and canonical units is allowed unless the exact conversion definition/version, rounding point, and resulting error budget are recorded.
5. UCUM special units on non-ratio scales require their defined conversion functions; pH, for example, uses a logarithmic function, so it is not a multiplicative scale conversion. Arbitrary units are procedure-defined, have no general SI dimension, and are not comparable with other arbitrary units or terms. Do not compare or convert them merely because their labels look alike.

Reference: [UCUM specification](https://ucum.org/ucum).

## Logical fields that need an explicit decision

ADR 0002 currently proposes separate `event_time` and optional `receive_time`. The standards crosswalk shows that two fields may still be insufficient for common multi-hop telemetry. Before implementation, decide whether the logical sample needs three distinct time concepts:

| Candidate field | Meaning | Example source |
|---|---|---|
| `event_time` | Time the measurement/value instance was acquired or changed at its source | OPC UA sourceTimestamp; Sparkplug metric timestamp |
| `transport_time` | Time the source edge node published/sent the message containing the sample | Sparkplug payload timestamp |
| `receive_time` | Time the first trusted ingestion gateway received the message | First designated ingestion gateway |

These fields must never be substituted for one another. Each should have independent provenance and may be absent. If `event_time` is unavailable, the initial profile must explicitly choose between raw-only untimed preservation and rejection from the time-indexed lossy path. It must not synthesize event time from transport or receive time.

### Timestamp precision

Do not finalize the current nanosecond-only proposal until the OPC UA 10-picosecond case is resolved. Candidate designs include:

- a normalized seconds + nanoseconds + 10-picosecond remainder representation; or
- a normalized coarse instant plus a source-specific high-resolution remainder whose exact ordering semantics are defined.

Either choice needs non-negative fractional fields, floor-based normalization for negative instants, overflow rules, exact comparison, and golden vectors. Sources with finer precision than the chosen logical resolution must be raw-preserved or rejected; they must not be rounded silently. Leap-second and smear semantics remain separately governed by ADR 0002.

### Sequence provenance

The generic source sequence field must become a namespaced provenance tuple, not an assumed monotonic integer:

- protocol and source/device identity;
- protocol session or epoch identifier (for example, Sparkplug birth epoch);
- source sequence value and declared width/range;
- rollover/reset semantics;
- whether the value orders messages, samples, or only a particular channel.

SampleSieve's SSJ1 journal sequence remains a separate local record counter. Neither source sequence nor transport sequence replaces event time.

## Required conformance matrix

Before defining a wire format, add fixtures and tests for at least these cases:

| ID | Fixture | Required behavior |
|---|---|---|
| TIME-01 | OPC UA sourceTimestamp and serverTimestamp differ | Preserve as different logical time roles; never overwrite event_time with server time |
| TIME-02 | Source timestamp absent but server timestamp present | Explicit unknown-time/raw-only or reject; never synthesize event_time |
| TIME-03 | OPC UA 10-picosecond sourcePicoSeconds adjustment | Round-trip exact precision or take explicit raw/reject path; no nanosecond rounding |
| TIME-04 | Two distinct source instants within the same nanosecond | Ordering and equality use exact normalized precision |
| TIME-05 | Negative Unix epoch fractional instant | Floor-based seconds and non-negative fraction round-trip exactly |
| QUALITY-01 | Good, Uncertain, and Bad StatusCode values with raw subcodes | Preserve full source code and configured normalized mapping |
| QUALITY-02 | Bad StatusCode with null value | Preserve BAD quality; do not collapse into an ordinary MISSING sample |
| QUALITY-03 | A protocol/source explicitly lacking status support | Apply only that adapter's documented default, not a global default |
| UNIT-01 | UCUM ratio-scale unit, dimensionless, Celsius, pH, and arbitrary unit | Preserve exact unit term/version; do not infer conversions from dimensional similarity |
| TYPE-01 | Sparkplug int64, double, bytes, and is_null metric cases | Preserve datatype/null distinction; no implicit float coercion |
| TIME-06 | Sparkplug metric timestamp differs from payload timestamp | Preserve event_time and transport_time separately |
| SEQ-01 | Sparkplug sequence 254, 255, 0 after a new/wrapped sequence | Preserve namespace/epoch and rollover; never treat as global monotonic order |
| SEQ-02 | Same source sequence value from two Edge Nodes | Do not collide or infer cross-device order |
| CHANNEL-01 | Two channels with different sample counts and cadences | Independent channel sequences; no implicit row alignment |
| QUALITY-04 | Unknown vendor quality subcode | Map to UNKNOWN unless a versioned mapping explicitly says otherwise |
| QUALITY-05 | Sparkplug Quality property absent, BAD (0), GOOD (192), and STALE (500) | Interpret absence as GOOD only for Sparkplug; preserve the raw standardized code and keep STALE distinct from BAD/MISSING |
| MASK-01 | Predicate applied to BAD, UNCERTAIN, MISSING, NON_FINITE, INVALID, UNKNOWN | Return UNKNOWN, not FALSE |
| UNIT-02 | No unit or incompatible unit with nonzero tolerance | Disable lossy mode or reject; no implicit conversion |
| UNIT-03 | Two different UCUM arbitrary/procedure-defined units | Treat as non-comparable unless a separate source-specific conversion definition exists; never equate arbitrary terms by default |

## Decisions still open

This crosswalk does not decide:

- whether the first v2 profile uses a 10-picosecond normalized timestamp or an explicit source-specific precision extension;
- how untimed but otherwise valid values are represented;
- whether transport_time is a first-class field or an extension;
- the exact source/device/session namespace for each protocol's sequence;
- which UCUM term grammar/version is accepted and how source-native units are retained;
- exact source adapters and quality mapping tables;
- schema technology, canonical serialization, binary layout, or compression framing.

Those decisions require a named target integration, representative source samples, independent review, and conformance vectors. V1 and STC1 remain unchanged.

## References and review date

- OPC Foundation, OPC UA Part 4, DataValue section 7.11: https://reference.opcfoundation.org/specs/OPC-10000-4/7.11
- Eclipse Foundation, Sparkplug specification project and version history: https://sparkplug.eclipse.org/specification/
- Eclipse Foundation, Sparkplug 3.0 specification: https://sparkplug.eclipse.org/specification/version/3.0/documents/sparkplug-specification-3.0.0.pdf
- Unified Code for Units of Measure, version 2.3, dated 2026-12-08: https://ucum.org/ucum

**Reviewed:** 2026-12-19. Standards observations are cross-checks, not certification or conformance claims.
