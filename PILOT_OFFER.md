# SampleSieve telemetry evaluation pilot

**Offering status:** proposed paid design-partner evaluation.  
**Software status:** experimental reference implementation; not approved for production use.

## Purpose

Evaluate whether SampleSieve can reduce the storage or transfer footprint of a specific sampled telemetry workload while preserving the customer's explicitly registered event predicates exactly at the original sample points.

This is a measured engineering engagement, not a promise of savings or a production software deployment.

## Scope

A fixed-scope pilot should cover:

- One agreed telemetry source or dataset and a bounded time window.
- A documented set of numeric channels, units, timestamps, and quality flags.
- A customer-approved list of registered predicates and thresholds.
- An offline comparison against the customer's current storage/transfer path, raw data, and relevant lossless/deadband baselines.
- A reproducible report covering complete encoded bytes, numeric maximum error, exact registered-mask equality, encode/decode time, throughput, CPU, peak process RSS, and failure cases.

The first engagement should remain offline and read-only. Do not insert this prototype into production control loops, safety interlocks, or alarm decision paths.

## Deliverables

1. **Baseline inventory** — current pipeline, compression/deadband settings, retention, transport and storage cost drivers.
2. **Reproducible benchmark** — scripts, dependency versions, data manifest, checksums, exact predicates, tolerances, and preprocessing rules.
3. **Correctness report** — measured maximum numeric error at original sample points and exact registered-mask equality.
4. **Cost report** — complete byte accounting including framing, timestamps, metadata, masks, indexes, and any transport overhead; resource measurements on agreed hardware.
5. **Limitations report** — signals and operating conditions where SampleSieve does not help, including expansion on high-entropy data.
6. **Recommendation** — no-go, further research, or a separately scoped production-readiness programme.

## Customer inputs

- Written authorization to evaluate the supplied data.
- Representative samples with source timestamps, units, channel identity, and quality/approval flags.
- Definitions of the events/predicates that must remain exact.
- Current pipeline settings and a reproducible baseline if available.
- A technical contact to confirm data semantics and review findings.

## Data governance

Before data transfer, agree in writing on confidentiality, permitted use, storage location, access controls, retention period, deletion date, and whether any anonymized results may be published. Customer data remains customer-controlled. Do not upload customer telemetry to public repositories or use it in public benchmarks without explicit written permission.

## Success criteria

The customer and SampleSieve must set a measurable go/no-go threshold before running the evaluation. Possible criteria include a minimum reduction in total retained/transmitted bytes, a maximum acceptable encode latency, resource ceilings, and exact equality of the registered event masks.

There is no default savings percentage and no guaranteed outcome. If SampleSieve expands the data or fails a correctness/resource criterion, that is a valid pilot result and must be reported.

## Commercial structure

Use a paid, fixed-scope statement of work. Quote only after the data volume, number of channels, baseline complexity, hardware, timeline, security requirements, and deliverables are agreed. Do not publish a subscription price until repeatable customer value and support costs are validated.

## Exclusions

- Production deployment or SLA for the current prototype.
- Safety-critical or closed-loop control.
- Certified alarm/event detection.
- Guaranteed compression ratios, cost savings, or event-detection accuracy.
- Compliance certification, penetration-test certification, or independent assurance not explicitly contracted and completed.

## Next step

A discovery call should establish the customer's data shape, current storage/transfer cost, existing compression/deadband features, and the exact evidence required to justify a paid evaluation.
