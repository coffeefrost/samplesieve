# Kelmarsh 2022 sample provenance audit

**Status:** reproducible source comparison and corrected full-archive matcher report completed successfully in [GitHub Actions run 50476987115](https://github.com/coffeefrost/samplesieve/actions/runs/50476987115).  
**Scope:** determine whether the public 10-minute Kelmarsh power-statistics sample numerically matches one of the six 2022 turbine exports. This is a source-provenance audit, not a codec benchmark or event-labeling exercise.

## Sources

- Full Kelmarsh dataset, v4: [Zenodo record 16807551](https://zenodo.org/records/16807551), DOI [10.5281/zenodo.16807551](https://doi.org/10.5281/zenodo.16807551), CC BY 4.0. The 2022 archive is listed as 485.6 MB with published MD5 `b695d2b21cd5a236b2e690e0a43df5ab`.
- Sample: [Zenodo record 15799719](https://zenodo.org/records/15799719), DOI [10.5281/zenodo.15799719](https://doi.org/10.5281/zenodo.15799719), CC BY 4.0. File: `km_scada_sample_2022.csv`, 4.8 MB, published MD5 `6544c95b80701feec837cb2b88269ab0`.
- The full dataset description identifies six Senvion MM92 turbines and separately lists turbine SCADA, site substation/PMU, and site grid-meter data. The sample description says it contains one year of 10-minute mean, standard deviation, maximum, and minimum power production at Kelmarsh, but does not identify the aggregation level.

## Sample structure and missingness

The checksum-pinned sample audit verified:

- 52,560 rows, covering 2022 at a regular 10-minute cadence.
- A blank timestamp header; timestamps are timezone-naive.
- Four statistic columns: `Power (kW)`, `Power, Standard deviation (kW)`, `Power, Minimum (kW)`, and `Power, Maximum (kW)`.
- Each statistic has 52,010 numeric values and 550 missing values. There are no non-numeric values or timestamp cadence gaps.

The 550 missing values occur at exactly the same 550 rows in all four statistic columns. They form nine contiguous missing intervals:

| Start | End | 10-minute records |
|---|---|---:|
| 2022-05-23 10:40 | 2022-05-23 12:20 | 11 |
| 2022-06-06 10:30 | 2022-06-06 16:20 | 36 |
| 2022-06-07 06:50 | 2022-06-07 07:30 | 5 |
| 2022-06-07 10:00 | 2022-06-07 15:10 | 32 |
| 2022-06-20 10:00 | 2022-06-21 09:20 | 141 |
| 2022-09-01 07:50 | 2022-09-01 12:10 | 27 |
| 2022-09-08 08:10 | 2022-09-10 08:50 | 293 |
| 2022-10-10 10:20 | 2022-10-10 10:40 | 3 |
| 2022-10-31 13:30 | 2022-10-31 13:40 | 2 |

The longest missing interval is 293 consecutive 10-minute records. The reason these rows are blank in the sample is not established. The comparison shows that the corresponding turbine-1 export has values at those timestamps, so this missingness is specific to the sample file rather than an absence of the same values in that candidate export.

## Six-turbine comparison

The archive inventory passed the published archive checksum checks, ZIP CRC validation, and CSV schema inspection. It found 12 CSV files: six turbine exports with 303 columns each and six status exports with 11 columns each. The turbine exports contain the same four power-statistic columns and `# Date and time` timestamps.

The first complete row-level comparison is recorded in [GitHub Actions run 50475476690](https://github.com/coffeefrost/samplesieve/actions/runs/50475476690). At a maximum absolute tolerance of `1e-6 kW`:

- All 52,560 timestamps align with the six turbine exports.
- Every one of the sample's 52,010 nonblank values in each of the four statistic columns matches turbine 1.
- Mean-power maximum absolute difference: approximately `4.55e-13 kW`.
- Standard-deviation maximum absolute difference: approximately `1.14e-13 kW`.
- Minimum and maximum power statistics match exactly.
- Turbines 2–6 show no comparable numerical agreement.

This is strong evidence that the sample's observed values were derived from turbine 1. It is not proof of the publisher's selection process, complete file identity, or the reason for the sample's 550 all-statistics-blank rows. The sample must not be described as a site aggregate based on its broad “Kelmarsh Wind Farm” description.

The matcher was subsequently tightened so all-blank sample rows do not inflate observed-row match counts. The corrected full-archive output in [run 50476987115](https://github.com/coffeefrost/samplesieve/actions/runs/50476987115) confirms 52,010 observed sample rows and 52,010 observed-row matches for turbine 1; the remaining 550 rows are all-statistics blank in the sample while turbine 1 has all four values. The candidate's strict complete/missingness match remains false, as it should. Turbines 2–6 do not have comparable observed-value matches. The matcher reports observed sample rows separately from strict missingness identity, records missingness direction, rejects absent timestamps as evidence of row identity, and emits only counts and error summaries—never raw measurement values.

## Interpretation limits and next work

1. This audit covers four 10-minute power statistics only. It does not establish raw telemetry, high-frequency behavior, or sub-10-minute event timing.
2. It does not assign ramp labels or benchmark compression performance.
3. Greenbyte mapping signal ID 5 remains ambiguous: its manufacturer description says “Actual value of active power”, while the mapping lists unit `kWh`. The turbine export's `Power (kW)` field does not by itself resolve the mapping semantics.

   A separately published, independent analysis of the same 2022 turbine-1 source also records this exact mapping/header discrepancy and provisionally treats the measurement column as 10-minute mean kW. Its author reports an energy cross-check of 5,160,034 kWh from available power samples versus 5,165,695 kWh in the status-file header (about -0.11%). This is useful corroborating analysis, not an authoritative unit definition or a complete energy reconciliation; it does not resolve signal ID 5. See the [independent analysis README](https://github.com/abufanasa-dotcom/wind-turbine-performance#data-quality-and-screening).
4. Before ramp benchmarking, preserve missing intervals and suspect-value flags, inspect signal onset and signal mapping, and preregister the ramp definition.
5. Do not use the 2023–2024 turbine exports without the separately deposited keep-first reconstruction and independent validation; the 2026 provenance audit reports severe overlapping-block defects in those years. Never use keep-last deduplication for those files.

## Reproduction

From the repository root, with the public source files downloaded from the cited Zenodo records:

```bash
python benchmarks/audit_kelmarsh_source.py \
  --archive Kelmarsh_SCADA_2022_4457.zip \
  --mapping Kelmarsh_WT_dataSignalMapping.csv \
  --static Kelmarsh_WT_static.csv \
  --record-metadata zenodo-record-metadata.json \
  --output kelmarsh-source-audit/source-inventory.json

python -m benchmarks.match_kelmarsh_sample \
  --archive Kelmarsh_SCADA_2022_4457.zip \
  --sample km_scada_sample_2022.csv \
  --output kelmarsh-source-audit/sample-turbine-match.json
```

The small-sample metadata and missingness audit can be run independently:

```bash
python benchmarks/audit_kelmarsh_sample.py \
  --input km_scada_sample_2022.csv \
  --record-metadata sample-record-metadata.json \
  --output kelmarsh-audit/metadata-audit.json
```
