#!/usr/bin/env python3
"""Download a bounded USGS continuous-data sample with provenance.

Uses the modern USGS Water Data OGC API. No third-party dependencies.
Never commits API credentials to the output manifest.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timedelta, timezone
import statistics
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items"
API_HOST = "api.waterdata.usgs.gov"
USER_AGENT = "SampleSieve-research-benchmark/0.1 (public reproducibility workflow)"
MAX_PAGE_BYTES = 50 * 1024 * 1024
MAX_PAGES = 1000
MAX_FEATURES = 1_000_000
PAGE_SIZE = 10_000


class _OfficialHostRedirectHandler(HTTPRedirectHandler):
    """Reject redirects that could leak an optional API key off the USGS host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        if (
            parsed.scheme != "https"
            or parsed.hostname != API_HOST
            or parsed.port not in (None, 443)
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("USGS redirect must remain on the official HTTPS API host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = build_opener(_OfficialHostRedirectHandler())


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from exc


def _within_three_years(start: date, end: date) -> bool:
    if end < start:
        return False
    year = start.year + 3
    try:
        limit = start.replace(year=year)
    except ValueError:  # February 29
        limit = start.replace(year=year, day=28)
    return end <= limit


def _safe_next_url(url: str, api_key: str | None) -> str:
    parsed = urlparse(url)
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(
            "USGS pagination link must remain on the official HTTPS API host"
        ) from exc
    if (
        parsed.scheme != "https"
        or parsed.hostname != API_HOST
        or port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("USGS pagination link must remain on the official HTTPS API host")
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if api_key and "api_key" not in query:
        query["api_key"] = api_key
    return urlunparse(parsed._replace(query=urlencode(query)))


def _fetch(url: str) -> bytes:
    request = Request(url, headers={"Accept": "application/geo+json", "User-Agent": USER_AGENT})
    for attempt in range(5):
        try:
            with _OPENER.open(request, timeout=60) as response:
                body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                raise ValueError(f"USGS response exceeds {MAX_PAGE_BYTES} bytes")
            return body
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise
            retry_after = exc.headers.get("Retry-After")
            delay = min(float(retry_after), 60.0) if retry_after and retry_after.isdigit() else min(2 ** attempt, 30)
            time.sleep(delay)
        except (URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 30))
    raise RuntimeError("USGS request retry loop exhausted")


def _redact_url(url: str) -> str:
    parsed = urlparse(url)
    query = [(key, "REDACTED" if key.lower() in {"api_key", "key", "token"} else value)
             for key, value in parse_qsl(parsed.query, keep_blank_values=True)]
    return urlunparse(parsed._replace(query=urlencode(query)))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(
    site: str, parameter: str, start: date, end: date, output: Path,
    time_series_id: str | None = None,
) -> dict:
    if not site.startswith("USGS-") or not site[5:].isdigit():
        raise ValueError("site must look like USGS-01646500")
    if len(parameter) != 5 or not parameter.isdigit():
        raise ValueError("parameter code must contain exactly five digits")
    if time_series_id is not None and (not isinstance(time_series_id, str) or not time_series_id.strip()):
        raise ValueError("time_series_id must be a non-empty string when provided")
    if not _within_three_years(start, end):
        raise ValueError("USGS continuous queries must cover no more than three years")
    if output.exists():
        raise FileExistsError(f"output path already exists: {output}")
    output.mkdir(parents=True)

    api_key = os.environ.get("USGS_API_KEY")
    params = {
        "f": "json",
        "limit": str(PAGE_SIZE),
        "monitoring_location_id": site,
        "parameter_code": parameter,
        "datetime": f"{start.isoformat()}/{end.isoformat()}",
    }
    if api_key:
        params["api_key"] = api_key
    current_url = BASE + "?" + urlencode(params)
    raw_dir = output / "raw-pages"
    raw_dir.mkdir()
    pages: list[dict] = []
    timestamps_by_series: dict[str, list[int]] = {}
    last_timestamp_by_series: dict[str, int] = {}
    series_observation_counts: dict[str, int] = {}
    source_observation_count = 0
    out_of_order_count = 0
    missing_values = 0
    observation_count = 0
    units: set[str] = set()
    approval_counts: dict[str, int] = {}
    qualifier_counts: dict[str, int] = {}
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    csv_path = output / "observations.csv"
    columns = [
        "time", "value", "unit_of_measure", "monitoring_location_id",
        "parameter_code", "time_series_id", "approval_status", "qualifier",
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as csv_handle:
        writer = csv.DictWriter(csv_handle, fieldnames=columns)
        writer.writeheader()
        for page_number in range(1, MAX_PAGES + 1):
            body = _fetch(current_url)
            page_name = f"page-{page_number:04d}.geojson"
            (raw_dir / page_name).write_bytes(body)
            digest = hashlib.sha256(body).hexdigest()
            try:
                document = json.loads(body)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"USGS page {page_number} is not valid JSON") from exc
            if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
                raise ValueError(f"USGS page {page_number} is not a GeoJSON FeatureCollection")
            page_features = document["features"]
            if source_observation_count + len(page_features) > MAX_FEATURES:
                raise ValueError(f"dataset exceeds maximum {MAX_FEATURES} observations")
            for feature in page_features:
                if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
                    raise ValueError(f"USGS page {page_number} contains a malformed feature")
                properties = feature["properties"]
                if properties.get("monitoring_location_id") != site:
                    raise ValueError("USGS response contains an unexpected monitoring location")
                if properties.get("parameter_code") != parameter:
                    raise ValueError("USGS response contains an unexpected parameter code")
                series_id_value = properties.get("time_series_id")
                if not isinstance(series_id_value, str) or not series_id_value.strip():
                    raise ValueError(
                        "USGS observation must include a non-empty time_series_id"
                    )
                series_id = series_id_value
                source_observation_count += 1
                series_observation_counts[series_id] = series_observation_counts.get(series_id, 0) + 1
                if time_series_id is not None and series_id != time_series_id:
                    continue
                try:
                    timestamp = datetime.fromisoformat(
                        str(properties["time"]).replace("Z", "+00:00")
                    )
                except ValueError as exc:
                    raise ValueError("USGS observation has an invalid timestamp") from exc
                if timestamp.tzinfo is None:
                    raise ValueError("USGS observation timestamp must include a timezone")
                utc_timestamp = timestamp.astimezone(timezone.utc)
                delta = utc_timestamp - epoch
                timestamp_us = (
                    (delta.days * 86400 + delta.seconds) * 1_000_000
                    + delta.microseconds
                )
                previous = last_timestamp_by_series.get(series_id)
                if previous is not None and timestamp_us < previous:
                    out_of_order_count += 1
                last_timestamp_by_series[series_id] = timestamp_us
                timestamps_by_series.setdefault(series_id, []).append(timestamp_us)
                if properties.get("value") is None:
                    missing_values += 1
                if properties.get("unit_of_measure") is not None:
                    units.add(str(properties["unit_of_measure"]))
                approval = json.dumps(properties.get("approval_status"), sort_keys=True)
                approval_counts[approval] = approval_counts.get(approval, 0) + 1
                qualifier = json.dumps(properties.get("qualifier"), sort_keys=True)
                qualifier_counts[qualifier] = qualifier_counts.get(qualifier, 0) + 1
                writer.writerow({key: properties.get(key) for key in columns})
                observation_count += 1
            pages.append({
                "file": f"raw-pages/{page_name}",
                "sha256": digest,
                "bytes": len(body),
                "features": len(page_features),
                "request_url": _redact_url(current_url),
            })
            next_links = [link.get("href") for link in document.get("links", [])
                          if link.get("rel") == "next" and link.get("href")]
            if not next_links:
                break
            current_url = _safe_next_url(next_links[0], api_key)
        else:
            raise ValueError(f"USGS pagination exceeded maximum {MAX_PAGES} pages")

    if time_series_id is not None and observation_count == 0:
        raise ValueError(f"requested time series {time_series_id!r} has no observations in this query")

    interval_us: list[int] = []
    duplicates = 0
    first_timestamp_us = None
    last_timestamp_us = None
    for series_values in timestamps_by_series.values():
        series_values.sort()
        if series_values:
            series_min = series_values[0]
            series_max = series_values[-1]
            first_timestamp_us = (
                series_min if first_timestamp_us is None
                else min(first_timestamp_us, series_min)
            )
            last_timestamp_us = (
                series_max if last_timestamp_us is None
                else max(last_timestamp_us, series_max)
            )
        for previous, current in zip(series_values, series_values[1:]):
            if current == previous:
                duplicates += 1
            else:
                interval_us.append(current - previous)
    first_timestamp = (
        (epoch + timedelta(microseconds=first_timestamp_us)).isoformat()
        if first_timestamp_us is not None else None
    )
    last_timestamp = (
        (epoch + timedelta(microseconds=last_timestamp_us)).isoformat()
        if last_timestamp_us is not None else None
    )
    sampling_intervals = {
        "count": len(interval_us),
        "minimum_seconds": min(interval_us) / 1_000_000 if interval_us else None,
        "median_seconds": statistics.median(interval_us) / 1_000_000 if interval_us else None,
        "maximum_seconds": max(interval_us) / 1_000_000 if interval_us else None,
    }
    csv_hash = _sha256_file(csv_path)
    manifest = {
        "dataset": "USGS Water Data API continuous observations",
        "source_url": "https://api.waterdata.usgs.gov/",
        "collection": "continuous",
        "query": {
            "monitoring_location_id": site,
            "parameter_code": parameter,
            "datetime": f"{start.isoformat()}/{end.isoformat()}",
            "limit": PAGE_SIZE,
        },
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "pages": pages,
        "observation_count": observation_count,
        "source_observation_count": source_observation_count,
        "time_series_observation_counts": dict(sorted(series_observation_counts.items())),
        "selected_time_series_id": time_series_id,
        "missing_value_count": missing_values,
        "duplicate_time_series_timestamp_count": duplicates,
        "out_of_order_observation_count_in_api_response": out_of_order_count,
        "timestamp_coverage_utc": {
            "first": first_timestamp,
            "last": last_timestamp,
        },
        "sampling_interval_seconds": sampling_intervals,
        "unit_of_measure_values": sorted(units),
        "approval_status_counts": approval_counts,
        "qualifier_counts": qualifier_counts,
        "derived_csv": {"file": "observations.csv", "sha256": csv_hash},
        "license": "U.S. Government work; public domain",
        "attribution": "Source: U.S. Geological Survey (USGS), Water Data APIs.",
        "preprocessing": (
            "Raw GeoJSON response pages are preserved byte-for-byte. CSV is a direct "
            "field projection; null values and qualifier/approval fields are retained. "
            "No interpolation, deduplication, resampling, or quality-flag filtering is applied."
        ),
    }
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, help="USGS monitoring location, e.g. USGS-01646500")
    parser.add_argument("--parameter", required=True, help="Five-digit USGS parameter code, e.g. 00060")
    parser.add_argument("--start", required=True, type=_parse_date, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, type=_parse_date, help="End date (YYYY-MM-DD)")
    parser.add_argument("--time-series-id", help="Optional exact USGS time_series_id; raw pages retain all returned series")
    parser.add_argument("--output", required=True, type=Path, help="New output directory; must not exist")
    args = parser.parse_args()
    manifest = download(args.site, args.parameter, args.start, args.end, args.output, args.time_series_id)
    print(json.dumps({
        "output": str(args.output),
        "observations": manifest["observation_count"],
        "pages": len(manifest["pages"]),
        "missing_values": manifest["missing_value_count"],
        "duplicates": manifest["duplicate_time_series_timestamp_count"],
    }, indent=2))


if __name__ == "__main__":
    main()
