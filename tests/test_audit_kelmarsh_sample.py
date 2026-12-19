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
