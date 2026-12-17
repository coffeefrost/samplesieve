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

## Signal shapes

The included deterministic synthetic signals cover smooth, smooth-with-spikes, periodic, random-noise, and rare-spike cases. They are useful for regression and for exposing expected failure modes: noisy inputs can expand, while lossless Gorilla may retain more precision than SampleSieve needs.

## Real-world data candidates

A suitable next dataset is USGS continuous streamflow and gage-height observations from the modern [USGS Water Data OGC API](https://api.waterdata.usgs.gov/docs/ogcapi/). The API exposes a continuous observations collection and paginated item endpoint. USGS states the data are U.S. Government work in the public domain and requests attribution. See [benchmarks/REAL_DATA.md](REAL_DATA.md) for the acquisition manifest and guardrails. Do not build new tooling on legacy WaterServices: USGS schedules its shutdown for 2027-02-22.

## Fetching a reproducible USGS sample

The standard-library downloader preserves each raw GeoJSON page, follows the API's pagination links, writes a field-projection CSV, and records SHA-256 hashes and query provenance. It validates the station/parameter identifiers and enforces the USGS three-year continuous-query limit. Optional API credentials are read from the USGS_API_KEY environment variable and are redacted from the manifest.

Example (the station/parameter pair is documented by USGS as a current continuous discharge series; this specific date-range query still needs to be executed and validated):

```bash
python benchmarks/fetch_usgs.py \
  --site USGS-01646500 \
  --parameter 00060 \
  --start 2024-01-01 \
  --end 2024-01-07 \
  --output benchmarks/data/usgs-01646500-00060-2024-01
```

The downloader is an acquisition utility, not a benchmark result. Do not add downloaded data or claim real-data performance until the retrieval, manifest, preprocessing, and checksum have been reviewed. See [REAL_DATA.md](REAL_DATA.md).

## Independent greedy-chord reference

A small, deliberately conservative reference implementation is available in
[`greedy_chord.py`](greedy_chord.py), with correctness tests in
[`tests/test_greedy_chord.py`](../tests/test_greedy_chord.py). It greedily tests
each candidate endpoint by checking every sample against the proposed
piecewise-linear chord. It is an auditable sampled-point max-absolute-error
baseline, not a canonical Swinging Door implementation and not a streaming
algorithm. Its nested candidate/sample scans have cubic worst-case work, so
the helper caps inputs at 512 samples and enforces a comparison budget. It is
for tiny reference fixtures only; do not compare its speed against optimized
production codecs or use it for large datasets.

This is an intentional intermediate research step: establish a simple
independent correctness oracle before implementing an optimized slope-envelope
algorithm. A true Swinging Door implementation still needs its own formal
semantics, boundary-case proofs, and property tests.

## Scope still open

Chimp and Chimp128 are now included as pinned, implementation-specific lossless baselines. Their package maintainers explicitly state that the implementations have not been tested against other implementations, so the harness verifies local exact round-trips but does not claim conformance with the canonical implementations. A canonical independently implemented bounded-error Swing/Swinging Door baseline and a retrieved, validated real-world telemetry dataset remain outstanding. The small greedy-chord reference is not a substitute. Those comparisons require matching precision budgets, documented sampling assumptions, and data provenance. Do not use the synthetic table as a product performance claim.

## Chimp and Chimp128 implementation note

The optional benchmark dependency pins `floatbungler==0.1.2`, a Rust-backed Python package providing Gorilla, Chimp, and Chimp128 encoders/decoders. Its maintainers describe it as an educational/reference implementation and explicitly state that the algorithms have not been tested against other implementations. SampleSieve benchmarks these as implementation-specific lossless baselines and verifies exact round-trips locally; this does not establish conformance with the original Chimp reference implementation. See [PyPI project documentation](https://pypi.org/project/floatbungler/) and [source repository](https://github.com/miikka/floatbungler).
