# NASA IMS representative codec pilot — results

## Status and scope

The current-head acquisition/benchmark workflow completed successfully on commit
`fbe1fd3c0e35288fa19fc1f89a7bc1999c6f9ae6` (run
[50471145835](https://github.com/coffeefrost/samplesieve/actions/runs/50471145835)).
The uploaded artifact contains the source manifest, structural audit, and benchmark
CSV/JSON; it does not contain raw vibration snapshots.

Source archive: NASA Open Data `https://data.nasa.gov/docs/legacy/IMS.zip`  
Archive SHA-256: `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2`

This is a representative pilot, not a full archive-wide codec run: first, middle,
and last snapshots from each experiment, every channel in those snapshots. That
is 48 channel series and 144 series/tolerance result rows. Each snapshot remains
independent. Channel identity is column index only; no physical sensor mapping is
inferred. Filename timestamps remain timezone-unspecified.

## Structural audit

All nine representative snapshots passed the expected 20,480-row shape, expected
8/4/4 columns per experiment, numeric parsing, and finite-value checks. The
complete filename inventory found no duplicate timestamp names or non-timestamped
files.

The source README discrepancy remains unresolved and is explicitly preserved:
the third archive member `3rd_test.rar` extracts to a folder named `4th_test`
with 6,324 timestamped snapshots ending 2004-04-18 02:42:55; the README says
4,448 files ending April 4. The first two experiments match their README counts
(2,156 and 984). This is not silently normalized.

## Codec protocol

Compared raw float64, zlib(raw float64), Gorilla, Chimp, Chimp128, and SampleSieve.
SampleSieve was tested at 0.1%, 1%, and 5% of each selected channel's observed
range. These are sensitivity settings, not engineering error budgets or alarm
limits. Lossless codec outputs were checked for exact round-trip. SampleSieve's
reported sampled-point error bound passed all 144 rows.

The compressed SampleSieve container was compared with zlib-compressed raw
float64 as a practical byte baseline. These are codec/container byte counts,
not a complete timestamped telemetry storage format or a common database
envelope.

## Results

Across the 48 rows at each tolerance:

| SampleSieve tolerance | Median SampleSieve/zlib(raw) size ratio | Rows smaller than zlib(raw) | Median SampleSieve encode | Median SampleSieve decode |
|---|---:|---:|---:|---:|
| 0.1% of channel range | 2.192× | 0/48 | 109.04 ms | 13.41 ms |
| 1% of channel range | 1.999× | 0/48 | 107.76 ms | 12.21 ms |
| 5% of channel range | 1.360× | 1/48 | 104.49 ms | 8.52 ms |

At 5%, SampleSieve's compressed container was smaller than the zlib-compressed
Chimp128 payload in 38/48 rows (median ratio 0.924×); at 1% it was smaller in
1/48, and at 0.1% in 0/48. This is a sensitivity-dependent trade-off, not a
general compression win. The lossless Chimp128 path was much faster in this
environment: its median encode/decode times were about 1.02/0.97 ms, compared
with roughly 104–109/8.5–13.4 ms for SampleSieve. Timing is a small three-repeat
pilot on one hosted runner, not a production throughput claim.

## Interpretation

- The sampled-point error-bound implementation passed this pilot's 144 checks.
- At the two tighter settings, SampleSieve did not beat zlib(raw) on size in any
  sampled row. At the loosest setting, it did so in only one row.
- Looser tolerance improved SampleSieve's size, but it remained substantially
  slower than the lossless Chimp128 baseline in this test.
- These data do not support a blanket claim that SampleSieve is smaller or faster
  than established lossless codecs. Its potential value must be evaluated against
  a specific application's acceptable error, query/event semantics, and total
  storage/compute costs.
- Registered predicate masks and event-detection fidelity were not benchmarked:
  authoritative per-channel alarm thresholds and event labels were not supplied.
- No conclusion is made about physical sensor identities, bearing failure
  prediction, production ingest, or end-to-end telemetry storage.

## Reproduction

Run the `NASA IMS acquisition audit` workflow from this PR. It downloads the
public source archive, validates the ZIP, extracts the nested experiments in an
ephemeral runner, performs the structural audit and representative pilot, and
uploads only small provenance/structure/results reports. The raw vibration
files are not committed or uploaded.
