# First USGS real-data benchmark

**Status:** first reproducible real-data benchmark completed; experimental evidence only.  
**Acquisition and benchmark run:** [GitHub Actions #50239940527](https://github.com/coffeefrost/samplesieve/actions/runs/50239940527)  
**Artifact:** `samplesieve-usgs-sample-50239940527`, artifact ID `17200649480` (GitHub retention through 2027-01-17).  
**Runtime:** Python 3.14.11, Linux `7.0.0-1024-azure-x86_64-with-glibc2.43`.  
**Libraries:** `gorillacompression==1.0.2`, `floatbungler==0.1.2`.  
**Timing protocol:** two warmups, five timed repetitions, medians.

## Source and dataset

Source: U.S. Geological Survey (USGS), Water Data APIs, modern OGC API continuous collection.

- Monitoring location: `USGS-01646500`
- Parameter: `00060` (discharge)
- Requested interval: `2024-01-01/2024-01-07`
- Unit: `ft^3/s`
- Observations: 577
- Timestamp coverage: 2024-01-01 00:00 UTC through 2024-01-07 00:00 UTC
- Sampling cadence: every 900 seconds (15 minutes), 576 intervals
- Missing values: 0
- Duplicate timestamps: 0
- Out-of-order observations in API response: 0
- Approval status: all 577 observations `Approved`
- Qualifier: null on all 577 observations
- Distinct numeric values: 68
- Value range: 4,850–9,730 ft^3/s
- Mean: 6,857.123 ft^3/s; median: 6,660 ft^3/s

The CSV is a direct projection of the API properties. No interpolation, deduplication, resampling, or quality-flag filtering was applied. Raw GeoJSON was preserved and checked against the manifest before benchmarking.

### Provenance hashes

- Derived CSV SHA-256: `0e7fc69bf3cfcabd7f3a4fe1f8a9df00e3a0ac130a2ab4b5f1f586d6d216831d`
- Raw GeoJSON page SHA-256 for benchmark run #50239940527: `b84a9417414d1fec33a63485ba83680996f391c46d6ed1584a33360e893ea6ae`
- Canonical GeoJSON SHA-256 after removing only the volatile top-level API response `timeStamp` and serializing JSON with sorted keys: `a0f840f83feb5f84043cdfb73f34413e6f82c682b978d5a694f71c044eecb378`

Four independent acquisitions returned the same 577 observation features and the same derived CSV hash. Their raw-page hashes differed because the top-level response timestamp changed; after removing that response-only field, the canonical GeoJSON hash was identical. This is why both the raw-response hash and canonical data hash are recorded.

## Benchmark method

The same 577 numeric samples were passed to Gorilla, Chimp, Chimp128, and SampleSieve. Gorilla/Chimp/Chimp128 were checked for exact local round trips. SampleSieve was checked with `verify()` against the source values and with two explicitly registered masks:

- `discharge_ge_8000`: 151 true samples
- `discharge_ge_9000`: 68 true samples

These are experiment thresholds, not claims that USGS or a hydrologist defines them as official alarm thresholds.

SampleSieve tolerance was swept over 10, 25, 50, and 100 ft^3/s. Its guarantee is a maximum absolute error at the original sampled indices, not between samples. The masks are exact only for the predicates registered before encoding.

## What the byte counts include and exclude

These are value-codec measurements, not complete timestamped telemetry-record measurements. The current SampleSieve v1 container stores numeric sample anchors, predicate metadata, and registered predicate masks; it does **not** store observation timestamps, station or time-series identifiers, units, approval/qualifier fields, database indexes, transport envelopes, or storage-engine metadata. The raw float64, zlib(raw), Gorilla, Chimp, and Chimp128 comparisons likewise encode the numeric value sequence only (with the explicitly noted Gorilla framing estimate). Consequently, these byte counts cannot be interpreted as end-to-end database, historian, network, or per-observation storage costs. A fair timestamped comparison requires a defined record schema and identical timestamp/metadata treatment for every codec.

## Storage results

All sizes are bytes. The raw float64 input is 4,616 bytes; zlib(raw) is 408 bytes. Lossless codec payloads are constant across the SampleSieve tolerance sweep.

| SampleSieve tolerance (ft^3/s) | Anchors | Observed max error | SampleSieve container | zlib(SampleSieve) | zlib(raw) | zlib(Gorilla framed estimate) | zlib(Chimp payload) | zlib(Chimp128 payload) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 291 | 6.667 | 4,947 | 1,015 | 408 | 434 | 548 | 719 |
| 25 | 283 | 23.333 | 4,819 | 986 | 408 | 434 | 548 | 719 |
| 50 | 228 | 50.000 | 3,939 | 847 | 408 | 434 | 548 | 719 |
| 100 | 63 | 100.000 | 1,299 | 396 | 408 | 434 | 548 | 719 |

For context, the uncompressed Gorilla values payload was 433 bytes with a 442-byte framing estimate; Chimp was 567 bytes and Chimp128 was 1,071 bytes. The zlib(Gorilla) estimate compresses the Gorilla payload and adds the same 9 framing bytes used by the synthetic benchmark. Chimp and Chimp128 zlib sizes are compressed payload lengths. These are reference-library payload comparisons, not complete database or transport records.

**Interpretation:** at the loosest tested tolerance (100 ft^3/s), zlib(SampleSieve) was 396 bytes versus 408 bytes for zlib(raw), a 12-byte or 2.9% reduction. At tolerances 10, 25, and 50, zlib(SampleSieve) was larger than zlib(raw). This one short hydrology series does not demonstrate a robust storage advantage. The result is a small, tolerance-dependent tradeoff, not a commercial performance claim.

## Timing results

Milliseconds; medians from five trials on the listed GitHub-hosted runner.

| Codec / tolerance | Encode median (ms) | Decode median (ms) |
|---|---:|---:|
| Gorilla (lossless) | 0.647 | 0.764 |
| Chimp (lossless) | 0.013 | 0.023 |
| Chimp128 (lossless) | 0.022 | 0.030 |
| SampleSieve, tolerance 10 | 2.081 | 0.342 |
| SampleSieve, tolerance 25 | 2.084 | 0.341 |
| SampleSieve, tolerance 50 | 2.034 | 0.302 |
| SampleSieve, tolerance 100 | 1.519 | 0.170 |

SampleSieve encoded more slowly than all three tested lossless libraries. Its decode was faster than Gorilla in this run but slower than Chimp and Chimp128. The input is small, timings are runner-dependent, and these measurements do not include database ingestion, network transfer, query workloads, or production framing. No memory advantage was measured.

## Conclusions and limits

1. The acquisition path works against the current USGS OGC API and preserves raw pages, request metadata, approval/qualifier information, and checksums.
2. The SampleSieve numeric error check passed at all four tolerances; both registered masks were exact at all four tolerances.
3. This series compresses extremely well with generic zlib. SampleSieve only beat zlib(raw) at the loosest tested tolerance, and then by 12 bytes.
4. SampleSieve's encode time remains a clear weakness versus these lossless libraries in this small-data experiment.
5. This is public hydrologic telemetry, not industrial customer data. One station, one parameter, and one week cannot establish general performance, demand, ROI, production readiness, or superiority over historian-native compression/deadband.
6. The comparison is not guarantee-equivalent: SampleSieve is lossy within a sampled absolute-error bound and preserves only registered masks; the other codecs are tested as lossless numeric codecs.

## Reproduction

The acquisition and benchmark are automated by [`.github/workflows/usgs-real-data.yml`](../.github/workflows/usgs-real-data.yml). From GitHub Actions, run **USGS real-data acquisition** with the documented inputs. The workflow downloads the raw API response, validates it, runs [`bench_usgs.py`](bench_usgs.py), and uploads the manifest, raw pages, CSV, and benchmark outputs.

Next evidence priorities: multiple sites and seasons, different hydrologic regimes, missing/irregular observations, independent benchmark reproduction, and comparisons with database-native compression/deadband on a relevant target workload.
