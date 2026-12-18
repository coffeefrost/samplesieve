# Project state checkpoint

**Project:** SampleSieve  
**Repository:** https://github.com/coffeefrost/samplesieve  
**Checkpoint reviewed:** 2026-12-18  
**Product maturity:** experimental Python reference codec; not production-ready.

This file is the continuity record for future engineering sessions. Update it whenever a material decision, verified result, or project status changes. The repository and its tests are the source of truth; never infer completion from this checkpoint alone.

## Product boundary

SampleSieve approximates numeric time-series samples with a bounded absolute error at the original sampled indices and preserves exact Boolean masks for predicates registered before encoding. It does not discover unregistered events, guarantee behavior between samples, or currently provide a production streaming service, timestamped multichannel format, historian replacement, alarm system, or safety controller.

Package/import/CLI compatibility remains `semtrace` for the 0.2.x line. Do not rename casually.

## Verified engineering state

- Core v1 codec, encode/decode/verify, binary serialization, structural validation, CRC-32 corruption detection, resource limits, exact registered masks, CLI demo, and regression/property tests exist.
- Synthetic benchmark report: [benchmarks/RESULTS.md](../benchmarks/RESULTS.md). It compares SampleSieve with raw/zlib, Gorilla, Chimp, and Chimp128 on five synthetic signals. SampleSieve is compact on smooth/periodic signals, expands high-entropy noise, and is slower to encode than the lossless comparison libraries in the reported short runs. These are synthetic results, not industrial validation.
- USGS downloader and acquisition workflow exist: [benchmarks/REAL_DATA.md](../benchmarks/REAL_DATA.md), [fetch_usgs.py](../benchmarks/fetch_usgs.py), and [USGS workflow](../.github/workflows/usgs-real-data.yml). First real sample acquired and benchmarked: USGS-01646500, parameter 00060, 577 approved 15-minute discharge observations over 2024-01-01 through 2024-01-07. [Real-data report](../benchmarks/REAL_DATA_RESULTS.md) records hashes, exact masks, tolerances, sizes, timings, and limitations. [bench_usgs.py](../benchmarks/bench_usgs.py) validates raw-page and CSV hashes before comparison. This is one public hydrology sample, not industrial validation.
- Swinging Door research is documented in PR #7; no canonical Swinging Door implementation or performance claim has been approved.
- Timestamped multichannel v2 remains a proposed ADR, not an implemented or approved wire format: [ADR 0001](adr/0001-timestamped-multichannel-v2.md).
- Commercialization and pilot materials are proposals, not customer validation: [COMMERCIALIZATION.md](../COMMERCIALIZATION.md), [PILOT_OFFER.md](../PILOT_OFFER.md).

## Pull request checkpoint

- PR #5: expanded synthetic benchmark report; open, diverged from main and merge-conflicted. Its single changed file is `benchmarks/RESULTS.md`; compare shows one commit ahead and two behind main. Reconcile content against current main before any merge; do not overwrite newer material.
- PR #6: bounded greedy-chord reference baseline; previously verified test workflow and CodeQL passed. Keep clearly labelled as a reference baseline, not canonical SDT.
- PR #7: Swinging Door design/verification specification only; test matrix (18 jobs) and CodeQL passed on the last verified run.
- PR #8: Dependabot update of `actions/setup-python` 7.0.0 to 7.1.0. **Latest test workflow passed**, including all 18 jobs after retrying cancelled macOS 3.12 and 3.15 jobs; CodeQL also passed.
- PR #9: hardening for USGS pagination URL authority. Rejects non-standard ports, URL user-info, and malformed ports; regression tests added. Push test workflow run 50238988771 passed all 18 jobs, and pull-request test + CodeQL runs 50238996553 and 50238996593 passed on head `94409884fec5f124c47eaaae5ecbeda7e161abd0`. Squash-merged after validation as `c94177adb020d85804cb7d7284d1bf7a19d56df9`.
- PR #9: USGS pagination authority hardening; squash-merged after all 18 tests and CodeQL passed as `c94177adb020d85804cb7d7284d1bf7a19d56df9`.
- PR #10: first real USGS benchmark harness/report and restoration of manual-only workflow triggering; squash-merged as `29198b9f0d61760f1fe90812834899ab63fede5c`. Exact head `8769b3cb428d960cb89eed5cf0d3b836a9ac25b4` passed all 18 test/fuzz/benchmark/security jobs on the push run and CodeQL on the PR run. USGS acquisition + strict provenance benchmark run 50240335941 succeeded.
- No package release or deployment has been made.

## Next work, in order

1. Expand real-data evaluation across multiple sites/seasons and compare against database-native compression/deadband; the first sample showed only a 2.9% zlib-size advantage at the loosest tested tolerance and larger outputs at tighter tolerances.
2. Audit the core codec against adversarial numeric inputs and independent format/conformance vectors.
3. Derive and test an explicitly named Swinging Door variant before implementing it; verify the sampled-point error guarantee mathematically and experimentally.
4. Reconcile PR #5 safely; do not merge stale/conflicting docs.
5. Build buyer evidence through interviews and a narrow paid evaluation only after technical performance is demonstrated.

## Operating rules

- Be ambitious but evidence-led. No invented customers, demand, performance, accuracy, ROI, certification, patents, or production readiness.
- Run tests and inspect diffs for every code change; report exact failures rather than masking them.
- Preserve compatibility unless a documented migration decision is made.
- Do not merge PRs, publish releases, deploy, or make external commitments without explicit user approval.
- Keep SampleSieve separate from the user's WPI-173 project.
