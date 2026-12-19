# USGS independent-site multi-season benchmark

**Status:** research result; not a production benchmark or superiority claim.

## Dataset and provenance

Source: U.S. Geological Survey (USGS), Water Data APIs, continuous collection. Monitoring location `USGS-01491000` is **CHOPTANK RIVER NEAR GREENSBORO, MD**. Parameter `00060` is discharge, reported in `ft^3/s`.

Both windows contain one USGS time series (`dc4a2ef3522b4193b55cf8ddae499c8a`), 673 approved observations, and 672 intervals of exactly 900 seconds. Each has zero missing values, duplicate timestamps, or out-of-order observations; all qualifiers are null.

| Window (UTC) | Values | Min–max (ft³/s) | Mean | Median | Distinct values |
|---|---:|---:|---:|---:|---:|
| 2024-09-01 to 2024-09-08 | 673 | 4.75–12.5 | 9.269 | 9.87 | 79 |
| 2025-03-01 to 2025-03-08 | 673 | 35.5–129.0 | 56.970 | 40.8 | 56 |

The acquisition workflow preserves the raw GeoJSON page and derived CSV. The benchmark loader independently verifies page checksums and confirms that the CSV is the exact field projection of the raw source data.

| Window | Raw GeoJSON SHA-256 | Derived CSV SHA-256 |
|---|---|---|
| Late summer 2024 | `fe9197583434b08587e9acdefac7e143376b4a408b0d606e304f33222bb0d7bb` | `3bf05e1b546c9a2628f29077ce4ceb8d433751eda2983f3620d2b07f869e8446` |
| Early spring 2025 | `18093c3b1ee2360a9252c4cdacc297655862d35681060645db007ada7f24cc74` | `74b6eaed8dc7f37d4f421a70cd570dc6099dd2a029ec19e5dc328e95f900cbd1` |

**Reproduction:** [GitHub Actions run #577](https://github.com/coffeefrost/samplesieve/actions/runs/50467466667), artifact ID `17301189285`, SHA-256 `8257602f2b33adacfbac10f2930ed9ab225f047d82eca3b216fe96bec6f122c6`. The downloaded ZIP hash was independently recomputed and matched the GitHub artifact digest.

## Benchmark protocol

Run #577 used Python 3.14 on a GitHub-hosted Ubuntu runner, two warmups, and five timed repetitions. The tested implementations were SampleSieve, Gorilla, Chimp, Chimp128, and a separate fixed-deviation previous-Snapshot reference.

The sweep used explicit, station-appropriate research settings:

- Late summer: registered `discharge >= 8` and `discharge >= 10 ft^3/s`; absolute-error tolerances 0.25, 0.5, 0.75, and 1.0 ft³/s.
- Early spring: registered `discharge >= 60` and `discharge >= 90 ft^3/s`; absolute-error tolerances 1, 5, 10, and 20 ft³/s.

These thresholds are experiment settings, not official USGS alarm levels or validated operating thresholds. The initial late-summer 0.1 ft³/s setting was rejected by the stricter exact-rational timestamp verifier (measured error 0.10000000000000053); the sweep was moved to 0.25 ft³/s and above. No verification checks were weakened.

Lossless codecs passed exact round-trip checks. SampleSieve passed its bounded-error verification and all registered masks remained exactly equal to the original predicates at every tested tolerance.

## Timestamped anchor-frame comparison

For the SampleSieve numeric-only encoder and previous-Snapshot reference, both outputs were packed into the same comparison frame: 12-byte header plus 16 bytes per anchor (signed int64 UTC microseconds and float64 value), then zlib-compressed. This is a common timestamp/value anchor frame, not a native database or vendor archive format. It excludes station tags, quality/status, archive indexes, transport envelopes, and storage-engine overhead. Predicate masks are intentionally omitted from this numeric-only comparison.

All sizes below are zlib-compressed common timestamped frame bytes.

| Season | Tolerance (ft³/s) | SampleSieve anchors | Previous-Snapshot anchors | SampleSieve bytes | Previous-Snapshot bytes |
|---|---:|---:|---:|---:|---:|
| Late summer | 0.25 | 172 | 162 | 1,226 | 1,169 |
| Late summer | 0.50 | 38 | 31 | 374 | 292 |
| Late summer | 0.75 | 14 | 14 | 180 | 163 |
| Late summer | 1.00 | 7 | 8 | 104 | 107 |
| Early spring | 1 | 296 | 295 | 1,819 | 1,831 |
| Early spring | 5 | 19 | 20 | 200 | 197 |
| Early spring | 10 | 6 | 5 | 86 | 74 |
| Early spring | 20 | 4 | 4 | 64 | 66 |

**Interpretation:** neither method dominates. SampleSieve is slightly smaller at the loosest late-summer and some early-spring settings; the previous-Snapshot reference is smaller at several other settings. Differences are small and depend on the data and tolerance. SampleSieve's numeric-only encode median ranged from approximately 0.35 to 1.49 ms; the reference ranged from approximately 0.58 to 0.60 ms. These short-run timings are runner-dependent and do not establish throughput or production performance.

The benchmark also reports raw float64 and zlib(raw) value-only sizes, plus Gorilla/Chimp/Chimp128 payload sizes. Those are not complete timestamped records and do not include the same metadata/mask semantics as the SampleSieve container; they must not be presented as an apples-to-apples end-to-end storage comparison.

## Event fidelity: a critical distinction

The registered predicate masks were exact for every tested tolerance. That guarantee is separate from applying a new threshold to the lossy reconstructed numeric waveform.

The latter sometimes missed contiguous events:

| Season / threshold | Tolerance sweep (ft³/s) | Decoded-waveform event recall |
|---|---|---|
| Late summer, >= 8 | 0.25 / 0.5 / 0.75 / 1.0 | 1.00 / 1.00 / 1.00 / 1.00 |
| Late summer, >= 10 | 0.25 / 0.5 / 0.75 / 1.0 | 0.70 / 0.40 / 0.30 / 0.20 |
| Early spring, >= 60 | 1 / 5 / 10 / 20 | 1.00 / 1.00 / 1.00 / 1.00 |
| Early spring, >= 90 | 1 / 5 / 10 / 20 | 1.00 / 1.00 / 0.50 / 0.50 |

Event recall counts one-to-one overlaps of contiguous runs at original sample indices. It does not claim anything about events between observations. This result reinforces the product boundary: consumers who need exact detection for a known predicate must query the registered mask, not re-threshold the reconstructed waveform.

## Conclusions and limits

1. The acquisition and provenance pipeline now handles a second USGS site and two separate seasons with strict approval, missingness, ordering, cadence, and hash checks.
2. The codec comparison is reproducible and passes the configured exact-round-trip, numeric-error, timestamped-error, and registered-mask checks.
3. There is no consistent storage or timing winner in this small experiment. SampleSieve does not demonstrate general codec superiority here.
4. Exact registered masks preserve declared predicates; thresholding the lossy waveform can miss events, sometimes substantially.
5. This remains one public hydrology site, one parameter, two seven-day windows, and 1,346 observations. It is not industrial telemetry validation, a production end-to-end storage benchmark, evidence of customer demand, or a paid-ROI result.

Next research should add genuinely independent sites and datasets, define timestamp/quality framing consistently across all codecs, and test customer-relevant workloads before any commercial claim.
