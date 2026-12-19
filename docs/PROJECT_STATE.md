# Project state checkpoint

**Project:** SampleSieve  
**Repository:** https://github.com/coffeefrost/samplesieve  
**Checkpoint reviewed:** 2026-12-18  
**Main commit at checkpoint:** `f90f7c0c0ce765a3f3ef87cfed3c8c5e82480df5` (PR #29; v2 semantics proposal merged; still not an implementation)  
**Product maturity:** experimental Python reference codec; not production-ready.

This file is the continuity record for future engineering sessions. Update it whenever a material decision, verified result, or project status changes. The repository and its tests are the source of truth; never infer completion from this checkpoint alone.

## Product boundary

SampleSieve approximates numeric time-series samples with a bounded absolute error at the original sampled indices and preserves exact Boolean masks for predicates registered before encoding. It does not discover unregistered events, guarantee behavior between samples, or currently provide a production streaming service, timestamped multichannel format, historian replacement, alarm system, or safety controller.

Package/import/CLI compatibility remains `semtrace` for the 0.2.x line. Do not rename casually.

## Verified engineering state

- Core v1 codec, encode/decode/verify, binary serialization, structural validation, CRC-32 corruption detection, resource limits, exact registered masks, CLI demo, and regression/property tests exist.

- **PR #28 event-fidelity benchmark:** added sample-level confusion/precision/recall/F1/accuracy and contiguous-event precision/recall/F1 comparisons between original predicate truth and the decoded numeric waveform re-thresholded at the same registered thresholds. The one-to-one event matching rule is exhaustively tested against an independent dynamic-programming oracle for every pair of Boolean masks up to six samples (5,461 pairs). PR #28 merged as `ca6792df9316eb81f424313f6448b36e0cbfc5ca`; the exact head passed all 18 test/fuzz/benchmark/dependency-audit jobs, CodeQL, and Workflow security.

- **USGS event-fidelity run:** Actions run [#50441346412](https://github.com/coffeefrost/samplesieve/actions/runs/50441346412) re-acquired the same 577 approved observations and ran the updated benchmark end-to-end. Registered masks were exact at all four tolerances. Re-thresholding the approximate waveform missed 2 of 151 positive samples for the experimental >=8,000 ft³/s predicate at tolerances 50 and 100, even though the event score stayed 1.0; the >=9,000 predicate had no sample misses. This is one public site/week, not industrial validation. See [event-fidelity results](../benchmarks/REAL_DATA_RESULTS.md#event-fidelity-analysis-addendum).

- **v2 semantics status:** ADR 0001 and ADR 0002 are merged design proposals, not approved implementation specifications. PR #29 merged as `f90f7c0c0ce765a3f3ef87cfed3c8c5e82480df5`; its first-v2 profile covers UTC POSIX time, per-channel timelines, quality-aware tri-state predicates, duplicate/late records, type/unit rules, and raw fallback. It does not implement v2 or select a wire format. PR #30 remains open to align the paid pilot with the current v1 limits; do not treat that documentation proposal as a production feature.
- **PR #11 correctness fix:** `to_bytes()` now serializes bit-packed masks in predicate-metadata order, so a valid `EncodedStream` with reordered in-memory mask tuples cannot silently reassign predicate identities after binary round-trip. Regression test added. Merged as `2c8940e2f3f863ecfd1c0a468ab15121186e40b0`.
- Synthetic benchmark report: [benchmarks/RESULTS.md](../benchmarks/RESULTS.md). It compares SampleSieve with raw/zlib, Gorilla, Chimp, and Chimp128 on five synthetic signals. SampleSieve is compact on smooth/periodic signals, expands high-entropy noise, and is slower to encode than the lossless comparison libraries in the reported short runs. These are synthetic results, not industrial validation.
- First real-data benchmark: USGS-01646500, parameter 00060, 577 approved 15-minute discharge observations over 2024-01-01 through 2024-01-07. [Real-data report](../benchmarks/REAL_DATA_RESULTS.md) records source hashes, exact masks, tolerances, sizes, timings, and limitations. At 100 ft³/s tolerance, zlib(SampleSieve) was 396 bytes vs 408 bytes for zlib(raw), a 12-byte/2.9% reduction; at tighter tolerances it was larger. SampleSieve encoded more slowly than the tested lossless libraries. This is one public hydrology sample, not industrial validation or a robust storage advantage.
- Byte-count caveat: current v1 does not store timestamps, units, station/time-series IDs, qualifiers, approval metadata, transport envelopes, or database overhead. Existing byte comparisons are value-codec payloads/container measurements, not complete telemetry records.
- **PR #20 real-data comparison:** added a same-series comparison of SampleSieve's numeric-only encoder against the separate fixed-CompDev previous-Snapshot research reference on the 577-point USGS sample. Both methods passed exact-rational maximum-error verification at all original timestamps for 10/25/50/100 ft³/s tolerances. Results are tolerance-dependent; neither method dominates. The shared timestamp/value frame is synthetic accounting, not PI/FactoryTalk native storage or production throughput. The branch also rejects sub-microsecond ISO timestamp precision because the comparison frame stores integer microseconds; silently truncating timestamps is not permitted. PR #20 squash-merged as `185b2c85cca65c383dde9c0f3e2ebf6080d1b96d`; exact PR head `463fad574ec4f1232a66a2db7ccacf6f495a6ffb` passed all 18 test/fuzz/benchmark/security-audit jobs (run 50251503749), CodeQL (50251503778), and Workflow security (50251503777).
- [USGS benchmark loader](../benchmarks/bench_usgs.py) now verifies raw-page hashes and sizes, safe in-dataset page paths, exact CSV-to-raw-GeoJSON field projection, one non-empty time-series ID, non-empty consistent units, timezone-aware UTC timestamp order/coverage, approved observations, no missing values, and the derived CSV hash before measurement.
- GitHub Actions security: workflows now pin action SHAs, disable persisted checkout credentials, run CodeQL and dependency auditing, and run a weekly/push/PR `zizmor` audit. Dependabot routine version updates use a seven-day cooldown; security updates are not delayed.
- The hardened greedy-chord reference is merged in PR #15. It is a bounded, conservative, quadratic-work comparison oracle for small fixtures—not a streaming algorithm and not canonical Swinging Door Trending. PR #6 was closed as superseded.
- SDT research specification is merged in PR #17 (`6df96495240baa695ac49c34706c84cd0a3170e4`). It distinguishes Bristol's 1987 patent crossover/half-E, last-in-bounds, and intermediate endpoint policies; Mah et al. (1995) shared/offset transition modes; and Rockwell FactoryTalk ME 7-102 / Historian SE 12-01 Snapshot archival behavior. The original Bristol 1990 ISA paper remains unavailable for direct inspection. No canonical SDT or historian compatibility claim is approved.
- Separate executable research oracle is merged in PR #18: `benchmarks/snapshot_previous.py` models the fixed-deviation previous-Snapshot archive rule, emits only original observations, includes the reference end-of-stream penultimate-snapshot check, and exposes an exact-rational maximum-error verifier. It is a small-fixture, documentation-derived reference cross-checked against a public MIT implementation; it is not production code, a PI/FactoryTalk clone, or the patent synthetic-crossover algorithm. CompMin/CompMax, Step, exception/bypass/status behavior, and proprietary server pipeline semantics are not implemented.
- Timestamped multichannel v2 remains a proposed ADR, not an implemented or approved wire format: [ADR 0001](adr/0001-timestamped-multichannel-v2.md).
- Commercialization and pilot materials are proposals, not customer validation: [COMMERCIALIZATION.md](../COMMERCIALIZATION.md), [PILOT_OFFER.md](../PILOT_OFFER.md).

## Pull request and validation checkpoint

- PR #5: superseded synthetic benchmark documentation branch; closed without merging on 2026-12-18.
- PR #6: closed without merging on 2026-12-18 as superseded by PR #15; no code from the old draft was merged.
- PR #7: closed without merging on 2026-12-18 as superseded by PR #17; no implementation code or compatibility claim was merged.
- PR #8: Dependabot update of `actions/setup-python` to v7.1.0; squash-merged as `37985e8e93a98d050f65a4641b850375ba056cf0`. All 18 tests passed on main run 50241154096; CodeQL passed on main run 50241154057.
- PR #9: USGS pagination authority hardening; rejects non-standard ports, URL user-info, and malformed ports. Squash-merged as `c94177adb020d85804cb7d7284d1bf7a19d56df9`.
- PR #10: first real USGS benchmark harness/report and restoration of manual-only workflow triggering; squash-merged as `29198b9f0d61760f1fe90812834899ab63fede5c`.
- PR #11: canonical predicate-mask serialization-order fix; squash-merged as `2c8940e2f3f863ecfd1c0a468ab15121186e40b0`. Exact head passed all 18 tests (run 50241297185) and CodeQL (run 50241297199).
- PR #12: pinned `zizmor` workflow security audit, disabled persisted checkout credentials, and set seven-day routine Dependabot cooldown; squash-merged as `d07316ed6c47a4aa314f93834a57940dc702b30c`. Exact head passed Workflow security (run 50241831067), all 18 tests (run 50241831011), and CodeQL (run 50241831211).
- PR #13: hardened USGS benchmark data lineage, single-series input, raw-page path containment, and UTC timestamp validation; squash-merged as `8bfb3a84818b0c3c3745be6512abbbdcdf268090`. Exact head passed all 18 tests/fuzz/benchmark/dependency-audit jobs (run 50242528462), Workflow security (run 50242534317), and CodeQL (run 50242534473).
- PR #14: refreshed real-data benchmark documentation, explicit value-only byte-count scope, changelog, and project checkpoint; squash-merged as `c0ec4ce270421f1f9062ec41af7ba49c3a09f27c`. Its exact head passed all 18 tests (run 50242853198), CodeQL (run 50242853162), and Workflow security (run 50242853120).
- PR #15: hardened the greedy-chord reference decoder/verifier, validated malformed anchors and float-conversion overflow, enforced the 512-sample cap for decode/verify, and derived the maximum comparison budget as 130,305 (quadratic worst-case) for the 512-sample cap. A first run exposed a pytest collection issue with 10,001-digit test parameters; fixtures were reduced to 310 digits, still beyond finite float range. Exact final head `6702913ab5d5f62be375def74a219e6c47bad6c3` passed all 18 tests (run 50243356868), CodeQL (run 50243356787), and Workflow security (run 50243356810); squash-merged as `89cf3e5e34683714f0caf43e39e9893841709ffc`. Post-merge main validation completed successfully on commit `89cf3e5e34683714f0caf43e39e9893841709ffc`: all 18 test/fuzz/benchmark/dependency-audit jobs passed on run 50243603818; CodeQL run 50243603764 and Workflow security run 50243603851 passed.
- PR #16: refreshed the project checkpoint after PR #15, recorded completed validation, clarified greedy-chord scope, and closed the duplicate draft; squash-merged as `b0309d19ce6c15b16a3f3d67522c9b42b2c8c8d9`. Exact head `329a74db3e29b208525931e0429f41a75640d687` passed all 18 tests (run 50244128849), CodeQL (run 50244128868), and Workflow security (run 50244128917). Post-merge main checks passed all 18 tests (run 50244409272), CodeQL (run 50244409254), and Workflow security (run 50244409288).
- PR #17: source-reconciled SDT research specification; squash-merged as `6df96495240baa695ac49c34706c84cd0a3170e4`. Exact head `3b551810b309c424265a9de9d255ae58a418a03d` passed all 18 tests (run 50246435147), CodeQL (run 50246435032), and Workflow security (run 50246435057). Post-merge main checks on commit `6df96495240baa695ac49c34706c84cd0a3170e4` passed all 18 tests (run 50247610658), CodeQL (run 50247610643), and Workflow security (run 50247610664).
- PR #18: bounded PI/FactoryTalk-style previous-Snapshot archive reference and exact-rational maximum-error verifier; squash-merged as `a329b8710db3d2e30a5c7645da4518ae09ea9992`. Exact head `eaf2fab14edd9c5ed55b16b3db34106e444da70a` passed all 18 tests/fuzz/benchmark/security-audit jobs (run 50247790619), CodeQL (run 50247790604), and Workflow security (run 50247790592). Post-merge main validation on commit `a329b8710db3d2e30a5c7645da4518ae09ea9992` passed: all 18 test/fuzz/benchmark/dependency-audit jobs (run 50247991077), CodeQL (run 50247991090), and Workflow security (run 50247991170).
- PR #19: recorded the merged SDT research specification and previous-Snapshot reference in the continuity checkpoint; squash-merged as `face0f8d485228ecefc0b527c9c279fb7374b8b5`.
- PR #20: benchmarked the bounded previous-Snapshot reference against SampleSieve on the first 577-point USGS series; exact sampled-time error checks passed at 10/25/50/100 ft³/s, with tolerance-dependent outcomes and no general winner. Squash-merged as `185b2c85cca65c383dde9c0f3e2ebf6080d1b96d`; its exact head passed 18 test/fuzz/benchmark/security-audit jobs, CodeQL, and Workflow security.
- PR #21: refreshed this checkpoint and the roadmap after the first real-data comparison; exact head `e68b818f8c195ec459d6caded13c0bf86df847e8` passed all 21 checks (cross-platform tests, benchmark, fuzz smoke, dependency audit, CodeQL, and workflow security); squash-merged as `66d6cc268217750df72eff44919fd4424174e652`.
- PR #22: made timestamped benchmark-frame input validation convert oversized integer overflow into a stable `ValueError`, with a regression test; exact head `b95569770623a9d970cc11f7bf33995930a6f282` passed all 39 reported check runs; squash-merged as `99c23155cc3fb42088c33bd2521fdcf446ed0de6`.

- PR #23: reconciled the project checkpoint after PRs #21 and #22; squash-merged as `fa29fba8d985de3c947e1fe5d2241949a0819ad8`.
- PR #24: rejected USGS observations without a non-empty time-series identifier; squash-merged as `5e65073f9fb6c049878d67b1ff91335559f068f9`.
- PR #25: added the optional localhost-only, single-column CSV Studio with parser/export safeguards and upload/row caps; squash-merged as `57dcf833fbbc491f6507dd607282d8fcbd6daadc`.
- PR #26: documented the existing MIT boundary and blocked the unproven preferred half-E SDT transcription; squash-merged as `7f2937354d9d0a0ebadb8170ee3ede5828545b96`.
- PR #27: enforced the 64 MiB cap at the Streamlit server layer; squash-merged as `600aad5206f06c41c44b914b3de0c685112375dd`.
- PR #28: added event-fidelity analysis to the USGS benchmark and sample/event metric tests; squash-merged as `ca6792df9316eb81f424313f6448b36e0cbfc5ca`.
- PR #29: documented a conservative first-v2 time/quality/predicate semantics profile; design only, no v2 implementation or wire-format decision. Exact head `0aa6ba8e8e0f626612cb8159ee0420b91addb125` passed all 18 test/fuzz/benchmark/dependency-audit jobs, CodeQL, and Workflow security; squash-merged as `f90f7c0c0ce765a3f3ef87cfed3c8c5e82480df5`.

- No package release or deployment has been made.

## Next work, in order

1. Expand real-data evaluation across multiple sites/seasons, missing and irregular sampling, and different signal regimes; compare against database-native compression/deadband.
2. Benchmark on larger series and pinned dedicated hardware, including complete timestamp/metadata framing and query workloads.
3. Continue adversarial numeric and binary-format tests, and independently validate serialization vectors.
4. Obtain Bristol's 1990 ISA proceedings paper if possible and cross-check the exact endpoint semantics. The previous-Snapshot oracle now exists; next, extend its test corpus and compare its behavior with vendor-documented CompMin/CompMax/Step/bypass options in separately named modes. Do not merge these policies into the geometry-only baseline.
5. Derive and independently verify the patent crossover/half-E variant using rational-geometry fixtures and a reconstruction proof before implementing it.
6. Build buyer evidence through interviews and a narrow paid evaluation only after technical performance is demonstrated.

## Operating rules

- Be ambitious but evidence-led. No invented customers, demand, performance, accuracy, ROI, certification, patents, or production readiness.
- Run tests and inspect diffs for every code change; report exact failures rather than masking them.
- Preserve compatibility unless a documented migration decision is made.
- The user has authorized routine repository engineering and merging PRs when the exact reviewed head passes all required checks. Do not publish package releases, deploy, or make external commitments without explicit approval.
- The repository rulesets API returned an empty list on 2026-12-18. The classic branch-protection endpoint was not accessible to this GitHub integration, so classic protection could not be independently verified. The repository owner should confirm or configure required checks (`tests`, `CodeQL`, and `Workflow security`), require pull requests and resolved conversations, and disallow force pushes/deletion.
- Keep SampleSieve separate from the user's WPI-173 project.
