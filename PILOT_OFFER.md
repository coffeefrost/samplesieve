# SampleSieve telemetry evaluation pilot

**Offering status:** proposed paid design-partner evaluation.  
**Software status:** experimental v1 reference implementation; not approved for production use.

## Purpose

Evaluate whether SampleSieve can improve the storage/transfer trade-off for a narrowly defined sampled telemetry workload while preserving the exact truth sequence for predicates explicitly registered before encoding.

This is a measured engineering engagement, not a promise of savings, a general event detector, or a production software deployment.

## Current v1 eligibility boundary

A pilot using the current v1 codec must stay within these limits:

- **One numeric channel per encoding run.** Multiple customer channels can only be evaluated as separate independent runs. V1 does not preserve channel identity or evaluate cross-channel predicates.
- **Finite numeric samples in source order.** Missing, NaN, infinite, uncertain-quality, and bad-quality samples are not supported by the v1 numeric codec. A pilot must either use clean finite GOOD-quality segments or retain excluded records unchanged outside the codec under an agreed, fully accounted-for segmentation rule. No source record may be silently dropped.
- **Sample-index semantics only.** V1 does not encode timestamps and interpolates by sample index. For a time-domain interpretation, the input must have uniform cadence. With irregular sampling, any v1 result is only an index-domain experiment and must not be presented as a time-aware error guarantee.
- **No timestamp, unit, quality, or source metadata in the v1 container.** These must be retained in an external manifest/envelope and counted in complete byte accounting for every compared method.
- **Registered predicates only.** Exact masks apply only to the predicates supplied during encoding. V1 masks are Boolean and do not represent an UNKNOWN state for missing or uncertain-quality samples.
- **Local Studio limits.** The current optional Studio accepts one numeric CSV column, up to 100,000 sample rows and 64 MiB per upload, with up to eight registered predicates. It is an offline evaluation aid, not a multi-channel ingestion service.

The package also exposes an experimental pull-based `iter_encode_chunks` helper (default 1,024 samples per chunk). It reuses the finite-batch v1 encoder and preserves the existing per-chunk sampled-point numeric and registered-mask guarantees. It is not a durable streaming service: it does not encode timestamps or channel metadata, persist frames, acknowledge durable writes, retry/replay after restart, or guarantee a bound on total process RSS. Treat it as an offline chunk-processing aid only, not production ingestion.

A separate experimental `iter_encode_online` greedy segmentation API is also under evaluation. It emits non-STC1 `OnlineSegment` objects, has no stable serialization or SSJ1 integration, and is **not included in this v1 pilot scope**. It has no timestamp, gap, backpressure, durable sink, raw-fallback, or restart guarantees. Do not use it for customer production data paths.

A customer whose acceptance criteria require native timestamp preservation, irregular-time interpolation, multichannel alignment, quality-state handling, duplicate/late timestamp semantics, or three-state event masks is not eligible for a v1 codec pilot on those requirements. Those capabilities remain proposed v2 work; they must not be simulated by silently flattening or cleaning the data.

## Scope

A fixed-scope v1 pilot should cover:

- One agreed telemetry source, one numeric channel, and a bounded time window.
- The original source timestamps, unit, source/channel identity, and quality flags supplied as separate provenance data. They are used to validate eligibility and account for complete records, but are not encoded by v1.
- A written preprocessing rule that preserves every excluded or non-GOOD record outside the codec and documents all segment boundaries.
- A customer-approved list of stateless predicates, threshold types, and channel-unit tolerances.
- An offline comparison against the customer's current storage/transfer path, raw data, and relevant lossless/deadband baselines.
- A reproducible report covering complete record bytes, measured numeric error at original sample indices, exact registered-mask equality, re-thresholded sample/event fidelity, encode/decode time, throughput, CPU, peak process RSS, and failure cases.

The first engagement must remain offline and read-only. Do not insert this prototype into production control loops, safety interlocks, or alarm decision paths.

## Deliverables

