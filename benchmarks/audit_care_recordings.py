"""Stream-audit CARE v6 recording rows without extracting source files.

This pass reads one recording at a time directly from the ZIP archive. It
reports structural, timestamp, split/status, and documented Avg-channel
quality; it does not assign new fault labels or infer cross-file chronology.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from datetime import datetime
from io import TextIOWrapper
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from benchmarks.audit_care_archive import EXPECTED_FILES
from benchmarks.inspect_care_schema import ROOT, inspect_archive

RECORDING_METADATA_COLUMNS = {
    "time_stamp", "asset_id", "id", "train_test", "status_type_id"
}


def _parse_timestamp(value: str) -> datetime:
    value = value.strip()
    if not value:
        raise ValueError("blank timestamp")
    # ISO-8601 covers the publisher's timestamp representation; do not
    # assign a timezone to the anonymized, timezone-naive source values.
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _audit_recording(zipped: ZipFile, member: str) -> dict:
    with zipped.open(member) as raw:
        stream = TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(stream, delimiter=";")
        header = reader.fieldnames
        if not header:
            raise ValueError(f"missing recording header: {member}")
        if len(header) != len(set(header)):
            raise ValueError(f"duplicate recording header columns: {member}")
        missing_metadata = sorted(RECORDING_METADATA_COLUMNS - set(header))
        if missing_metadata:
            raise ValueError(
                f"recording missing required metadata columns {missing_metadata}: {member}"
            )
        avg_columns = [name for name in header if name.endswith("_avg")]
        if not avg_columns:
            raise ValueError(f"recording has no documented _avg columns: {member}")

        rows = 0
        missing_cells = Counter()
        nonnumeric_cells = Counter()
        nonfinite_cells = Counter()
        finite_min = {}
        finite_max = {}
        train_test_counts = Counter()
        status_counts = Counter()
        asset_counts = Counter()
        timestamp_errors = 0
        duplicate_timestamps = 0
        nonmonotonic_timestamps = 0
        cadence_counts = Counter()
        timestamp_seen = set()
        previous_timestamp = None
        first_timestamp = None
        last_timestamp = None
        malformed_rows = 0
        id_value_counts = Counter()
        train_test_transitions = 0
        previous_train_test = None

        for row in reader:
            rows += 1
            if None in row or any(value is None for value in row.values()):
                malformed_rows += 1
                continue
            for key, counter in (
                ("train_test", train_test_counts),
                ("status_type_id", status_counts),
                ("asset_id", asset_counts),
            ):
                counter[(row.get(key) or "").strip() or "<blank>"] += 1

            # The source id is recording metadata, not assumed to be a unique row key.
            id_value_counts[(row.get("id") or "").strip() or "<blank>"] += 1
            split_value = (row.get("train_test") or "").strip() or "<blank>"
            if previous_train_test is not None and split_value != previous_train_test:
                train_test_transitions += 1
            previous_train_test = split_value

            raw_timestamp = row.get("time_stamp") or ""
            try:
                timestamp = _parse_timestamp(raw_timestamp)
            except (ValueError, OverflowError):
                timestamp_errors += 1
            else:
                if first_timestamp is None:
                    first_timestamp = timestamp
                last_timestamp = timestamp
                if timestamp in timestamp_seen:
                    duplicate_timestamps += 1
                timestamp_seen.add(timestamp)
                if previous_timestamp is not None:
                    delta = (timestamp - previous_timestamp).total_seconds()
                    if delta <= 0:
                        nonmonotonic_timestamps += 1
                    else:
                        cadence_counts[str(int(delta))] += 1
                previous_timestamp = timestamp

            for column in avg_columns:
                value = (row.get(column) or "").strip()
                if not value:
                    missing_cells[column] += 1
                    continue
                try:
                    number = float(value)
                except ValueError:
                    nonnumeric_cells[column] += 1
                    continue
                if not math.isfinite(number):
                    nonfinite_cells[column] += 1
                    continue
                finite_min[column] = min(finite_min.get(column, number), number)
                finite_max[column] = max(finite_max.get(column, number), number)

        if rows == 0:
            raise ValueError(f"recording contains no data rows: {member}")
        if malformed_rows:
            # DictReader exposes short/long rows through None keys/values.
            # Keep the report useful but mark the file invalid for the gate.
            pass

        return {
            "recording": PurePosixPath(member).name,
            "row_count": rows,
            "average_channel_count": len(avg_columns),
            "average_channel_missing_cells": dict(sorted(missing_cells.items())),
            "average_channel_nonnumeric_cells": dict(sorted(nonnumeric_cells.items())),
            "average_channel_nonfinite_cells": dict(sorted(nonfinite_cells.items())),
            "average_channel_finite_min": dict(sorted(finite_min.items())),
            "average_channel_finite_max": dict(sorted(finite_max.items())),
            "train_test_counts": dict(sorted(train_test_counts.items())),
            "train_test_transition_count": train_test_transitions,
            "status_type_id_counts": dict(sorted(status_counts.items())),
            "asset_id_counts": dict(sorted(asset_counts.items())),
            "id_value_counts": dict(sorted(id_value_counts.items())),
            "timestamp_parse_errors": timestamp_errors,
            "duplicate_timestamps": duplicate_timestamps,
            "nonmonotonic_timestamp_steps": nonmonotonic_timestamps,
            "positive_timestamp_delta_seconds": dict(sorted(cadence_counts.items())),
            "first_timestamp": first_timestamp.isoformat() if first_timestamp else None,
            "last_timestamp": last_timestamp.isoformat() if last_timestamp else None,
            "malformed_rows": malformed_rows,
        }


def audit_recordings(
    archive_path,
    *,
    expected_files: tuple[str, ...] | list[str] = EXPECTED_FILES,
) -> dict:
    """Inspect all recording rows, keeping only per-channel counters and extrema."""
    schema = inspect_archive(archive_path, expected_files=expected_files)
    if schema["validation_errors"]:
        raise ValueError(
            f"CARE schema inspection found {schema['validation_error_count']} validation error(s)"
        )

    farms = {}
    with ZipFile(archive_path) as zipped:
        for farm in ("A", "B", "C"):
            prefix = f"{ROOT}/Wind Farm {farm}/datasets/"
            members = sorted(
                name for name in zipped.namelist()
                if name.startswith(prefix) and name.endswith(".csv")
            )
            reports = [_audit_recording(zipped, member) for member in members]
            farm_rows = sum(report["row_count"] for report in reports)
            farms[farm] = {
                "recording_count": len(reports),
                "total_rows": farm_rows,
                "recordings": reports,
                "all_timestamps_parse": all(
                    report["timestamp_parse_errors"] == 0 for report in reports
                ),
                "all_timestamps_strictly_increasing": all(
                    report["duplicate_timestamps"] == 0
                    and report["nonmonotonic_timestamp_steps"] == 0
                    for report in reports
                ),
                "all_rows_well_formed": all(
                    report["malformed_rows"] == 0 for report in reports
                ),
            }

    recordings = [
        report for farm in farms.values() for report in farm["recordings"]
    ]
    return {
        "archive": str(archive_path),
        "recording_count": len(recordings),
        "total_rows": sum(report["row_count"] for report in recordings),
        "farms": farms,
        "interpretation_limits": [
            "Only columns documented as average (_avg) are numerically summarized.",
            "Missing, nonnumeric, and nonfinite values are counted separately.",
            "Timestamp deltas are computed only within each recording; no cross-file chronology is inferred.",
            "Timestamps are not assigned a timezone because the source values are anonymized and timezone-naive.",
            "train_test, status_type_id, and the source id field are reported as supplied; id is not assumed to be a unique row key and no field is rewritten as event ground truth.",
            "This is a data-quality audit, not a compression benchmark or fault detector.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit_recordings(args.archive)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    failed = [
        (farm, recording["recording"])
        for farm, details in report["farms"].items()
        for recording in details["recordings"]
        if recording["timestamp_parse_errors"]
        or recording["duplicate_timestamps"]
        or recording["nonmonotonic_timestamp_steps"]
        or recording["duplicate_row_ids"]
        or recording["malformed_rows"]
    ]
    if failed:
        raise SystemExit(
            f"CARE row audit found structural/timestamp issues in {len(failed)} recording(s); see {args.output}"
        )


if __name__ == "__main__":
    main()
