import csv
import hashlib

import pytest

from benchmarks.audit_kelmarsh_sample import audit


def test_audit_reports_metadata_without_inventing_ramp_labels(tmp_path):
    source = tmp_path / "sample.csv"
    source.write_text(
        "time,power_mean,power_min,power_max\n"
        "2022-01-01T00:00:00Z,10,8,12\n"
        "2022-01-01T00:10:00Z,11,9,13\n"
        "2022-01-01T00:20:00Z,12,10,14\n",
        encoding="utf-8",
    )
    expected_md5 = hashlib.md5(source.read_bytes()).hexdigest()

    result = audit(source, expected_md5)

    assert result["csv"]["row_count"] == 3
    assert result["csv"]["columns"] == ["time", "power_mean", "power_min", "power_max"]
    assert result["csv"]["numeric_summary"]["power_mean"]["min"] == 10.0
    assert result["csv"]["numeric_summary"]["power_mean"]["max"] == 12.0
    assert result["csv"]["timestamp_candidates"][0]["column"] == "time"
    assert result["csv"]["timestamp_candidates"][0]["strictly_increasing"] is True
    assert result["csv"]["timestamp_candidates"][0]["median_positive_interval_seconds"] == 600.0
    assert "No event or ramp labels are inferred by this audit." in result["interpretation_limits"]
    assert "turbine-versus-site aggregation semantics are not inferred." in result["interpretation_limits"][0]


def test_audit_rejects_source_checksum_mismatch(tmp_path):
    source = tmp_path / "sample.csv"
    source.write_text("time,power\n2022-01-01T00:00:00Z,10\n", encoding="utf-8")

    with pytest.raises(ValueError, match="source MD5 mismatch"):
        audit(source, "0" * 32)


def test_audit_rejects_duplicate_columns(tmp_path):
    source = tmp_path / "sample.csv"
    source.write_text("time,power,power\n2022-01-01T00:00:00Z,10,11\n", encoding="utf-8")
    expected_md5 = hashlib.md5(source.read_bytes()).hexdigest()

    with pytest.raises(ValueError, match="duplicate column"):
        audit(source, expected_md5)


def test_record_metadata_requires_exact_dataset_and_reports_license(tmp_path):
    import json

    from benchmarks.audit_kelmarsh_sample import load_record_metadata

    metadata = tmp_path / "zenodo.json"
    metadata.write_text(json.dumps({
        "id": 15799719,
        "metadata": {
            "doi": "10.5281/zenodo.15799719",
            "title": "Kelmarsh Power Data 2022",
            "license": {"id": "cc-by-4.0", "title": "Creative Commons Attribution 4.0"},
        },
    }), encoding="utf-8")

    result = load_record_metadata(metadata)

    assert result["license_id"] == "cc-by-4.0"
    assert result["license_metadata_present"] is True

    metadata.write_text(json.dumps({
        "id": 1,
        "metadata": {"doi": "10.5281/zenodo.15799719"},
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="record ID"):
        load_record_metadata(metadata)

def test_audit_reports_contiguous_missing_runs_and_shared_missing_rows(tmp_path):
    source = tmp_path / "sample.csv"
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", "power_a", "power_b"])
        writer.writerows([
            ["2022-01-01T00:00:00Z", "1", "2"],
            ["2022-01-01T00:10:00Z", "", ""],
            ["2022-01-01T00:20:00Z", "", ""],
            ["2022-01-01T00:30:00Z", "4", "5"],
            ["2022-01-01T00:40:00Z", "", "6"],
        ])
    expected_md5 = hashlib.md5(source.read_bytes()).hexdigest()

    result = audit(source, expected_md5)
    missing = result["csv"]["missingness_by_column"]

    assert missing["power_a"]["missing_row_count"] == 3
    assert missing["power_a"]["contiguous_run_count"] == 2
    assert missing["power_a"]["max_consecutive_missing_rows"] == 2
    assert missing["power_a"]["first_missing_timestamp"] == "2022-01-01T00:10:00+00:00"
    assert missing["power_a"]["last_missing_timestamp"] == "2022-01-01T00:40:00+00:00"
    assert missing["power_a"]["missing_runs"] == [
        {
            "start_row_1based": 2,
            "end_row_1based": 3,
            "row_count": 2,
            "start_timestamp": "2022-01-01T00:10:00+00:00",
            "end_timestamp": "2022-01-01T00:20:00+00:00",
        },
        {
            "start_row_1based": 5,
            "end_row_1based": 5,
            "row_count": 1,
            "start_timestamp": "2022-01-01T00:40:00+00:00",
            "end_timestamp": "2022-01-01T00:40:00+00:00",
        },
    ]
    assert result["csv"]["shared_missing_rows"] == {
        "columns": ["power_a", "power_b"],
        "any_column_missing_row_count": 3,
        "all_columns_missing_row_count": 2,
        "identical_missing_row_sets": False,
    }