1. **Baseline inventory** — current pipeline, compression/deadband settings, retention, transport and storage cost drivers.
2. **Reproducible benchmark** — scripts, dependency versions, data manifest, checksums, exact predicates, tolerances, external metadata accounting, and preprocessing rules.
3. **Numeric and registered-mask correctness report** — measured maximum absolute error at original sample positions and bit-for-bit equality of each registered mask against the predicate evaluated on the source values.
4. **Separate reconstructed-signal fidelity report** — re-apply each registered threshold to the approximate decoded numeric samples and report TP/FP/FN/TN, sample precision/recall/F1/accuracy, event counts, and event precision/recall/F1. Define an event as a maximal contiguous run of TRUE sample positions; one FALSE sample separates events. Match events one-to-one by shared sample-index overlap. A perfect event score does not imply that every positive sample remains positive.
5. **Complete cost report** — account for the v1 container plus external timestamps, channel/source identifiers, units, quality/provenance fields, masks, framing, indexes, and transport overhead. Apply identical metadata and framing assumptions to every baseline. Also report CPU, memory, latency, and throughput on agreed hardware.
6. **Limitations report** — show signals and operating conditions where SampleSieve does not help, including expansion on high-entropy data, and identify any unsupported data states.
7. **Recommendation** — no-go, further research, or a separately scoped production-readiness programme.

The event-fidelity split is not hypothetical: the current single-site USGS research sample showed that the registered mask remained exact while re-thresholding the approximate waveform missed two positive samples at two looser tolerances, even though the event-level score remained 1.0. This one public hydrology result is a reason to report both metric families; it is not industrial validation or a performance claim. See [the event-fidelity results](benchmarks/REAL_DATA_RESULTS.md#event-fidelity-analysis-addendum).

## Customer inputs

- Written authorization to evaluate the supplied data.
- One finite numeric channel in source order, with source timestamps and a declared unit.
- Confirmation that the selected interval is uniformly sampled if a time-domain interpretation is required.
- Source quality/approval flags and a documented mapping showing which samples are eligible as GOOD; non-GOOD records must be retained outside v1 and never silently filtered.
- Definitions of the registered predicates and thresholds that must remain exact.
- Current pipeline settings and a reproducible baseline if available.
- A technical contact to confirm data semantics and review findings.

## Data governance

Before data transfer, agree in writing on confidentiality, permitted use, storage location, access controls, retention period, deletion date, and whether any anonymized results may be published. Customer data remains customer-controlled. Do not upload customer telemetry to public repositories or use it in public benchmarks without explicit written permission.

## Success criteria

The customer and SampleSieve must set a measurable go/no-go threshold before running the evaluation. Possible criteria include a minimum reduction in complete retained/transmitted bytes, a maximum acceptable encode latency, CPU/RSS ceilings, numeric error within the agreed per-channel tolerance, and exact equality of every registered mask.

Sample-level fidelity of the re-thresholded numeric stream and event-level fidelity must be reported separately. A customer must decide which downstream behavior matters; neither metric substitutes for the exact registered-mask equality check.

There is no default savings percentage and no guaranteed outcome. If SampleSieve expands the data or fails a correctness/resource criterion, that is a valid pilot result and must be reported.

## Commercial structure

Use a paid, fixed-scope statement of work. Quote only after the data volume, number of channels, baseline complexity, hardware, timeline, security requirements, and deliverables are agreed. Any multi-channel, irregular-time, quality-aware, or production request requires capabilities beyond v1 and a separately reviewed scope; do not imply that it is included in this pilot. Do not publish a subscription price until repeatable customer value and support costs are validated.

## Exclusions

- Production deployment or SLA for the current prototype.
- Native timestamped/multichannel storage or irregular-time reconstruction in v1.
- Ingestion or semantic preservation of missing, non-finite, bad-quality, or uncertain-quality samples by the v1 codec.
- Cross-channel or stateful predicates, hysteresis, dwell-time, and inferred between-sample events.
- Safety-critical or closed-loop control.
- Certified alarm/event detection.
- Guaranteed compression ratios, cost savings, or event-detection accuracy.
- Compliance certification, penetration-test certification, or independent assurance not explicitly contracted and completed.

## Next step

A discovery call should establish whether the customer's workload fits the current one-channel, finite-value, sample-index v1 boundary, determine the real storage/transfer cost driver, and agree the evidence required to justify a paid evaluation. If the workload requires v2 semantics, record it as product discovery rather than selling it as a current capability.
