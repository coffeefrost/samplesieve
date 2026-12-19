# CARE to Compare wind-turbine dataset: benchmark feasibility review

**Review date:** 2026-12-19  
**Decision:** candidate approved for a staged provenance/schema pilot; full benchmark not yet approved.

## Why this dataset matters

The Fraunhofer CARE to Compare collection is a substantially broader industrial validation candidate than the single-site Kelmarsh sample. The latest identified release is Zenodo version 6, DOI [10.5281/zenodo.15846963](https://doi.org/10.5281/zenodo.15846963), published 2025-07-09 and modified 2026-12-18. Its archive is listed as 5.5 GB with MD5 `2547b58c21ac8c242d13232860cf500c`. Zenodo describes 95 datasets from 36 turbines across three wind farms, with 45 anomaly-labelled and 50 normal datasets in this version. The license is Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0).

The source paper reports 10-minute SCADA observations, one year of training data plus 4–98 days of prediction data per dataset, and raw file widths of 86, 257, and 957 columns across farms A/B/C. A separate public loader/inventory implementation maps those to 81, 252, and 952 sensor columns across the available summary statistics after excluding timestamp, asset/event IDs, split, and status fields. These are not Avg-only feature counts: the loader metadata explicitly says selecting Avg signals reduces the dimensions, but exact Avg-only counts must be derived from the source feature tables and recording headers. The same implementation inventories 22, 15, and 58 recordings respectively (95 total), plus two top-level README files and six farm-level event/feature tables (103 files total). Treat these counts as a secondary cross-check until the archive itself is audited. The paper's earlier dataset snapshot reported 44 anomaly and 51 normal datasets; the latest v6 record reports 45/50.

## Why it is useful for SampleSieve

- Multiple turbines and three farms provide a meaningful cross-asset generalization test.
- 10-minute SCADA creates a different regime from high-frequency vibration data and Kelmarsh power-only samples.
- The collection includes both normal and anomaly-labelled prediction windows, plus point-level turbine status information. An independent public loader reports semicolon-delimited CSVs and recommends average (Avg) signals; Min, Max, and Std contain known inconsistencies, especially in Farm B. The first SampleSieve benchmark should therefore use documented Avg channels only, and treat summary-statistic channels as a separate data-quality investigation.
- The dataset can support multi-channel compression tests and a separate, carefully scoped analysis of whether lossy reconstruction changes registered status/event masks.

## Version-specific corrections to account for

The v6 record's change log says v6 corrected the units of `sensor_40` and `sensor_61` in Farm C from bar to hPa and edited event descriptions for events 34, 7, 19, 44, and 47. The v4-to-v5 change log corrected Farm A labels: missing `status_type_id=4` labels were added, event 51 was reclassified as anomalous, and Farm A `status_type_id=5` values were changed to normal because those flags were analysis-derived rather than fixed ground truth. The v6 release must be treated as the pinned source; older snapshots are not interchangeable.

The v6 record also states that Farm A's `status_type_id` values are intended for filtering training data and should be ignored when evaluating prediction-time fault events with CARE-style metrics. Preserve this distinction in any SampleSieve mask study. Do not treat all status labels as uniformly authoritative across farms.

## Material caveats

1. **Do not confuse this with a codec benchmark.** CARE is an anomaly-detection dataset and publishes its own CARE scoring method. SampleSieve must report compression, reconstruction error, exact registered-mask fidelity, and downstream re-thresholding effects separately. It must not claim to beat CARE anomaly-detection methods.
2. **Separate event labels from status labels.** `event_label` is the event-level target for whether the prediction section contains an anomaly; `status_type_id` is a timestamp-level operating-state label, primarily useful for training-data filtering. For Farm A, status labels should largely be ignored during prediction-time evaluation because they derive from failure-log information. For Farms B/C, abnormal status timestamps are excluded from parts of CARE pointwise evaluation, while status-0 timestamps inside a labelled anomaly window can still be anomalous ground truth. Never substitute one label field for the other. The paper says anomaly starts in Farm A were inferred from fault-logbook timestamps and preceding signal analysis; starts for Farms B/C used data analysis, operator feedback, service reports, and expert knowledge, so timing precision differs by farm.
3. **Time is anonymized per event file.** Farm B/C timestamps are shifted by years, and the FAQ notes that different event files can have overlapping timestamp ranges because anonymization was applied per file. True chronological order across event files for one asset generally cannot be reconstructed. Do not sort or split separate files as if their timestamps formed one global timeline, and do not infer real calendar dates, cross-farm chronology, or incident timing.
4. **Asset IDs are anonymized.** They can link datasets from the same turbine, but do not reveal real identities or turbine types.
5. **Feature semantics differ by farm.** Farms A/B/C have 86/257/957 features. Many sensor names are anonymized; only selected power, reactive-power, and wind-speed variables remain recognizable. Power and reactive-power features are scaled by rated power. Do not compare unrelated feature indices across farms as if they were the same physical channel.
6. **Status categories require explicit handling.** The paper describes status 0 as normal operation, 2 as idling, and 1/3/4/5 as non-normal operational conditions. Status 2 is nevertheless marked “considered normal” in the paper's status table. Preserve the source's own labels and separately document any alternative mask policy; never silently collapse status categories.
7. **ShareAlike obligations apply.** The dataset is CC BY-SA 4.0. Keep source data out of the repository and artifacts unless redistribution obligations have been reviewed. Attribute the source and license any adapted dataset-derived material compatibly.

## Staged plan

### Stage 1 — metadata and archive inventory (no extraction)
- Query the Zenodo v6 record metadata and pin record ID, DOI, publication/modification dates, license, archive filename, byte size, and published checksum. The Zenodo version-specific API omits a human-facing version field; pin the immutable record ID and DOI instead.
- An opt-in local verifier is implemented at `benchmarks/audit_care_archive.py`. It checks the complete archive MD5, exact 103-member manifest, duplicate/unsafe paths, ZIP CRCs, recording counts by farm, and uncompressed size without extracting the archive. It requires the user to supply the 5.5 GB archive; no automatic download is performed.
- The expected 103 paths are pinned from a separately maintained public loader's v6 metadata manifest and must be checked against the actual archive before this manifest is treated as confirmed. A separate header inspector, `benchmarks/inspect_care_schema.py`, is now implemented with synthetic tests; it compares each farm's event labels, feature-description average signals, and all 95 recording headers without extracting measurement data. It has not yet been run against the publisher archive.
- Do not upload source data or large artifacts to GitHub.

### Stage 2 — schema and representative-file audit
- Inspect all 95 recording headers plus the farm event/feature tables; compare `_avg` header names with the feature-description table and record event-label counts. `benchmarks/inspect_care_schema.py` implements this header/metadata pass. `benchmarks/audit_care_recordings.py` implements the separate row-level pass. It reports timestamp deltas only within each file; it does not claim a globally synchronized timeline.
- Identify timestamp, asset, train/test, status, and measurement columns without guessing anonymized feature semantics.
- Check timestamp ordering, duplicates, cadence, missingness, finite numeric values, and train/prediction boundary consistency.
- Verify that linked datasets' anonymized asset IDs are handled as grouped assets. Respect each file's supplied `train_test` boundary; apply chronological splits only within a file's own sequence. Because event-file timestamps are independently anonymized, do not use cross-file timestamp sorting as a substitute for asset-aware grouping.
- Audit anomaly window start/end definitions against the paper; do not invent point-level labels beyond source-provided status/event boundaries.

### Stage 3 — preregistered SampleSieve evaluation
- Freeze a representative stratified sample across farms, normal/anomaly labels, assets, and feature families before tuning.
- Evaluate each numeric channel independently at explicitly stated absolute and range-relative tolerances; retain physical units only where documented.
- Compare against Gorilla, Chimp, Chimp128, zlib(raw float64), and other justified baselines using equivalent precision and complete framing accounting.
- Report byte size, encode/decode time, maximum observed error, and registered-mask exactness separately.
- Compare original status/event masks with registered masks and with masks recomputed from decoded values; report false positives/negatives and event timing in sample indices unless cadence is verified.
- Hold out assets where the research question requires cross-turbine generalization. Within a recording, preserve the supplied train/prediction split and chronological order; do not claim a global chronological split across separately anonymized event files.

### Stage 4 — decision gate
Proceed to full evaluation only if the archive checksum, license, schemas, and label semantics are reproducible; a manageable sample can be read without ambiguous feature mapping; and the benchmark protocol is frozen before observing performance. Publish negative results and all exclusions.

## Sources

- Zenodo v6 record: https://doi.org/10.5281/zenodo.15846963
- Dataset paper: Gück, Roelofs, and Faulstich (2024), *CARE to Compare: A Real-World Benchmark Dataset for Early Fault Detection in Wind Turbine Data*, Data 9(12), 138. https://doi.org/10.3390/data9120138
- Open paper text: https://arxiv.org/abs/2404.10320
- Independent public v6 loader, file manifest, feature-count interpretation, Avg-channel recommendation, and local verification method (secondary evidence; not the dataset publisher): https://github.com/kokikwbt/predictive-maintenance/tree/main/pdmdata/datasets/care
- CARE2Compare FAQ on event/status label semantics, pointwise evaluation, preprocessing, and per-file timestamp anonymization (secondary interpretation guidance): https://aefdi.github.io/EnergyFaultDetector/care2compare_faq.html
