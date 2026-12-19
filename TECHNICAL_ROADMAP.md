# Technical roadmap and engineering standards

**Last reviewed:** 2026-12-19  
**Maturity:** experimental Python reference codec; not production software.  
**Purpose:** keep technical decisions traceable and prevent planned capabilities from being mistaken for validated features.

## Product boundary

The candidate product is an edge-side telemetry preprocessing component. Its narrow differentiator is bounded-error numeric reconstruction at original sample indices plus exact Boolean masks for predicates registered before encoding.

The masks do not detect unregistered events, infer behavior between samples, or guarantee downstream event detection. The current v1 format is sample-index based; it does not model timestamps, irregular sampling, or multi-channel records. The package now has an experimental pull-based chunk adapter and local SSJ1 journal, but still does not provide a production timestamp-aware streaming service. Do not position this prototype as a safety controller, alarm system, historian replacement, or certified component.

## Current technology and standards watch

| Area | Current reference | Engineering implication |
|---|---|---|
| Python runtime | Python 3.10 reached end of life on 2026-10-01; package floor raised to 3.11 | Test maintained Python releases and avoid EOL runtimes; CI now includes stable Python 3.15. |
| Observability | OpenTelemetry semantic conventions 1.46.0 | Expose stable metrics/traces for duration, bytes, errors, fallback, queue pressure, and resource use; avoid high-cardinality labels. |
| Time-series storage | Apache IoTDB documents PLAIN, TS_2DIFF, RLE, Gorilla, Chimp, SPRINTZ and RLBE | Benchmark against native database choices and deployed customer paths, not only Python libraries. |
| Public telemetry | USGS Water Data OGC APIs, including continuous observations | Use the modern OGC API and record full provenance. Do not build new tooling on legacy WaterServices. |
| Supply-chain security | GitHub CodeQL, Dependabot, pip-audit, SBOM and provenance | Automate static analysis and dependency monitoring; publish attestations only after release automation is verified. |

References:
- Python release status: https://www.python.org/downloads/ and https://devguide.python.org/versions/
- OpenTelemetry semantic conventions: https://opentelemetry.io/docs/specs/semconv/
- Apache IoTDB encoding/compression: https://iotdb.apache.org/UserGuide/latest-Table/Technical-Insider/Encoding-and-Compression.html
- USGS Water Data APIs: https://api.waterdata.usgs.gov/ and https://api.waterdata.usgs.gov/docs/ogcapi/
- USGS legacy service shutdown notice: https://waterservices.usgs.gov/

## Workstream 0 — reference-codec correctness

**Exit criteria:** every published guarantee is an executable test and independently reproducible.

- [x] Bounded numeric reconstruction at original sample indices, including an exact-ratio tie-break when binary64 subtraction rounds to the configured error boundary.
- [x] Exact registered predicate masks.
- [x] Portable v1 binary format with structural validation and CRC-32 corruption detection.
- [x] Resource ceilings for sample count, predicate count, mask cells, metadata, container size, and encoder work.
- [x] Property-based round-trip tests and malformed-container regression tests.
- [x] Explicit documentation that CRC-32 is not authentication.
- [x] Fixed 151-byte STC1 v1 golden vector and independent test-side layout reader; independent cross-language conformance review remains open.
- [x] Adversarial numeric corpus: subnormals, signed zero, extreme magnitudes, threshold equality, and interpolation boundaries, with regression tests.
- [ ] Differential tests across supported Python versions and architectures.
- [x] Consistent numeric input and threshold coercion policy: samples and predicate thresholds reject booleans/text/bytes, convert supported numeric-like values to binary64, and reject non-finite results; tests cover both.

## Workstream 1 — evidence-grade benchmarking

**Exit criteria:** a second engineer can reproduce results from pinned inputs and report complete end-to-end cost.

