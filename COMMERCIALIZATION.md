# SampleSieve commercialization plan

**Status:** strategy hypothesis, not a validated business plan.  
**Product maturity:** experimental Python reference implementation.  
**Primary objective:** find one measurable, expensive telemetry problem that SampleSieve solves better than existing alternatives.

## 1. Product thesis

SampleSieve separates two things that are often treated as one:

1. A numeric representation that may be lossy but has a stated maximum absolute error at every original sample index.
2. Exact Boolean masks for predicates registered before encoding.

The candidate customer outcome is smaller retained or transmitted numeric telemetry while preserving the exact sampled truth sequence for agreed alarm predicates.

This is not a claim that SampleSieve preserves every event, detects unknown events, or captures behavior between samples. Exactness applies only to registered predicates evaluated against the original samples.

## 2. Initial customer hypothesis

Start with **industrial equipment OEMs, system integrators, and industrial IoT teams** that:
- collect recurring numeric sensor streams from machines or facilities;
- retain large volumes of history or pay meaningful uplink/storage costs;
- have a small, explicit set of alarm thresholds or state predicates;
- can evaluate an edge-side preprocessing component without replacing their historian;
- can provide representative, permissioned telemetry for a controlled pilot.

Potential signals include temperatures, pressures, vibration summary values, energy/power readings, flow, and equipment operating measurements. Safety-critical control loops are explicitly out of scope for the initial product.

### Buyer and user

- Economic buyer: operations/engineering director, IoT platform owner, or data infrastructure lead.
- Technical evaluator: controls/automation engineer, OT/IT architect, or data engineer.
- User: team responsible for collecting, transferring, retaining, and investigating machine telemetry.

### Pain to validate

Do not assume compression is the buyer's top pain. Discovery must establish whether the urgent problem is storage cost, cellular/backhaul cost, historian licensing, retention, event evidence, or some combination. If customers already solve this cheaply with deadband compression, native historian features, or lossless codecs, SampleSieve needs a differentiated proof or a different market.

## 3. Product shape

### Licensing and distribution boundary

The repository is public and the existing reference implementation is MIT-licensed. The source and its history are publicly visible. Anyone may use, modify, distribute, and commercially sell copies of MIT-licensed code while preserving the required copyright and license notices. Do not describe the existing v0.2.x codec as exclusive or proprietary.

The current public repository and MIT license do not prevent the business from offering paid engineering services or developing additional products, but they do mean the existing code cannot be treated as an exclusive commercial moat. Any separate paid differentiation—such as production deployment tooling, customer integrations, fleet operations, hosted services, or support—must have clearly documented authorship, dependencies, and licensing boundaries. Do not claim those components are proprietary without a proper ownership and legal review.

Public visibility supports open development and allows standard GitHub-hosted Actions on public repositories, but it also exposes the source and commit history. Keep secrets out of the repository, review author-email privacy, and use GitHub's security features. Public visibility is not proof of customer demand, ROI, novelty, patentability, or freedom to operate.

### Paid offerings to test

1. **Paid pilot / engineering engagement** — a fixed-scope, offline evaluation against customer data. The current v1 pilot is limited to one finite numeric channel per run, source-order/sample-index semantics, and explicitly registered stateless predicates; it does not encode timestamps, units, channel identity, or quality states. Report complete external metadata/framing costs, CPU, memory, latency, numeric error, exact registered masks, and separate sample-level and event-level scores when re-thresholding the reconstructed signal. Customer data remains customer-controlled; obtain written permission and define retention/deletion. Multi-channel, irregular-time, and quality-aware requirements are future product scope, not current v1 features.
2. **Production edge agent** — only after durable streaming and the first customer integration exist. An experimental pull-based chunk iterator is now available, but it is not a timestamp-aware edge agent and does not provide durable storage, acknowledgement, replay, restart recovery, or end-to-end backpressure. Production packaging, configuration, health metrics, safe fallback, versioned policy, and operational support remain unbuilt.
3. **Enterprise support and validation** — deployment assistance, integration adapters, compatibility commitments, security review support, long-term maintenance, and documented validation for specific supported environments.
4. **Optional managed control plane** — later, only if customers want centralized fleet configuration and reporting. Avoid collecting raw telemetry by default.

Pricing is not validated. Test willingness to pay through paid pilots before publishing a subscription price. Price should be tied to verified customer value and deployment/support cost, not an invented per-sample metric. A customer-facing, non-production evaluation scope is documented in [PILOT_OFFER.md](PILOT_OFFER.md).

## 4. Required product capabilities before production claims

### Correctness and data semantics
- Add timestamps and explicit handling for irregular sampling, duplicate timestamps, gaps, out-of-order data, and time zones.
- Specify numeric types, units, NaN/infinity policy, threshold comparison semantics, and floating-point edge behavior.
- Make predicate definitions immutable, versioned, and included in provenance.
- Preserve source identity, channel identity, sequence boundaries, and enough metadata to audit every encoded segment.
- Add decode verification and explicit corruption/fallback behavior.
- Clearly distinguish sampled-point guarantees from continuous-time guarantees.

