# CARE to Compare wind-turbine dataset: benchmark feasibility review

**Review date:** 2026-12-19  
**Decision:** candidate approved for a staged provenance/schema pilot; full benchmark not yet approved.

## Why this dataset matters

The Fraunhofer CARE to Compare collection is a substantially broader industrial validation candidate than the single-site Kelmarsh sample. The latest identified release is Zenodo version 6, DOI [10.5281/zenodo.15846963](https://doi.org/10.5281/zenodo.15846963), published 2025-07-09 and modified 2026-12-18. Its archive is listed as 5.5 GB with MD5 `2547b58c21ac8c242d13232860cf500c`. Zenodo describes 95 datasets from 36 turbines across three wind farms, with 45 anomaly-labelled and 50 normal datasets in this version. The license is Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0).

The source paper reports 10-minute SCADA observations, one year of training data plus 4–98 days of prediction data per dataset, and farm-specific feature counts of 86, 257, and 957. The paper's earlier dataset snapshot reported 44 anomaly and 51 normal datasets; the latest v6 record reports 45/50. Use v6 metadata and verify its actual archive contents before treating counts as fixed.

## Why it is useful for SampleSieve

- Multiple turbines and three farms provide a meaningful cross-asset generalization test.
- 10-minute SCADA creates a different regime from high-frequency vibration data and Kelmarsh power-only samples.
- The collection includes both normal and anomaly-labelled prediction windows, plus point-level turbine status information.
- The dataset can support multi-channel compression tests and a separate, carefully scoped analysis of whether lossy reconstruction changes registered status/event masks.

## Version-specific corrections to account for

The v6 record's change log says v6 corrected the units of `sensor_40` and `sensor_61` in Farm C from bar to hPa and edited event descriptions for events 34, 7, 19, 44, and 47. The v4-to-v5 change log corrected Farm A labels: missing `status_type_id=4` labels were added, event 51 was reclassified as anomalous, and Farm A `status_type_id=5` values were changed to normal because those flags were analysis-derived rather than fixed ground truth. The v6 release must be treated as the pinned source; older snapshots are not interchangeable.

The v6 record also states that Farm A's `status_type_id` values are intended for filtering training data and should be ignored when evaluating prediction-time fault events with CARE-style metrics. Preserve this distinction in any SampleSieve mask study. Do not treat all status labels as uniformly authoritative across farms.

## Material caveats

1. **Do not confuse this with a codec benchmark.** CARE is an anomaly-detection dataset and publishes its own CARE scoring method. SampleSieve must report compression, reconstruction error, exact registered-mask fidelity, and downstream re-thresholding effects separately. It must not claim to beat CARE anomaly-detection methods.
2. **Labels are not uniform ground truth.** The paper says anomaly starts in Farm A were inferred from fault-logbook start timestamps and preceding signal analysis; starts for Farms B/C used data analysis, operator feedback, service reports, and expert knowledge. Event timing precision therefore differs by farm.
3. **Time is anonymized.** Farm B/C timestamps are shifted by years, preserving seasonal consistency but distorting chronological order. Do not infer real calendar dates, cross-farm chronology, or incident timing.
4. **Asset IDs are anonymized.** They can link datasets from the same turbine, but do not reveal real identities or turbine types.
5. **Feature semantics differ by farm.** Farms A/B/C have 86/257/957 features. Many sensor names are anonymized; only selected power, reactive-power, and wind-speed variables remain recognizable. Power and reactive-power features are scaled by rated power. Do not compare unrelated feature indices across farms as if they were the same physical channel.
6. **Status categories require explicit handling.** The paper describes status 0 as normal operation, 2 as idling, and 1/3/4/5 as non-normal operational conditions. Status 2 is nevertheless marked “considered normal” in the paper's status table. Preserve the source's own labels and separately document any alternative mask policy; never silently collapse status categories.
7. **ShareAlike obligations apply.** The dataset is CC BY-SA 4.0. Keep source data out of the repository and artifacts unless redistribution obligations have been reviewed. Attribute the source and license any adapted dataset-derived material compatibly.

## Staged plan

### Stage 1 — metadata and archive inventory (no full extraction)
- Query the Zenodo v6 record metadata and pin record ID, DOI, version, publication/modification dates, license, archive filename, byte size, and published checksum.
- Download only the archive if required for local inventory; verify checksum before reading it.
- List ZIP members without extracting the whole archive; report file count, member names, uncompressed sizes, compression methods, and CRC integrity.
- Do not upload source data or large artifacts to GitHub.

### Stage 2 — schema and representative-file audit
- Inspect all CSV headers and row counts using streaming reads; summarize schemas by farm/feature-count family.
- Identify timestamp, asset, train/test, status, and measurement columns without guessing anonymized feature semantics.
- Check timestamp ordering, duplicates, cadence, missingness, finite numeric values, and train/prediction boundary consistency.
- Verify that linked datasets' anonymized asset IDs are handled as grouped assets and prevent train/test leakage across the same asset.
- Audit anomaly window start/end definitions against the paper; do not invent point-level labels beyond source-provided status/event boundaries.

### Stage 3 — preregistered SampleSieve evaluation
- Freeze a representative stratified sample across farms, normal/anomaly labels, assets, and feature families before tuning.
- Evaluate each numeric channel independently at explicitly stated absolute and range-relative tolerances; retain physical units only where documented.
- Compare against Gorilla, Chimp, Chimp128, zlib(raw float64), and other justified baselines using equivalent precision and complete framing accounting.
- Report byte size, encode/decode time, maximum observed error, and registered-mask exactness separately.
- Compare original status/event masks with registered masks and with masks recomputed from decoded values; report false positives/negatives and event timing in sample indices unless cadence is verified.
- Split by turbine/asset and chronology; do not allow rows from the same asset or adjacent time window to leak between tuning and held-out evaluation.

### Stage 4 — decision gate
Proceed to full evaluation only if the archive checksum, license, schemas, and label semantics are reproducible; a manageable sample can be read without ambiguous feature mapping; and the benchmark protocol is frozen before observing performance. Publish negative results and all exclusions.

## Sources

- Zenodo v6 record: https://doi.org/10.5281/zenodo.15846963
- Dataset paper: Gück, Roelofs, and Faulstich (2024), *CARE to Compare: A Real-World Benchmark Dataset for Early Fault Detection in Wind Turbine Data*, Data 9(12), 138. https://doi.org/10.3390/data9120138
- Open paper text: https://arxiv.org/abs/2404.10320
