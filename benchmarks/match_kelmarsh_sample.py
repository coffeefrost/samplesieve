"""Compare the public 2022 Kelmarsh statistics sample with turbine exports.

Only comparison counts and error summaries are emitted; no measurement values
are written to the report. A complete match is evidence of row-level identity
with that turbine export, not proof of the sample's broader provenance.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import zipfile
from datetime import datetime
from pathlib import Path

from benchmarks.audit_kelmarsh_source import _inspect_csv_member

EXPECTED_SAMPLE_MD5 = "6544c95b80701feec837cb2b88269ab0"
TIMESTAMP_SAMPLE_COLUMN = ""
TIMESTAMP_TURBINE_COLUMN = "# Date and time"
VALUE_COLUMNS = (
    "Power (kW)",
    "Power, Standard deviation (kW)",
    "Power, Minimum (kW)",
    "Power, Maximum (kW)",
)


def digest(path: Path) -> str:
    value = hashlib.md5()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def normalize_timestamp(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    raw = value.strip()
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return raw


def parse_number(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def load_sample(path: Path) -> list[dict[str, str]]:
    if digest(path) != EXPECTED_SAMPLE_MD5:
        raise ValueError("small-sample MD5 does not match the pinned public source")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {TIMESTAMP_SAMPLE_COLUMN, *VALUE_COLUMNS}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError("small sample is missing expected timestamp or power-statistic columns")
        return list(reader)


def compare_rows(
    sample_rows: list[dict[str, str]],
    turbine_rows,
    tolerance: float,
) -> dict:
    field_stats = {
        name: {
            "paired_numeric": 0,
            "both_missing": 0,
            "sample_missing_turbine_present": 0,
            "turbine_missing_sample_present": 0,
            "missingness_mismatch": 0,
            "non_numeric": 0,
            "exact_matches": 0,
            "within_tolerance_matches": 0,
            "max_absolute_difference": 0.0,
        }
        for name in VALUE_COLUMNS
    }
    timestamp_matches = 0
    timestamp_mismatches = 0
    row_matches = 0
    observed_row_matches = 0
    sample_observed_rows = 0
    sample_all_blank_turbine_all_present_rows = 0
    turbine_count = 0

    for index, turbine in enumerate(turbine_rows):
        turbine_count += 1
        if index >= len(sample_rows):
            continue
        sample = sample_rows[index]
        sample_timestamp = normalize_timestamp(sample.get(TIMESTAMP_SAMPLE_COLUMN))
        turbine_timestamp = normalize_timestamp(turbine.get(TIMESTAMP_TURBINE_COLUMN))
        # Two absent timestamps are not evidence of row identity.
        timestamp_ok = (
            sample_timestamp is not None
            and turbine_timestamp is not None
            and sample_timestamp == turbine_timestamp
        )
        timestamp_matches += int(timestamp_ok)
        timestamp_mismatches += int(not timestamp_ok)
        all_values_ok = True
        observed_values_ok = True
        sample_all_fields_blank = True
        turbine_all_fields_present = True

        for name in VALUE_COLUMNS:
            raw_left = sample.get(name)
            raw_right = turbine.get(name)
            left_blank = raw_left is None or not raw_left.strip()
            right_blank = raw_right is None or not raw_right.strip()
            sample_all_fields_blank = sample_all_fields_blank and left_blank
            turbine_all_fields_present = turbine_all_fields_present and not right_blank
            stats = field_stats[name]
            if left_blank and right_blank:
                stats["both_missing"] += 1
                continue
            if left_blank:
                stats["sample_missing_turbine_present"] += 1
                stats["missingness_mismatch"] += 1
                all_values_ok = False
                continue
            if right_blank:
                stats["turbine_missing_sample_present"] += 1
                stats["missingness_mismatch"] += 1
                all_values_ok = False
                observed_values_ok = False
                continue
            left = parse_number(raw_left)
            right = parse_number(raw_right)
            if left is None or right is None:
                stats["non_numeric"] += 1
                all_values_ok = False
                observed_values_ok = False
                continue
            stats["paired_numeric"] += 1
            difference = abs(left - right)
            stats["max_absolute_difference"] = max(
                stats["max_absolute_difference"], difference
            )
            stats["exact_matches"] += int(difference == 0.0)
            close = difference <= tolerance
            stats["within_tolerance_matches"] += int(close)
            all_values_ok = all_values_ok and close
            observed_values_ok = observed_values_ok and close

        sample_has_observed_value = not sample_all_fields_blank
        row_matches += int(timestamp_ok and all_values_ok)
        sample_observed_rows += int(sample_has_observed_value)
        observed_row_matches += int(
            timestamp_ok and sample_has_observed_value and observed_values_ok
        )
        sample_all_blank_turbine_all_present_rows += int(
            sample_all_fields_blank and turbine_all_fields_present
        )

    sample_count = len(sample_rows)
    complete = (
        sample_count == turbine_count
        and timestamp_mismatches == 0
        and row_matches == sample_count
        and all(stats["missingness_mismatch"] == 0 for stats in field_stats.values())
    )
    observed_values_match = (
        sample_count == turbine_count
        and timestamp_mismatches == 0
        and sample_observed_rows > 0
        and observed_row_matches == sample_observed_rows
        and all(
            stats["turbine_missing_sample_present"] == 0
            and stats["non_numeric"] == 0
            for stats in field_stats.values()
        )
    )
    return {
        "sample_rows": sample_count,
        "turbine_rows_compared": turbine_count,
        "row_count_equal": sample_count == turbine_count,
        "timestamp_matches": timestamp_matches,
        "timestamp_mismatches": timestamp_mismatches,
        "complete_row_matches": row_matches,
        "complete_match_within_tolerance": complete,
        "sample_observed_rows": sample_observed_rows,
        "observed_row_matches": observed_row_matches,
        "observed_values_match_within_tolerance": observed_values_match,
        "sample_all_blank_turbine_all_present_rows": sample_all_blank_turbine_all_present_rows,
        "fields": field_stats,
    }


def iter_turbine_rows(archive: zipfile.ZipFile, member: zipfile.ZipInfo):
    schema = _inspect_csv_member(archive, member)
    with archive.open(member) as binary:
        text = io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")
        for _ in range(schema["header_line_number"] - 1):
            next(text, None)
        delimiter = { "comma": ",", "semicolon": ";", "tab": "\t" }[schema["delimiter"]]
        reader = csv.DictReader(text, delimiter=delimiter)
        if reader.fieldnames != schema["columns"]:
            raise ValueError(f"{member.filename}: header changed between schema and data pass")
        yield from reader


def audit(archive_path: Path, sample_path: Path, tolerance: float = 1e-6) -> dict:
    if tolerance < 0 or not math.isfinite(tolerance):
        raise ValueError("tolerance must be finite and non-negative")
    sample_rows = load_sample(sample_path)
    candidates = []
    with zipfile.ZipFile(archive_path) as archive:
        turbine_members = [
            member for member in archive.infolist()
            if not member.is_dir()
            and member.filename.rsplit("/", 1)[-1].startswith("Turbine_Data_")
            and member.filename.lower().endswith(".csv")
        ]
        if not turbine_members:
            raise ValueError("archive contains no Turbine_Data CSV members")
        for member in sorted(turbine_members, key=lambda item: item.filename):
            candidates.append({
                "member": member.filename,
                **compare_rows(
                    sample_rows,
                    iter_turbine_rows(archive, member),
                    tolerance,
                ),
            })
    return {
        "sample": {
            "file": sample_path.name,
            "md5": EXPECTED_SAMPLE_MD5,
            "row_count": len(sample_rows),
        },
        "comparison": {
            "absolute_tolerance_kw": tolerance,
            "compared_columns": list(VALUE_COLUMNS),
            "timestamp_columns": {
                "sample": TIMESTAMP_SAMPLE_COLUMN,
                "turbine": TIMESTAMP_TURBINE_COLUMN,
            },
            "candidates": candidates,
        },
        "interpretation_limits": [
            "A complete row match identifies the matching turbine export as the numerical source of the sample rows; it does not prove how the sample was selected or described by its publisher.",
            "An observed-values match permits sample blanks where the candidate export has values; it does not explain why the sample omitted those values.",
            "A non-match does not prove site aggregation; other source releases, transformations, rounding, or timestamp semantics may explain differences.",
            "This comparison is limited to the four published 10-minute power statistics and does not create event labels or validate sub-10-minute behavior.",
            "No raw measurement values are copied into this report.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tolerance", type=float, default=1e-6)
    args = parser.parse_args()
    result = audit(args.archive, args.sample, args.tolerance)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "sample_rows": result["sample"]["row_count"],
        "candidates": [
            {
                "member": item["member"],
                "rows_compared": item["turbine_rows_compared"],
                "row_matches": item["complete_row_matches"],
                "sample_observed_rows": item["sample_observed_rows"],
                "observed_row_matches": item["observed_row_matches"],
                "observed_values_match": item["observed_values_match_within_tolerance"],
                "complete_match": item["complete_match_within_tolerance"],
            }
            for item in result["comparison"]["candidates"]
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