### Operational behavior
- Durable timestamp-aware streaming ingestion with explicit backpressure and flush semantics. The current pull-based iterator bounds its own source buffer by sample count only; it does not bound total process RSS or implement durable sink/recovery behavior.
- Deterministic resource ceilings and cancellation behavior.
- Metrics for bytes in/out, compression ratio, encode latency, CPU, memory, dropped/rejected records, and fallback counts.
- Safe fallback to original data when constraints are not met or the encoder fails.
- Crash recovery, versioned format migration, and compatibility tests.
- Supported integrations selected from actual pilot demand (likely MQTT/OPC UA gateway, Kafka, Telegraf, or historian adapters; do not build all at once).

### Security and reliability
- Threat model and fuzzing beyond smoke tests.
- Independent review of binary format and parser.
- Signed releases, dependency review, SBOM, vulnerability reporting, and reproducible build process.
- No use in safety interlocks or closed-loop control without a separate, rigorous safety case and appropriate certification.

## 5. Evidence required to sell

A credible evaluation must compare against the customer's current path and relevant baselines, not only synthetic inputs.

For each pilot:
1. Agree on data, sampling, time range, data rights, and success criteria before testing.
2. Freeze the predicate definitions and error tolerance before running the benchmark.
3. Compare raw storage, the customer's existing deadband/downsampling, lossless codecs, and relevant bounded-error methods.
4. Measure end-to-end bytes including timestamps, metadata, masks, framing, indexes, and transport overhead.
5. Measure throughput, p50/p95/p99 latency, CPU, peak process RSS, and recovery behavior on pinned hardware.
6. Verify the numeric error bound for every original sample.
7. Verify exact mask equality for every registered predicate and sample.
8. Evaluate event precision/recall only where comparing downstream event detectors; do not confuse exact registered masks with general event-detection accuracy.
9. Publish negative results and the conditions where SampleSieve expands data or loses its advantage.
10. Have a second person reproduce the result from documented scripts and inputs.

A pilot is successful only if it demonstrates a meaningful net benefit after all overhead and operational costs, without weakening the stated correctness guarantees.

## 6. Suggested go/no-go gates

| Gate | Evidence required | Decision |
|---|---|---|
| Problem validation | 15–20 structured conversations with target teams; at least 3 share representative data or a concrete evaluation plan | Continue only if a repeated, costly pain is confirmed |
| Technical feasibility | Streaming prototype; timestamp-aware format; real-data benchmark beats the customer's current path on a meaningful metric | Continue only if benefit survives full overhead |
| Paid demand | At least 2 paid pilots or equivalent signed purchase intent with defined scope | Invest in production agent |
| Production readiness | Independent correctness/security review, operational fallback, documented compatibility, support process | Offer limited production availability |
| Repeatability | Multiple deployments show consistent ROI without custom one-off engineering dominating cost | Standardize packaging and pricing |

These are proposed management gates, not claims about current traction.

## 7. Competitive reality

SampleSieve enters a mature ecosystem that already includes time-series databases, historians, edge gateways, deadband compression, and lossless codecs. It should integrate with these systems rather than pitch itself as a replacement.

The differentiation to test is the pairing of:
- a user-selected numeric error bound at sampled points; and
- a separately addressable exact mask for predicates registered before encoding.

This combination must be evaluated against native deadband features and established codecs. A feature combination is not, by itself, proof of novelty or defensibility.

## 8. Monetization and ownership choices

- Keep the MIT-licensed reference implementation open unless a deliberate, reviewed licensing strategy is adopted.
- Monetize work customers actually need: paid pilots, integration engineering, production packaging, fleet operations, support, and validation.
- Consider a commercial license only after legal review of ownership, dependencies, contributor rights, and the consequences for community trust.
- Do not promise patent protection, exclusivity, compliance certification, or guaranteed savings.
- Do not use customer telemetry in public benchmarks without explicit written permission and a documented anonymization/data-rights process.

## 9. Immediate execution order

1. Correct documentation and publish this commercial hypothesis.
2. Finish the benchmark baselines and obtain real, legally usable telemetry.
3. Complete a durable framed sink and recovery design, and separately specify timestamp/quality/channel semantics before building a hosted product.
4. Build a thin edge integration for the first customer workflow, not a generic platform.
5. Run a permissioned design-partner pilot and report all outcomes.
6. Decide whether the evidence supports a product, a paid engineering service, a research project, or stopping.

## 10. Current known blockers

- The core STC1 encoder remains finite-batch and in-memory. `iter_encode_chunks` is a pull-based adapter that invokes it per chunk. A separate `iter_encode_online` greedy segmentation prototype now demonstrates bounded pending-segment state and sampled-point checks, but emits non-serialized `OnlineSegment` objects and is not connected to SSJ1. Neither prototype supplies timestamp/quality/channel semantics, end-to-end backpressure, a durable remote sink, raw fallback, acknowledgements, replay, or restart recovery.
- Current data model is sample-index based and does not preserve timestamps or irregular sampling.
- Current benchmarks are synthetic; Chimp/Chimp128 have been added, but canonical implementation conformance is not independently verified.
- No completed independently implemented Swing/Swinging Door comparison.
- No real customer dataset, paid pilot, validated ROI, production integration, or independent review.
- No published commercial pricing or customer traction.

**Bottom line:** sell verified outcomes, not compression claims. The next milestone is a narrowly scoped, independently reproducible pilot on real telemetry—not a cloud dashboard or a broad feature expansion.
