# Benchmark methodology

The synthetic benchmark is a reproducibility and regression harness, not evidence of general performance superiority.

## Run

```bash
python -m pip install -e ".[benchmark]"
python benchmarks/bench.py --repeats 5
```

The optional benchmark extra pins `gorillacompression==1.0.2` and `floatbungler==0.1.2`. Gorilla is provided by the [Python Gorilla implementation](https://github.com/ghilesmeddour/gorilla-time-series-compression); Chimp and Chimp128 are provided by the Rust-backed [floatbungler project](https://github.com/miikka/floatbungler). The harness verifies exact value round-trips for all three lossless codecs. It compares their encoded payloads against SampleSieve's complete serialized container; the Gorilla framed estimate adds an 8-byte sample count and 1-byte float-format tag, but does not include Python object overhead. Raw float64 and zlib(raw) are also reported.

SampleSieve uses a registered `value >= 80` predicate and verifies exact mask equality and its numeric error bound on every dataset. Gorilla is lossless, so its values can be used to recompute any predicate; the two systems have different guarantees and are not interchangeable. SampleSieve's payload includes its registered mask and metadata.

The benchmark performs two warmups and reports median encode/decode wall-clock times over five trials by default (`--repeats` changes the count). It also reports encoded sizes, SampleSieve's Python allocation peak from `tracemalloc`, anchor count, observed numeric error, and exact registered-mask status. CI uses the same five-trial protocol. Hosted-runner results remain environment-dependent; for publication-quality results, pin the machine and runtime, report medians and dispersion, and measure process RSS as well as Python allocations.

## Signal shapes

The included deterministic synthetic signals cover smooth, smooth-with-spikes, periodic, random-noise, and rare-spike cases. They are useful for regression and for exposing expected failure modes: noisy inputs can expand, while lossless Gorilla may retain more precision than SampleSieve needs.

## Real-world data candidates

A suitable next dataset is USGS instantaneous streamflow and gage-height data. The [USGS Instantaneous Values API](https://waterservices.usgs.gov/docs/instantaneous-values/instantaneous-values-details/) documents site, parameter, and date-range queries; USGS states that USGS-authored or produced data are generally public domain and asks users to credit the agency ([USGS data licensing](https://www.usgs.gov/data-management/data-licensing)). Any adopted sample must still record the exact query, retrieval date, parameter codes, qualifiers, missing-value handling, and checksum.

## Scope still open

Chimp and Chimp128 are now included as pinned, implementation-specific lossless baselines. Their package maintainers explicitly state that the implementations have not been tested against other implementations, so the harness verifies local exact round-trips but does not claim conformance with the canonical implementations. A separately implemented bounded-error Swing/Swinging Door baseline and licensed real-world telemetry datasets remain outstanding. Those comparisons require matching precision budgets, documented sampling assumptions, and data provenance. Do not use the synthetic table as a product performance claim.

## Chimp and Chimp128 implementation note

The optional benchmark dependency pins `floatbungler==0.1.2`, a Rust-backed Python package providing Gorilla, Chimp, and Chimp128 encoders/decoders. Its maintainers describe it as an educational/reference implementation and explicitly state that the algorithms have not been tested against other implementations. SampleSieve benchmarks these as implementation-specific lossless baselines and verifies exact round-trips locally; this does not establish conformance with the original Chimp reference implementation. See [PyPI project documentation](https://pypi.org/project/floatbungler/) and [source repository](https://github.com/miikka/floatbungler).
