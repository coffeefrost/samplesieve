#!/usr/bin/env python3
"""Fail-closed structural audit for one USGS continuous time series."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


def audit(manifest_path: Path) -> dict:
    manifest_path = manifest_path.resolve()
    root = manifest_path.parent
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    counts = document.get("time_series_observation_counts")
    if not isinstance(counts, dict) or len(counts) != 1:
        errors.append("expected exactly one time series in the unfiltered source response")
        counts = counts if isinstance(counts, dict) else {}
    if any(not isinstance(key, str) or not key.strip() for key in counts):
        errors.append("time-series metadata contains an invalid identifier")

    source_count = document.get("source_observation_count")
    observation_count = document.get("observation_count")
    if not isinstance(source_count, int) or source_count <= 0:
        errors.append("source_observation_count must be a positive integer")
    if not isinstance(observation_count, int) or observation_count <= 0:
        errors.append("observation_count must be a positive integer")
    if isinstance(source_count, int) and isinstance(observation_count, int):
        if sum(counts.values()) != source_count:
            errors.append("per-series counts do not sum to source_observation_count")
        if len(counts) == 1 and observation_count != source_count:
            errors.append("single-series observation_count differs from source count")

    selected = document.get("selected_time_series_id")
    if selected is not None and (len(counts) != 1 or selected not in counts):
        errors.append("selected_time_series_id does not identify the sole returned series")

    if document.get("missing_value_count") != 0:
        errors.append("missing values are present")
    if document.get("duplicate_time_series_timestamp_count") != 0:
        errors.append("duplicate timestamps are present")
    if document.get("out_of_order_observation_count_in_api_response") != 0:
        errors.append("out-of-order observations are present")

    approval_counts = document.get("approval_status_counts")
    if not isinstance(approval_counts, dict) or approval_counts != {'"Approved"': observation_count}:
        errors.append("every observation must have an explicit Approved status")

    units = document.get("unit_of_measure_values")
    if not isinstance(units, list) or len(units) != 1 or not isinstance(units[0], str) or not units[0]:
        errors.append("expected exactly one non-empty unit of measure")

    coverage = document.get("timestamp_coverage_utc")
    if not isinstance(coverage, dict) or not coverage.get("first") or not coverage.get("last"):
        errors.append("timestamp coverage is missing")
    intervals = document.get("sampling_interval_seconds")
    if not isinstance(intervals, dict) or not isinstance(intervals.get("count"), int) or intervals["count"] <= 0:
        errors.append("sampling interval statistics are missing")

    pages = document.get("pages")
    if not isinstance(pages, list) or not pages:
        errors.append("raw response page provenance is missing")
        pages = []
    verified_pages = 0
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("file"), str):
            errors.append("malformed raw-page provenance entry")
            continue
        raw_path = (root / page["file"]).resolve()
        if root not in raw_path.parents or not raw_path.is_file():
            errors.append(f"raw response page is missing or escapes output directory: {page['file']}")
            continue
        digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        if digest != page.get("sha256"):
            errors.append(f"raw response page hash mismatch: {page['file']}")
        else:
            verified_pages += 1

    derived = document.get("derived_csv")
    if not isinstance(derived, dict) or derived.get("file") != "observations.csv":
        errors.append("derived observations CSV provenance is missing")
    else:
        csv_path = root / "observations.csv"
        if not csv_path.is_file():
            errors.append("derived observations CSV is missing")
        elif hashlib.sha256(csv_path.read_bytes()).hexdigest() != derived.get("sha256"):
            errors.append("derived observations CSV hash mismatch")

    if errors:
        raise ValueError("; ".join(errors))

    return {
        "status": "eligible_single_series_sample",
        "site": document["query"]["monitoring_location_id"],
        "parameter": document["query"]["parameter_code"],
        "time_window": document["query"]["datetime"],
        "time_series_id": next(iter(counts)),
        "observations": observation_count,
        "unit": units[0],
        "sampling_interval_seconds": intervals,
        "timestamp_coverage_utc": coverage,
        "approval_status_counts": document.get("approval_status_counts", {}),
        "qualifier_counts": document.get("qualifier_counts", {}),
        "raw_pages_verified": verified_pages,
        "csv_sha256": derived["sha256"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="manifest.json from benchmarks/fetch_usgs.py")
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.manifest), indent=2, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"USGS sample rejected: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
