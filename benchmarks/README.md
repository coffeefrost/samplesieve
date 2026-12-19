# Benchmark methodology

The synthetic benchmark is a reproducibility and regression harness, not evidence of general performance superiority.

## Run

```bash
python -m pip install -e ".[benchmark]"
python benchmarks/bench.py --repeats 5
```

The optional benchmark extra pins `gorillacompression==1.0.2` and `floatbungler==0.1.2`. The core package CI matrix covers Python 3.11–3.15; the benchmark job currently runs on Python 3.14 because the third-party benchmark dependencies have not yet been validated on Python 3.15. Gorilla is provided by the [Python Gorilla implementation](https://github.com/ghilesmeddour/gorilla-time-series-compression); Chimp and Chimp128 are provided by the Rust-backed [floatbungler project](https://github.com/miikka/floatbungler). The harness verifies exact value round-trips for all three lossless codecs. It compares their encoded payloads against SampleSieve's complete serialized container; the Gorilla framed estimate adds an 8-byte sample count and 1-byte float-format tag, but does not include Python object overhead. Raw float64 and zlib(raw) are also reported.

SampleSieve uses a registered `value >= 80` predicate and verifies exact mask equality and its numeric error bound on every dataset. Gorilla is lossless, so its values can be used to recompute any predicate; the two systems have different guarantees and are not interchangeable. SampleSieve's payload includes its registered mask and metadata.

The benchmark performs two warmups and reports median encode/decode wall-clock times over five trials by default (`--repeats` changes the count). It also reports encoded sizes, isolated-process peak RSS for Gorilla, Chimp, Chimp128, and SampleSieve, SampleSieve's separate Python allocation peak from `tracemalloc`, anchor count, observed numeric error, and exact registered-mask status. RSS is measured in a fresh subprocess per codec and repeated for the configured trial count; the CSV reports median and maximum process peaks. This prevents one codec's allocator state from contaminating another's. The figure includes interpreter and imported-library overhead and should be interpreted as a comparable process peak, not codec-only memory. CI uses the same five-trial protocol. Hosted-runner results remain environment-dependent; for publication-quality results, pin the machine and runtime and repeat the full experiment on dedicated hardware; this CI measurement is still a hosted-runner observation.

## Experimental online encoder metrics

The synthetic benchmark also consumes the experimental `iter_encode_online` iterator incrementally and reports its segment count, anchor count, median iterator-consumption time, and observed samples per second. It does not retain the emitted segments during the timed pass. A separate untimed verification pass checks each segment's sampled-point numeric bound, exact registered predicate mask, contiguous numeric boundaries, and non-overlapping mask coverage.

No online encoded-byte size is reported because `OnlineSegment` has no stable serialization or wire format. The online timing measures Python iterator consumption and segment-object production, not a transport codec, database write, or end-to-end pipeline. It must not be compared to a complete serialized SampleSieve container as if the representations were equivalent.

## Signal shapes

The included deterministic synthetic signals cover smooth, smooth-with-spikes, periodic, random-noise, and rare-spike cases. They are useful for regression and for exposing expected failure modes: noisy inputs can expand, while lossless Gorilla may retain more precision than SampleSieve needs.

## Real-data evidence and next datasets

The first reproducible public-data benchmark has been completed against USGS continuous discharge observations. The bounded sample contains 577 approved observations from one station, one parameter, and one week. The acquisition hashes, benchmark protocol, byte counts, timings, measured errors, and limitations are recorded in [REAL_DATA_RESULTS.md](REAL_DATA_RESULTS.md).

This is a hydrology sample, not industrial customer telemetry. It does not establish a general compression advantage: SampleSieve only beat zlib(raw) by 12 bytes (2.9%) at the loosest tested tolerance and was larger at the tighter tolerances. SampleSieve also encoded more slowly than the tested lossless libraries in that run. Next datasets should broaden station, season, cadence, signal dynamics, and missing/irregular sampling, and should include a relevant database-native compression or deadband baseline.

USGS publishes continuous measurements through the modern [USGS Water Data OGC API](https://api.waterdata.usgs.gov/docs/ogcapi/). Do not build new tooling on legacy WaterServices: USGS schedules its shutdown for 2027-02-22. See [REAL_DATA.md](REAL_DATA.md) for acquisition guardrails.

## Fetching a reproducible USGS sample

The standard-library downloader preserves each raw GeoJSON page, follows the API's pagination links, writes a field-projection CSV, and records SHA-256 hashes and query provenance. It validates the station/parameter identifiers and enforces the USGS three-year continuous-query limit. Optional API credentials are read from the USGS_API_KEY environment variable and are redacted from the manifest.

The query below is the first completed example and is documented in [REAL_DATA_RESULTS.md](REAL_DATA_RESULTS.md). Re-running it should reproduce the same derived CSV hash; raw response hashes can differ because the API includes a volatile response timestamp:

```bash
python benchmarks/fetch_usgs.py \
  --site USGS-01646500 \
  --parameter 00060 \
  --start 2024-01-01 \
  --end 2024-01-07 \
  --output benchmarks/data/usgs-01646500-00060-2024-01
```

The downloader is an acquisition utility. The benchmark loader verifies raw-page hashes and byte counts, checks that the CSV is exactly the documented field projection of those source pages, restricts the current v1 experiment to one time series, validates UTC timestamp coverage, and checks the derived CSV hash before benchmarking. Do not commit downloaded data or generalize the single-site result into an industrial performance claim. See [REAL_DATA.md](REAL_DATA.md) and [REAL_DATA_RESULTS.md](REAL_DATA_RESULTS.md).

## Event-fidelity analysis

The USGS benchmark now measures two distinct ways of preserving a registered
threshold condition at the original observation indices:

1. The stored registered Boolean mask is compared with the predicate evaluated
   on the original values. This should be exact; a mismatch fails the benchmark.
2. The same predicate is applied to the decoded approximate numeric values.
   Its sample-wise and event-level precision/recall/F1 show what a consumer
   would observe if it discarded the exact mask and re-thresholded the
   reconstructed waveform.

A true event is a maximal contiguous run of true samples; one false sample
separates events. Event matches are one-to-one and require at least one shared
original sample index. The report includes confusion counts and sample-wise
precision/recall/F1/accuracy, plus event counts and event precision/recall/F1.
Chronological one-to-one overlap matching is used; the ordered interval sweep
maximizes the number of matched pairs, but does not optimize IoU or assert
semantic equivalence. For matched pairs, onset, offset, and duration errors
are absolute sample-index differences, not elapsed-time values.
The JSON report stores these metrics under each tolerance's
`predicate_fidelity` field; the CSV carries the same object as a JSON string
in its `predicate_fidelity` column.

These are sampled-point classification metrics only. They do not infer what
happened between observations, and they do not establish that a particular
threshold is an operational alarm. Exactness applies only to predicates
registered before encoding. The checked-in unit test also includes a
deterministic one-sample spike where the numeric reconstruction misses the
threshold crossing while the registered mask retains it; this is a designed
mechanism test, not field-performance evidence.

For each one-to-one overlap-matched event pair, the event report also records absolute onset, offset, and duration differences in sample indices, plus temporal intersection-over-union (IoU). Aggregate means are reported across matched pairs, alongside the explicit pair intervals. Unmatched events remain reflected in event precision/recall/F1 and are not assigned fabricated timing errors. These timing values are sample-index offsets, not elapsed seconds; convert them to time only when a verified uniform cadence is available. The deterministic matching policy pairs overlapping runs in chronological order and maximizes the number of one-to-one matches; it does not claim that overlap alone establishes semantic event equivalence.

## Scope still open

Chimp and Chimp128 are included as pinned, implementation-specific lossless baselines. Their package maintainers state that the implementations have not been tested against other implementations, so the harness verifies local exact round-trips but does not claim conformance with the canonical implementations. The first real-world data point and a same-series, common timestamp/value-frame comparison against a separate fixed-deviation previous-Snapshot reference are now available. Broader multi-site and industrial evaluation remains outstanding. The bounded greedy-chord reference is now included in the repository as a small-fixture comparison oracle; it is not a streaming algorithm or canonical Swinging Door Trending. No canonical SDT implementation or compatibility claim has been approved. The source-grounded SDT design/verification research is merged in `SDT_DESIGN.md`; the original Bristol 1990 proceedings paper remains to be retrieved directly, and no canonical compatibility claim is approved. Comparisons still require matching precision budgets, documented sampling assumptions, complete framing costs, and trustworthy data provenance. Do not use either synthetic or single-site results as a product performance claim.

## Chimp and Chimp128 implementation note

The optional benchmark dependency pins `floatbungler==0.1.2`, a Rust-backed Python package providing Gorilla, Chimp, and Chimp128 encoders/decoders. Its maintainers describe it as an educational/reference implementation and explicitly state that the algorithms have not been tested against other implementations. SampleSieve benchmarks these as implementation-specific lossless baselines and verifies exact round-trips locally; this does not establish conformance with the original Chimp reference implementation. See [PyPI project documentation](https://pypi.org/project/floatbungler/) and [source repository](https://github.com/miikka/floatbungler).

## Swinging Door research

A source-grounded research specification is maintained in [SDT_DESIGN.md](SDT_DESIGN.md). It distinguishes Bristol's patent endpoint variants, the 1995 review's shared/offset transitions, and the deployed FactoryTalk/PI Snapshot previous-value archival rule. A separate bounded reference implementation for the previous-Snapshot mode lives in [snapshot_previous.py](snapshot_previous.py), with original-sample archive output and an exact-rational maximum-error verifier. It is research code—not production code, a vendor clone, or a canonical SDT claim. The patent synthetic-crossover variant is not implemented; Bristol's 1990 ISA paper remains unavailable for direct inspection.
