import csv
import hashlib
import io
import zipfile

from benchmarks.match_kelmarsh_sample import VALUE_COLUMNS, audit


def write_turbine_member(archive, filename, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["# export note"])
    writer.writerow(["# Date and time", *VALUE_COLUMNS])
    writer.writerows(rows)
    archive.writestr(filename, buffer.getvalue())


def make_sample(path, rows, monkeypatch):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", *VALUE_COLUMNS])
        writer.writerows(rows)
    import benchmarks.match_kelmarsh_sample as module
    monkeypatch.setattr(module, "EXPECTED_SAMPLE_MD5", hashlib.md5(path.read_bytes()).hexdigest())


def test_match_audit_identifies_exact_turbine_row_match(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    rows = [
        ["2022-01-01 00:00:00", "10", "1", "8", "12"],
        ["2022-01-01 00:10:00", "11", "1.5", "9", "13"],
    ]
    make_sample(sample, rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["complete_match_within_tolerance"] is True
    assert candidate["observed_values_match_within_tolerance"] is True
    assert candidate["sample_observed_rows"] == 2
    assert candidate["observed_row_matches"] == 2
    assert candidate["timestamp_matches"] == 2
    assert candidate["complete_row_matches"] == 2
    assert candidate["fields"]["Power (kW)"]["exact_matches"] == 2


def test_match_audit_does_not_call_nonmatch_aggregation(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    sample_rows = [["2022-01-01 00:00:00", "10", "1", "8", "12"]]
    turbine_rows = [["2022-01-01 00:00:00", "9", "1", "7", "11"]]
    make_sample(sample, sample_rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, turbine_rows)

    result = audit(archive, sample)
    candidate = result["comparison"]["candidates"][0]
    assert candidate["complete_match_within_tolerance"] is False
    assert any("does not prove site aggregation" in item for item in result["interpretation_limits"])


def test_match_audit_detects_extra_turbine_rows(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    sample_rows = [["2022-01-01 00:00:00", "10", "1", "8", "12"]]
    turbine_rows = [
        ["2022-01-01 00:00:00", "10", "1", "8", "12"],
        ["2022-01-01 00:10:00", "11", "1", "9", "13"],
    ]
    make_sample(sample, sample_rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, turbine_rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["row_count_equal"] is False
    assert candidate["complete_match_within_tolerance"] is False


def test_match_audit_does_not_treat_non_numeric_as_missing(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    rows = [["2022-01-01 00:00:00", "invalid", "1", "8", "12"]]
    make_sample(sample, rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    field = candidate["fields"]["Power (kW)"]
    assert field["both_missing"] == 0
    assert field["non_numeric"] == 1
    assert candidate["complete_match_within_tolerance"] is False

def test_match_audit_rejects_two_missing_timestamps(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    rows = [["", "10", "1", "8", "12"]]
    make_sample(sample, rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["timestamp_matches"] == 0
    assert candidate["timestamp_mismatches"] == 1
    assert candidate["complete_row_matches"] == 0
    assert candidate["complete_match_within_tolerance"] is False

def test_match_audit_accepts_sample_blanks_but_reports_the_missingness_gap(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    sample_rows = [["2022-01-01 00:00:00", "", "", "", ""]]
    turbine_rows = [["2022-01-01 00:00:00", "10", "1", "8", "12"]]
    make_sample(sample, sample_rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, turbine_rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["sample_observed_rows"] == 0
    assert candidate["observed_row_matches"] == 0
    assert candidate["observed_values_match_within_tolerance"] is False
    assert candidate["complete_match_within_tolerance"] is False
    assert candidate["sample_all_blank_turbine_all_present_rows"] == 1
    assert candidate["fields"]["Power (kW)"]["sample_missing_turbine_present"] == 1


def test_match_audit_rejects_sample_value_when_turbine_value_is_missing(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    sample_rows = [["2022-01-01 00:00:00", "10", "1", "8", "12"]]
    turbine_rows = [["2022-01-01 00:00:00", "", "", "", ""]]
    make_sample(sample, sample_rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, turbine_rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["observed_values_match_within_tolerance"] is False
    assert candidate["observed_row_matches"] == 0
    assert candidate["fields"]["Power (kW)"]["turbine_missing_sample_present"] == 1

def test_match_audit_rejects_non_finite_values(tmp_path, monkeypatch):
    sample = tmp_path / "sample.csv"
    turbine = tmp_path / "Turbine_Data_Kelmarsh_1.csv"
    sample_rows = [["2022-01-01 00:00:00", "nan", "inf", "8", "12"]]
    turbine_rows = [["2022-01-01 00:00:00", "10", "1", "8", "12"]]
    make_sample(sample, sample_rows, monkeypatch)

    archive = tmp_path / "archive.zip"
    with zipfile.ZipFile(archive, "w") as output:
        write_turbine_member(output, turbine.name, turbine_rows)

    candidate = audit(archive, sample)["comparison"]["candidates"][0]
    assert candidate["fields"]["Power (kW)"]["non_numeric"] == 1
    assert candidate["fields"]["Power, Standard deviation (kW)"]["non_numeric"] == 1
    assert candidate["observed_values_match_within_tolerance"] is False
    assert candidate["complete_match_within_tolerance"] is False
