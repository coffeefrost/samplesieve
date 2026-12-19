"""Inspect CARE v6 farm metadata and recording headers without extracting data.

Run after the publisher checksum and ZIP CRC audit. This is a header and
supporting-metadata pass; it does not scan measurement rows or infer event
labels from status_type_id.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from io import TextIOWrapper
from pathlib import PurePosixPath
from zipfile import ZipFile

from benchmarks.audit_care_archive import EXPECTED_FILES

ROOT = "CARE_To_Compare"
EVENT_METADATA_COLUMNS = {"event_id", "event_label", "event_start", "event_end"}
FEATURE_COLUMNS = {
    "sensor_name", "statistics_type", "description", "unit", "is_angle", "is_counter"
}
RECORDING_METADATA_COLUMNS = {
    "time_stamp", "asset_id", "id", "train_test", "status_type_id"
}


def _read_table(zipped: ZipFile, member: str) -> tuple[list[str], list[dict[str, str]]]:
    with zipped.open(member) as raw:
        stream = TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(stream, delimiter=";")
        if not reader.fieldnames:
            raise ValueError(f"missing CSV header: {member}")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"duplicate CSV header columns: {member}")
        rows = list(reader)
        if any(None in row for row in rows):
            raise ValueError(f"row contains more fields than header: {member}")
        if any(value is None for row in rows for value in row.values()):
            raise ValueError(f"row contains fewer fields than header: {member}")
        return list(reader.fieldnames), rows


def inspect_archive(
    archive_path,
    *,
    expected_files: tuple[str, ...] | list[str] = EXPECTED_FILES,
) -> dict:
    """Summarize event tables, feature metadata, and recording headers."""
    with ZipFile(archive_path) as zipped:
        actual_files = {
            item.filename for item in zipped.infolist() if not item.is_dir()
        }
        expected = set(expected_files)
        if actual_files != expected:
            missing = sorted(expected - actual_files)
            unexpected = sorted(actual_files - expected)
            raise ValueError(
                f"archive member inventory mismatch; missing={missing[:5]}, "
                f"unexpected={unexpected[:5]}"
            )

        farms = {}
        validation_errors = []
        for farm in ("A", "B", "C"):
            prefix = f"{ROOT}/Wind Farm {farm}/"
            event_path = prefix + "event_info.csv"
            feature_path = prefix + "feature_description.csv"
            event_columns, event_rows = _read_table(zipped, event_path)
            feature_columns, feature_rows = _read_table(zipped, feature_path)

            missing_event_columns = sorted(EVENT_METADATA_COLUMNS - set(event_columns))
            asset_column = "asset" if farm == "A" else "asset_id"
            if asset_column not in event_columns:
                missing_event_columns.append(asset_column)
            if missing_event_columns:
                raise ValueError(
                    f"event table missing required columns {missing_event_columns}: {event_path}"
                )
            missing_feature_columns = sorted(FEATURE_COLUMNS - set(feature_columns))
            if missing_feature_columns:
                raise ValueError(
                    f"feature table missing required columns {missing_feature_columns}: {feature_path}"
                )

            event_labels = Counter(
                (row.get("event_label") or "").strip().lower()
                for row in event_rows
            )
            allowed_labels = {"anomaly", "normal"}
            if not event_rows or any(not label for label in event_labels):
                raise ValueError(f"event table contains no rows or blank event_label: {event_path}")
            unexpected_labels = sorted(set(event_labels) - allowed_labels)
            if unexpected_labels:
                validation_errors.append({
                    "farm": farm,
                    "check": "event_label_values",
                    "unexpected_values": unexpected_labels,
                })

            raw_event_ids = [(row.get("event_id") or "").strip() for row in event_rows]
            if any(not value.isdecimal() for value in raw_event_ids):
                raise ValueError(f"event table contains non-integer event_id: {event_path}")
            if len(raw_event_ids) != len(set(raw_event_ids)):
                raise ValueError(f"event table contains duplicate event_id: {event_path}")

            average_sensors = set()
            for row in feature_rows:
                sensor = (row.get("sensor_name") or "").strip()
                stats_value = (row.get("statistics_type") or "").strip()
                stats = {item.strip().lower() for item in stats_value.split(",") if item.strip()}
                if not sensor or not stats:
                    raise ValueError(f"blank sensor_name/statistics_type in {feature_path}")
                if "average" in stats:
                    average_sensors.add(sensor)

            expected_avg_headers = {f"{sensor}_avg" for sensor in average_sensors}
            recording_paths = sorted(
                name for name in actual_files
                if name.startswith(prefix + "datasets/") and name.endswith(".csv")
            )
            header_reports = []
            for member in recording_paths:
                with zipped.open(member) as raw:
                    stream = TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                    header = next(csv.reader(stream, delimiter=";"), None)
                if not header:
                    raise ValueError(f"missing recording header: {member}")
                if len(header) != len(set(header)):
                    raise ValueError(f"duplicate recording header columns: {member}")
                missing_metadata = sorted(RECORDING_METADATA_COLUMNS - set(header))
                average_headers = {name for name in header if name.endswith("_avg")}
                report = {
                    "recording": PurePosixPath(member).name,
                    "column_count": len(header),
                    "average_channel_count": len(average_headers),
                    "missing_metadata_columns": missing_metadata,
                    "average_feature_header_match": average_headers == expected_avg_headers,
                    "missing_average_headers": sorted(expected_avg_headers - average_headers),
                    "unlisted_average_headers": sorted(average_headers - expected_avg_headers),
                }
                header_reports.append(report)
                if missing_metadata:
                    validation_errors.append({
                        "farm": farm,
                        "recording": report["recording"],
                        "check": "required_recording_metadata",
                        "missing_columns": missing_metadata,
                    })
                if average_headers != expected_avg_headers:
                    validation_errors.append({
                        "farm": farm,
                        "recording": report["recording"],
                        "check": "average_feature_header_match",
                        "missing_headers": report["missing_average_headers"],
                        "unlisted_headers": report["unlisted_average_headers"],
                    })

            event_ids = set(raw_event_ids)
            recording_ids = {PurePosixPath(member).stem for member in recording_paths}
            event_ids_without_recording = sorted(event_ids - recording_ids)
            recordings_without_event_row = sorted(recording_ids - event_ids)
            if event_ids_without_recording or recordings_without_event_row:
                validation_errors.append({
                    "farm": farm,
                    "check": "event_recording_coverage",
                    "event_ids_without_recording": event_ids_without_recording,
                    "recordings_without_event_row": recordings_without_event_row,
                })
            if not average_sensors:
                validation_errors.append({
                    "farm": farm,
                    "check": "average_feature_metadata",
                    "message": "No average sensors declared in feature_description.csv",
                })

            farms[farm] = {
                "event_table": {
                    "row_count": len(event_rows),
                    "columns": event_columns,
                    "event_label_counts": dict(sorted(event_labels.items())),
                    "event_ids_without_recording": event_ids_without_recording,
                    "recordings_without_event_row": recordings_without_event_row,
                },
                "feature_description": {
                    "row_count": len(feature_rows),
                    "columns": feature_columns,
                    "average_sensor_count": len(average_sensors),
                    "average_sensor_names": sorted(average_sensors),
                },
                "recording_count": len(recording_paths),
                "recording_headers": header_reports,
                "all_recording_headers_match_average_feature_metadata": all(
                    report["average_feature_header_match"] for report in header_reports
                ),
                "all_recordings_have_required_metadata_columns": all(
                    not report["missing_metadata_columns"] for report in header_reports
                ),
            }

        return {
            "archive": str(archive_path),
            "farm_count": len(farms),
            "recording_count": sum(farm["recording_count"] for farm in farms.values()),
            "validation_error_count": len(validation_errors),
            "validation_errors": validation_errors,
            "farms": farms,
            "interpretation_limits": [
                "This is a header and supporting-metadata inspection, not a measurement-row audit.",
                "No raw sensor measurements are copied into this report.",
                "event_label is event-level ground truth; status_type_id is not substituted for it.",
                "This header-only pass does not inspect timestamp values or infer chronology across files.",
                "Feature names and units remain farm-specific; cross-farm channel equivalence is not inferred.",
            ],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    report = inspect_archive(args.archive)
    from pathlib import Path

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["validation_errors"]:
        raise SystemExit(
            f"CARE schema inspection found {report['validation_error_count']} validation error(s); see {output}"
        )


if __name__ == "__main__":
    main()