- [x] Deterministic synthetic signals: smooth, periodic, spikes, and high-entropy noise.
- [x] Raw, zlib(raw), Gorilla, Chimp, Chimp128 and SampleSieve benchmark paths.
- [x] Exact local round-trip checks for lossless codecs; SampleSieve error-bound and mask checks.
- [x] Median timings with warmups and downloadable CI CSV artifact.
- [x] Extract and review the expanded Chimp/Chimp128 artifact values; publish the measured payload sizes and retain the raw CI artifact. Canonical conformance remains open.
- [ ] Add a separately implemented bounded-error Swinging Door baseline only after deriving and testing its precise sampled-point guarantee. **Proof blocked:** the current `bristol-1987-preferred-crossover-half-E` transcription produces a rational fixture with sampled-point error `5E/4`, exceeding `E`; see [SDT_DESIGN.md](benchmarks/SDT_DESIGN.md#unresolved-endpoint-geometry-implementation-blocked). The patent presents other endpoint choices as alternatives; reconcile the intended error metric and prove a variant before implementation.
- [x] Add isolated-process peak RSS measurement for Gorilla, Chimp, Chimp128, and SampleSieve; retain tracemalloc as a separate SampleSieve Python-allocation metric. Reviewed values are published in benchmarks/RESULTS.md; this run's process-level RSS does not establish a codec memory winner.
- [ ] Report trial dispersion, CPU model, OS/kernel, Python/compiler/dependency versions, and power settings.
- [ ] Include timestamps, masks, metadata, indexes, checksums, framing, and transport overhead.
- [ ] Compare with native deadband and compression options in a real target database.
- [x] Add a standard-library USGS OGC API downloader, pagination, raw-page preservation, SHA-256 manifest, bounded-memory CSV export, redirect-host validation, unit tests, and manual GitHub Actions acquisition workflow.
- [x] Execute and review the first real USGS retrieval: 577 approved 15-minute observations from USGS-01646500 / parameter 00060, with source-page and derived-CSV hashes recorded. PR #20 adds a same-series comparison against a bounded previous-Snapshot research reference. This is one short hydrology series only; multi-site, seasonal, irregular/missing-data, and industrial evaluation remain open.
- [x] Use real public telemetry with exact query, source, retrieval date, checksum, preprocessing, qualifiers, missing-value policy, and attribution for the first USGS sample.
- [ ] Expand evaluation to multiple sites/seasons, sampling cadences, signal regimes, and missing/irregular data.
- [x] Add event-level onset, offset, duration, and temporal-IoU reporting for overlap-matched registered-mask events; timing remains in sample indices unless cadence is verified.
- [ ] Publish negative results and regressions as well as wins.

### Real-data candidate

Use USGS continuous streamflow or gage-height observations as an openly accessible sensor dataset. The modern USGS OGC API documents a continuous collection; observations are often sub-hourly (commonly 15-minute) but actual cadence varies by site. Confirm queryable fields and returned schema before selecting a bounded station/parameter/time range. See benchmarks/REAL_DATA.md.

USGS legacy WaterServices is scheduled to shut down on 2027-02-22. Do not build new acquisition tooling against that legacy endpoint.

A second, more industrially relevant candidate is the CC BY 4.0 Kelmarsh wind-farm dataset (Zenodo DOI `10.5281/zenodo.16807551`): six turbines, 10-minute SCADA, separate grid-meter/PMU data, turbine metadata, and signal mappings. The 2022 turbine archive is listed at 485.6 MB (published MD5 `b695d2b21cd5a236b2e690e0a43df5ab`). The separate 4.8 MB sample (DOI `10.5281/zenodo.15799719`) passed its metadata-only audit: published MD5 matched; 52,560 rows at 10-minute cadence; 52,010 numeric values and 550 missing values in each of the four power-statistic fields; no non-numeric values or cadence gaps; blank, timezone-naive timestamp header; and explicit `cc-by-4.0` license metadata. The sample record describes one year of mean, standard deviation, maximum, and minimum power production at the Kelmarsh wind farm, but does not specify the turbine/site aggregation level. The row-level comparison resolves the numeric source more narrowly: all 52,560 timestamps align, and every nonblank value across all four statistics matches turbine 1 within 1e-6 kW; turbines 2–6 do not. All 550 sample blanks occur on the same timestamps across all four columns, in nine intervals from 2022-05-23 10:40 to 2022-10-31 13:40; the longest interval is 293 consecutive 10-minute records from 2022-09-08 08:10 to 2022-09-10 08:50. This is strong evidence the sample's observed values were derived from turbine 1, but the reason for the blanked rows is unresolved; do not describe the sample as a complete file match or a site aggregate. The audit emits metadata-only missing-run summaries and does not assign ramp labels.

The larger-source inventory verified published checksums, ZIP CRC integrity, and all 12 CSV schemas in [run #50474352615](https://github.com/coffeefrost/samplesieve/actions/runs/50474352615): six turbine exports with 303 columns each and six status exports with 11 columns each. The turbine exports include `# Date and time`, `Power (kW)`, and matching standard-deviation/minimum/maximum power-statistic columns. The first full row-level comparison completed in [run #50475476690](https://github.com/coffeefrost/samplesieve/actions/runs/50475476690). The matcher now reports sample rows with observed values separately from all-blank rows, so the 550 blank-only timestamps cannot inflate observed-match counts. It pins the sample hash, checks all six turbine exports, compares only the four published 10-minute power statistics, emits counts/error summaries only, and rejects absent timestamps as identity evidence. The corrected full-archive report completed successfully in [run #50476987115](https://github.com/coffeefrost/samplesieve/actions/runs/50476987115): turbine 1 matches all 52,010 observed sample rows, while the other 550 rows are all-statistics blank in the sample but populated in turbine 1. Strict complete/missingness identity remains false. The heavy workflow reruns only when its own definition, source inventory parser, or matcher changes. The mapping warning for signal ID 5 remains unresolved: its description says active power, while the listed unit is kWh; the turbine export's `Power (kW)` column does not by itself resolve the mapping semantics. Before ramp benchmarking, preserve missing intervals and suspect-value flags, inspect signal onset and mapping, and preregister the ramp definition. The 2026 provenance audit reports severe overlapping-block defects in the 2023–2024 turbine exports; never apply keep-last deduplication, and do not use those years without the separately deposited keep-first reconstruction and independent validation. Sources: https://zenodo.org/records/16807551; https://zenodo.org/records/15799719; https://zenodo.org/records/5841834; https://wes.copernicus.org/preprints/wes-2026-166/; https://zenodo.org/records/23171808.

A third industrial validation candidate is Fraunhofer's CARE to Compare wind-turbine SCADA dataset. The staged feasibility review is in [CARE_TO_COMPARE_FEASIBILITY.md](docs/research/CARE_TO_COMPARE_FEASIBILITY.md). The latest identified release is Zenodo v6 (DOI `10.5281/zenodo.15846963`), CC BY-SA 4.0, 5.5 GB, with 95 datasets across 36 turbines and three farms; the record reports 45 anomaly-labelled and 50 normal datasets. This is a candidate only: verify v6 archive checksum, member inventory, schema, status/event semantics, and timestamp anonymization before using it. Do not commit or redistribute source data. The dataset's own CARE anomaly score is not a compression benchmark, and farm-specific feature anonymization prevents naïve cross-farm channel comparisons.

The CARE v6 candidate now has a pinned, opt-in local archive verifier at `benchmarks/audit_care_archive.py`, with regression tests for checksum, exact member inventory, duplicate paths, unsafe paths, and CRC verification. It checks the 103-file manifest and 95 recording paths without extracting the archive. The expected path manifest is cross-checked from a separately maintained public v6 loader and remains provisional until the actual 5.5 GB archive is supplied and verified. A secondary inventory reports 22/15/58 recordings by farm, 81/252/952 sensor-statistic columns (excluding five metadata/status columns from raw widths 86/257/957), semicolon-delimited CSVs, and a recommendation to use Avg channels because Min/Max/Std contain known inconsistencies, especially in Farm B. The benchmark plan now limits its first pass to Avg channels.

## Workstream 2 — timestamped multi-channel data model

**Exit criteria:** timestamp and channel semantics are explicit, tested, and losslessly round-trip.

Design a v2 format rather than silently changing v1. [ADR 0001](docs/adr/0001-timestamped-multichannel-v2.md) proposes the logical model; [ADR 0002](docs/adr/0002-v2-time-quality-semantics.md) proposes a conservative first profile; [ADR 0003](docs/adr/0003-v2-standards-crosswalk.md) records OPC UA, Sparkplug 3.0, and UCUM source-semantics gaps. These are design proposals requiring independent schema review, not approved wire-format specifications. [ADR 0004](docs/adr/0004-bounded-online-polyline-prototype.md) documents a separate experimental sample-index streaming algorithm; it does not define v2 or change STC1. ADR 0002 deliberately limits lossy encoding to finite binary64 GOOD-quality segments with declared units; unsupported values require raw pass-through or explicit rejection.

- Candidate signed 64-bit integer timestamps with explicit unit and epoch; normalize interchange timestamps to UTC while preserving source-time metadata when needed. Final precision is unresolved because OPC UA can carry 10-picosecond adjustments beyond nanoseconds.
- Distinguish source event/sample time, source message/transport publication time, and first trusted ingestion/receive time. Do not substitute one for another; decide how source event time can be absent.
- Explicit source, device, channel, session/epoch-scoped source sequence, unit, and schema identifiers. Preserve protocol rollover/reset rules separately from SampleSieve's local journal sequence.
- Define strictly increasing, duplicate, out-of-order, missing, and late timestamp behavior.
- Represent gaps explicitly; never interpolate across unknown outages without an explicit policy.
- Support irregular intervals without assuming uniform sample spacing.
- Preserve numeric type/precision where conversion to binary64 would lose information.
- Store per-channel error policy with units; absolute error alone is not comparable across unrelated units.
- Define NaN, infinities, signed zero, nulls, and sensor-quality flags.
- Version predicate definitions and canonical serialization; record predicate hash/version with exact masks.
- Preserve raw source values or provide a lossless escape hatch when policy cannot be satisfied.
- Specify deterministic segment boundaries, flush semantics, and crash recovery.

Do not implement v2 binary encoding until the schema/invariants have an ADR and independent review.

## Workstream 3 — bounded-memory streaming engine

**Exit criteria:** a long-running edge process handles backpressure, restart, and resource limits without violating numeric or mask guarantees.

### Implemented experimental building blocks

- [x] Pull-based sample-count chunk adapter over the finite-batch v1 encoder (`iter_encode_chunks`, default 1,024 samples; merged PR #36). It does not turn the underlying subdivision algorithm into an online encoder or guarantee a total-process-RSS ceiling.
- [x] Specify per-chunk v1 semantics: sample indices restart within each chunk, each chunk is independently decoded, no interpolation crosses chunk boundaries, and registered masks are exact within each chunk.
- [x] Add the local SSJ1 append-only journal (merged PR #41): contiguous record sequence, bounded STC1 payload size, CRC-32 frame validation, fsync per successful append, strict corruption handling, and explicit opt-in repair of an incomplete final frame.
- [x] Serialize append/close/sequence reads across threads within one journal instance (merged PR #42).
- [x] Exclude a second cooperating local writer instance/process for the same resolved journal path with a persistent sibling OS advisory lock (merged PR #45; POSIX `flock`, Windows `msvcrt`). This is not a distributed lock and direct external writes can bypass it.
- [x] Prototype a separate greedy bounded-state online encoder (`iter_encode_online`, default 64-sample segment cap) with exact sampled-point checking, contiguous numeric boundary ownership, exact registered masks, explicit pending-state errors, and a maximum 4,096-sample segment that bounds candidate-scan work per input. It is experimental reference code, not STC1, not journal-compatible, and not independently reviewed or production-ready.
- [x] Test iterator-to-journal integration, journal reopen/sequence continuation, checksum and sequence corruption, partial header/payload/checksum recovery, simulated fsync failure, and concurrent appends.

### Remaining production work

- [ ] Independently review and expand correctness tests for the experimental online algorithm; benchmark anchor counts, CPU, worst-case work, memory, and latency against batch encoding on representative smooth, noisy, spike, and adversarial signals.
- [ ] Complete an independent proof/review of the online sampled-point error invariant, including extreme magnitudes, subnormals, exact tolerance boundaries, and long-run segmentation.
- [ ] Set and measure maximum buffer bytes, queue depth, total process RSS, encoder CPU/work, and flush duration. The current chunk adapter bounds input samples, not total memory.
- [ ] Define end-to-end backpressure, cancellation, timeout, source-pause/reject semantics, and wall-clock flush policy. A synchronous caller can request chunks one at a time, but there is no asynchronous source/queue protocol.
- [ ] Define external sink acknowledgements, retry/idempotency, replay, and restart recovery for an actual integration. SSJ1 remains local; its advisory lock only coordinates cooperating writers on a local filesystem, not distributed or remote sinks.
- [ ] Provide a lossless/raw fallback path when validation fails, limits are exceeded, or encoding crashes. SSJ1 stores STC1 payloads, not original raw values.
- [ ] Add timestamp/channel/quality/predicate identity to a separately reviewed v2 model; do not retrofit these into STC1.
- [ ] Run sustained-load and fault-injection tests on supported platforms; benchmark throughput and p50/p95/p99 latency under bursty and slow-sink conditions.

See [Chunked processing and local journal profile](docs/STREAMING_CHUNKED_PROFILE.md) for the implemented boundaries and remaining design decisions.

## Workstream 4 — integration and observability

**Exit criteria:** one real customer workflow can deploy, monitor, roll back, and verify the component.

- [ ] Choose the first connector only after discovery. Candidate boundaries: MQTT 5, OPC UA gateway, Kafka, Telegraf, or database ingestion APIs. Build one, not all.
- [ ] Keep the historian/database as system of record during pilots.
- [ ] Expose OpenTelemetry-compatible metrics/traces for input/output bytes, encode/decode duration, queue depth, CPU, RSS, invalid input, fallback, dropped records, and policy version.
- [ ] Use bounded-cardinality labels; never label metrics with raw device IDs or unbounded stream names.
- [ ] Provide health/readiness, structured logs, configuration validation, and deployment examples.
- [ ] Document upgrades, rollback, format compatibility, and data retention.
- [ ] Make telemetry export opt-in; do not send customer measurements to a hosted service by default.

## Workstream 5 — security and release engineering

**Exit criteria:** documented threat model, repeatable release process, and external review.

- [x] Add CodeQL security-extended analysis, weekly Dependabot updates for pip and GitHub Actions, and pip-audit to CI; the first CodeQL analysis completed successfully and the dependency audit passed.
- [x] Pin checkout, setup-python, upload-artifact, and CodeQL actions to immutable commit SHAs.
- [x] Expand the test matrix to Python 3.11–3.15 across Ubuntu, macOS, and Windows.
- [ ] Threat model parser, ingestion, configuration, credentials, update path, and any future control plane.
- [ ] Fuzz parser and streaming state machine continuously with a maintained corpus, not only a short smoke test.
- [ ] Independent review of parser, arithmetic, binary format, and fallback semantics.
- [ ] Dependency lock/reproducible-build strategy and automated vulnerability monitoring.
- [ ] Generate SBOM for release artifacts and publish provenance/attestations.
- [ ] Sign release artifacts and verify signatures in deployment instructions.
- [ ] Define supported versions and security response SLAs before production support.
- [ ] Add corruption, disk-full, process-kill, clock-jump, and network-partition fault tests.
- [ ] Keep CRC-32 for accidental corruption only; use authenticated transport/storage at system boundaries when authenticity is required.
- [ ] No safety-critical control/interlock use without a separate safety case and applicable certification.

## Workstream 6 — commercial validation

**Exit criteria:** customers pay for measurable value that repeats across deployments.

1. Interview 15–20 industrial/IoT teams and identify the actual cost centre.
2. Confirm what their deployed historian/gateway already does for deadband, compression, downsampling, retention, and alarm history.
3. Obtain written permission for representative data; define ownership, deletion, and confidentiality.
4. Agree on baselines and success metrics before testing.
5. Run a paid, fixed-scope pilot on customer data.
6. Demonstrate net savings after timestamps, masks, metadata, CPU, memory, transport, integration, and operational overhead.
7. Obtain two paid pilots or equivalent signed purchase intent before building a hosted control plane.
8. Convert repeatable integration/support into standardized deployment and annual support.
9. Publish only evidence-backed claims; obtain customer approval for any case study.

## Current execution order

**Priority gate:** item 9 is the next milestone. Pause additional general-purpose format, connector, hosted-service, and algorithm expansion until customer interviews confirm a repeated, costly problem and at least one permissioned evaluation path.

1. [x] Modernize CI and automated security checks (cross-platform Python matrix, CodeQL, Dependabot, pip-audit).
2. [x] Correct benchmark documentation and publish the reviewed expanded benchmark artifact values; continue to label the evidence as synthetic and environment-specific.
3. [x] Establish the USGS acquisition utility and manual workflow; retrieve and review the bounded sample next.
4. [x] Add isolated-process RSS measurement and improve reproducibility reporting; validate and publish the expanded artifact results.
5. Reconcile the Bristol patent's endpoint choices with the strict sampled-point error metric, then prove a candidate bound before implementing a Swinging Door reference.
6. [x] Draft the timestamped multi-channel v2 logical-model ADR; obtain review and resolve open schema decisions before implementation.
7. [x] Prototype a bounded-state online approximation reference with executable sampled-point and predicate-mask checks; timestamped data, wall-clock flush, backpressure, durable sink, and restart semantics remain open.
8. [x] Draft a scoped paid evaluation offer.
9. [ ] Conduct structured customer discovery, obtain permissioned representative telemetry, and secure a paid design-partner evaluation. No customer traction, paid pilot, or ROI has been validated yet.

**No release or production claim is authorized by this roadmap.** SampleSieve remains an experimental research prototype until the applicable exit criteria are met.
