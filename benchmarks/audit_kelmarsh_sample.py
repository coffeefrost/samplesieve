"""Audit the public Kelmarsh 2022 power-statistics sample without redistributing it.

The report is metadata-only: source checksum, CSV schema, row count, numeric
summaries, and candidate timestamp cadence. It does not assign ramp labels or
claim turbine-level/raw-SCADA semantics.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

EXPECTED_MD5 = "6544c95b80701feec837cb2b88269ab0"
SOURCE_DOI = "10.5281/zenodo.15799719"


def digest(path: Path, algorithm: str) -> str:
    h = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_timestamp(value: str):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def load_record_metadata(path: Path) -> dict:
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("id") != 15799719:
        raise ValueError("Zenodo metadata record ID does not match the expected dataset")
    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError("Zenodo record metadata is missing")
    doi = metadata.get("doi")
    if doi != SOURCE_DOI:
        raise ValueError("Zenodo record DOI does not match the expected dataset")
    license_info = metadata.get("license") or record.get("license")
    rights = metadata.get("rights")
    license_id = license_info.get("id") if isinstance(license_info, dict) else None
    license_title = license_info.get("title") if isinstance(license_info, dict) else None
    if not license_id and isinstance(rights, list) and rights:
        first = rights[0] if isinstance(rights[0], dict) else {}
        license_id = first.get("id")
        license_title = first.get("title")
    return {
        "record_id": record["id"],
        "doi": doi,
        "title": metadata.get("title"),
        "license_id": license_id,
        "license_title": license_title,
        "license_metadata_present": bool(license_id or license_title),
    }


def _contiguous_runs(indices: list[int]) -> list[tuple[int, int]]:
    if not indices:
        return []
    runs = []
    start = previous = indices[0]
    for index in indices[1:]:
        if index != previous + 1:
            runs.append((start, previous))
            start = index
        previous = index
    runs.append((start, previous))
    return runs


def audit(
    path: Path,
    expected_md5: str = EXPECTED_MD5,
    record_metadata_path: Path | None = None,
) -> dict:
    actual_md5 = digest(path, "md5")
    if actual_md5 != expected_md5:
        raise ValueError(f"source MD5 mismatch: expected {expected_md5}, got {actual_md5}")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        if not columns or len(columns) != len(set(columns)):
            raise ValueError("CSV has missing or duplicate column names")

        numeric = {
            name: {"count": 0, "missing": 0, "non_numeric": 0, "min": None, "max": None}
            for name in columns
        }
        timestamp_samples = {name: [] for name in columns}
        timestamp_rows = {name: [] for name in columns}
        missing_row_indices = {name: [] for name in columns}
        timestamp_valid = Counter()
        row_count = 0

        for row in reader:
            row_count += 1
            for name in columns:
                value = (row.get(name) or "").strip()
                if not value:
                    numeric[name]["missing"] += 1
                    missing_row_indices[name].append(row_count - 1)
                parsed_time = parse_timestamp(value) if value else None
                timestamp_rows[name].append(parsed_time)
                if parsed_time is not None:
                    timestamp_valid[name] += 1
                    timestamp_samples[name].append(parsed_time)
                if not value:
                    continue
                try:
                    number = float(value)
                except (TypeError, ValueError, OverflowError):
                    numeric[name]["non_numeric"] += 1
                    continue
                if not math.isfinite(number):
                    numeric[name]["non_numeric"] += 1
                    continue
                item = numeric[name]
                item["count"] += 1
                item["min"] = number if item["min"] is None else min(item["min"], number)
                item["max"] = number if item["max"] is None else max(item["max"], number)

    if row_count == 0:
        raise ValueError("CSV contains no data rows")

    timestamp_candidates = []
    for name, values in timestamp_samples.items():
        valid = timestamp_valid[name]
        if valid < max(1, math.ceil(row_count * 0.95)):
            continue
        awareness = [
            value.tzinfo is not None and value.utcoffset() is not None
            for value in values
        ]
        timezone_consistent = len(set(awareness)) <= 1
        deltas = (
            [(right - left).total_seconds() for left, right in zip(values, values[1:])]
            if timezone_consistent else []
        )
        positive = [delta for delta in deltas if delta > 0]
        sorted_positive = sorted(positive)
        timestamp_candidates.append({
            "column": name,
            "display_name": name if name else "<unnamed>",
            "header_is_blank": not bool(name),
            "valid_timestamp_count": valid,
            "timezone_aware_count": sum(awareness),
            "timezone_consistent": timezone_consistent,
            "strictly_increasing": all(delta > 0 for delta in deltas) if timezone_consistent else None,
            "duplicate_or_reversed_steps": sum(delta <= 0 for delta in deltas) if timezone_consistent else None,
            "first": values[0].isoformat(),
            "last": values[-1].isoformat(),
            "min_positive_interval_seconds": min(positive) if positive else None,
            "median_positive_interval_seconds": (
                sorted_positive[len(sorted_positive) // 2] if sorted_positive else None
            ),
            "max_positive_interval_seconds": max(positive) if positive else None,
            "gap_count_over_10_minutes": sum(delta > 600 for delta in positive) if timezone_consistent else None,
        })

    timestamp_column = (
        timestamp_candidates[0]["column"] if timestamp_candidates else None
    )
    missingness_by_column = {}
    for name, indices in missing_row_indices.items():
        if name in {item["column"] for item in timestamp_candidates} or not indices:
            continue
        runs = _contiguous_runs(indices)
        timestamp_values = timestamp_rows[timestamp_column] if timestamp_column is not None else []
        first_index, last_index = indices[0], indices[-1]
        missingness_by_column[name] = {
            "missing_row_count": len(indices),
            "contiguous_run_count": len(runs),
            "max_consecutive_missing_rows": max(
                (end - start + 1 for start, end in runs), default=0
            ),
            "missing_runs": [
                {
                    "start_row_1based": start + 1,
                    "end_row_1based": end + 1,
                    "row_count": end - start + 1,
                    "start_timestamp": (
                        timestamp_values[start].isoformat()
                        if timestamp_column is not None and timestamp_values[start] is not None else None
                    ),
                    "end_timestamp": (
                        timestamp_values[end].isoformat()
                        if timestamp_column is not None and timestamp_values[end] is not None else None
                    ),
                }
                for start, end in runs
            ],
            "first_missing_timestamp": (
                timestamp_values[first_index].isoformat()
                if timestamp_column is not None and timestamp_values[first_index] is not None else None
            ),
            "last_missing_timestamp": (
                timestamp_values[last_index].isoformat()
                if timestamp_column is not None and timestamp_values[last_index] is not None else None
            ),
        }

    columns_with_missing = list(missingness_by_column)
    missing_sets = [set(missing_row_indices[name]) for name in columns_with_missing]
    shared_missing_rows = {
        "columns": columns_with_missing,
        "any_column_missing_row_count": (
            len(set.union(*missing_sets)) if missing_sets else 0
        ),
        "all_columns_missing_row_count": (
            len(set.intersection(*missing_sets)) if missing_sets else 0
        ),
        "identical_missing_row_sets": (
            all(values == missing_sets[0] for values in missing_sets[1:])
            if missing_sets else True
        ),
    }

    record_metadata = (
        load_record_metadata(record_metadata_path)
        if record_metadata_path is not None else None
    )
    return {
        "source": {
            "doi": SOURCE_DOI,
            "record_metadata": record_metadata,
            "file": path.name,
            "expected_md5": expected_md5,
            "actual_md5": actual_md5,
            "sha256": digest(path, "sha256"),
            "bytes": path.stat().st_size,
            "license_note": (
                "License metadata was not supplied to this audit."
                if record_metadata is None else
                "Record metadata is reported for review; confirm the license terms before reuse."
            ),
        },
        "csv": {
            "row_count": row_count,
            "columns": columns,
            "numeric_summary": {
                name: summary
                for name, summary in numeric.items()
                if name not in {item["column"] for item in timestamp_candidates}
            },
            "timestamp_candidates": timestamp_candidates,
            "missingness_by_column": missingness_by_column,
            "shared_missing_rows": shared_missing_rows,
        },
        "interpretation_limits": [
            "This is a 10-minute power-statistics sample, not raw turbine telemetry; turbine-versus-site aggregation semantics are not inferred.",
            "No event or ramp labels are inferred by this audit.",
            "A 10-minute series cannot support sub-10-minute timing claims.",
            "A candidate timestamp column is not accepted as authoritative until its source semantics are verified.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-md5", default=EXPECTED_MD5)
    parser.add_argument("--record-metadata", type=Path)
    args = parser.parse_args()
    result = audit(args.input, args.expected_md5, args.record_metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "rows": result["csv"]["row_count"],
        "columns": result["csv"]["columns"],
        "timestamp_candidates": result["csv"]["timestamp_candidates"],
        "sha256": result["source"]["sha256"],
    }, indent=2))


if __name__ == "__main__":
    main()
