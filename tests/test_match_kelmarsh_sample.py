import csv
import hashlib
import zipfile

from benchmarks.match_kelmarsh_sample import VALUE_COLUMNS, audit


def test_match_audit_identifies_exact_turbine_row_match(tmp_path, monkeypatch):
    import benchmarks.match_kelmarsh_sample as module

    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    headers = ["", *VALUE_COLUMNS]
    rows = [
        ["2022-01-01 00:00:00", "10", "1", "8", "12"],
        ["2022-01-01 00:10:00", "11", "1.5", "9", "13"],
    ]
    with sample.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)
    monkeypatch.setattr(module, "EXPECTED_SAMPLE_MD5", hashlib.md5(sample.read_bytes()).hexdigest())

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            turbine.name,
            "# export note\n# export note\n"
            + ",".join(["# Date and time", *VALUE_COLUMNS]) + "\n"
            + "\n".join(",".join(row) for row in rows) + "\n",
        )

    result = audit(archive, sample)
    candidate = result["comparison"]["candidates"][0]
    assert candidate["complete_match_within_tolerance"] is True
    assert candidate["timestamp_matches"] == 2
    assert candidate["complete_row_matches"] == 2
    assert candidate["fields"]["Power (kW)"]["exact_matches"] == 2


def test_match_audit_does_not_call_nonmatch_aggregation(tmp_path, monkeypatch):
    import benchmarks.match_kelmarsh_sample as module

    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    with sample.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", *VALUE_COLUMNS])
        writer.writerow(["2022-01-01 00:00:00", "10", "1", "8", "12"])
    monkeypatch.setattr(module, "EXPECTED_SAMPLE_MD5", hashlib.md5(sample.read_bytes()).hexdigest())

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            turbine.name,
            "# export note\n"
            + ",".join(["# Date and time", *VALUE_COLUMNS]) + "\n"
            + "2022-01-01 00:00:00,9,1,7,11\n",
        )

    result = audit(archive, sample)
    candidate = result["comparison"]["candidates"][0]
    assert candidate["complete_match_within_tolerance"] is False
    assert "does not prove site aggregation" in result["interpretation_limits"][1]


def test_match_audit_detects_extra_turbine_rows(tmp_path, monkeypatch):
    import benchmarks.match_kelmarsh_sample as module

    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    with sample.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", *VALUE_COLUMNS])
        writer.writerow(["2022-01-01 00:00:00", "10", "1", "8", "12"])
    monkeypatch.setattr(module, "EXPECTED_SAMPLE_MD5", hashlib.md5(sample.read_bytes()).hexdigest())

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            turbine.name,
            "# export note\\n"
            + ",".join(["# Date and time", *VALUE_COLUMNS]) + "\\n"
            + "2022-01-01 00:00:00,10,1,8,12\\n"
            + "2022-01-01 00:10:00,11,1,9,13\\n",
        )

    result = audit(archive, sample)
    candidate = result["comparison"]["candidates"][0]
    assert candidate["row_count_equal"] is False
    assert candidate["complete_match_within_tolerance"] is False


def test_match_audit_does_not_treat_non_numeric_as_missing(tmp_path, monkeypatch):
    import benchmarks.match_kelmarsh_sample as module

    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    with sample.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", *VALUE_COLUMNS])
        writer.writerow(["2022-01-01 00:00:00", "invalid", "1", "8", "12"])
    monkeypatch.setattr(module, "EXPECTED_SAMPLE_MD5", hashlib.md5(sample.read_bytes()).hexdigest())

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            turbine.name,
            "# export note\\n"
            + ",".join(["# Date and time", *VALUE_COLUMNS]) + "\\n"
            + "2022-01-01 00:00:00,invalid,1,8,12\\n",
        )

    result = audit(archive, sample)
    field = result["comparison"]["candidates"][0]["fields"]["Power (kW)"]
    assert field["both_missing"] == 0
    assert field["non_numeric"] == 1
    assert result["comparison"]["candidates"][0]["complete_match_within_tolerance"] is False
