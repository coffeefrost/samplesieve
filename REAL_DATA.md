# Real telemetry benchmark dataset protocol

## Candidate source

USGS Water Data APIs — modern OGC API, continuous observations:

- API landing page: https://api.waterdata.usgs.gov/
- OGC API documentation: https://api.waterdata.usgs.gov/docs/ogcapi/
- Continuous collection: https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous
- Continuous items: https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items

USGS describes continuous measurements as automated sensor observations, often at fixed 15-minute intervals, with actual cadence and delivery varying by monitoring location. USGS data is U.S. Government work in the public domain; preserve agency attribution and follow API usage guidance.

## Migration warning

Do not use legacy waterservices.usgs.gov for new tooling. USGS states that legacy WaterServices is scheduled to shut down on **2027-02-22**. New benchmark acquisition must use api.waterdata.usgs.gov.

## Candidate station and parameter

USGS station **USGS-01646500** (Potomac River near Washington, DC, Little Falls Pumping Station) provides continuous discharge parameter **00060**. The modern OGC API query has now been executed successfully for a bounded January 2024 interval. See the [USGS station record](https://waterdata.usgs.gov/usa/nwis/uv?site_no=01646500) and the [first real-data benchmark report](REAL_DATA_RESULTS.md).

## Dataset selection protocol

The first real sample has been acquired and benchmarked; its results and provenance are recorded in [REAL_DATA_RESULTS.md](REAL_DATA_RESULTS.md). Before adding further samples:

1. Select one monitoring location and one numeric parameter with adequate coverage.
2. Confirm the continuous collection queryables and actual response schema.
3. Choose a bounded time range and follow every API-provided next-page link; never assume one page is complete.
4. Save the unmodified response as the raw source artifact.
5. Record exact request URL/parameters, retrieval timestamp (UTC), page count, API metadata, station, parameter code, unit, time range, and observation count.
6. Preserve source timestamps, qualifiers, approval status, and quality flags. Do not silently discard flagged or missing values.
7. Define preprocessing explicitly; keep raw and cleaned files separate.
8. Compute SHA-256 for every raw artifact and include it in the manifest.
9. Include attribution and source URL in derived CSV and reports.
10. Re-run the query and compare hashes or publish a documented content-difference report before updating results.
11. Validate the raw page checksums and derived CSV checksum against the manifest before any benchmark run.

## Required manifest

- Source agency and API name
- API collection and endpoint
- Exact query parameters (redact credentials; never commit API keys)
- Retrieval timestamp in UTC
- Monitoring location ID and metadata
- Parameter code, name, unit, and qualifier/statistic definitions
- First/last timestamps and sampling-interval distribution
- Raw observation count, missing values, duplicate timestamps, and flagged observations
- Preprocessing script/version and every exclusion/conversion rule
- SHA-256 of raw and derived files
- Public-domain/license statement and attribution text

## Evaluation guardrails

- This is public hydrologic sensor data, not industrial customer telemetry.
- One site/parameter is not representative of all industrial workloads.
- Compare algorithms on identical timestamps and values.
- For irregular sampling, do not silently replace time with sample index in a time-aware algorithm.
- Report gaps and qualifiers; do not interpolate across missing periods unless that is a separate declared experiment.
- Publish the exact query and preprocessing code with every result.
- No ROI or compression claim is valid until the full pipeline has run and been independently checked.
