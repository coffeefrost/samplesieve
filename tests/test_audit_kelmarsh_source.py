import hashlib
import json
import zipfile

import pytest

from benchmarks.audit_kelmarsh_source import audit, inspect_archive, load_record


def test_source_audit_checks_checksums_license_and_metadata(tmp_path, monkeypatch):
    import benchmarks.audit_kelmarsh_source as module

    archive = tmp_path / "Kelmarsh_SCADA_2022_4457.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("Turbine_Data_Kelmarsh_1.csv", "Timestamp,Power\n2022-01-01 00:00,1.0\n")
    mapping = tmp_path / "Kelmarsh_WT_dataSignalMapping.csv"
    mapping.write_text("signal,description\nPower,Active power\n", encoding="utf-8")
    static = tmp_path / "Kelmarsh_WT_static.csv"
    static.write_text("turbine,rated_power_kw\n1,2050\n", encoding="utf-8")
    record = tmp_path / "record.json"
    record.write_text(json.dumps({
        "id": 16807551,
        "metadata": {
            "doi": "10.5281/zenodo.16807551",
            "title": "Kelmarsh wind farm data",
            "license": {"id": "cc-by-4.0", "title": "Creative Commons Attribution 4.0"},
        },
    }), encoding="utf-8")

    monkeypatch.setattr(module, "EXPECTED_MD5", {
        archive.name: hashlib.md5(archive.read_bytes()).hexdigest(),
        mapping.name: hashlib.md5(mapping.read_bytes()).hexdigest(),
        static.name: hashlib.md5(static.read_bytes()).hexdigest(),
    })
    report = audit(archive, mapping, static, record)

    assert report["source_record"]["license_id"] == "cc-by-4.0"
    assert report["scada_archive"]["zip_crc_check"] == "passed"
    assert report["scada_archive"]["csv_members"][0]["columns"] == ["Timestamp", "Power"]
    assert report["signal_mapping"]["records"][0]["signal"] == "Power"
    assert report["static_turbine_metadata"]["records"][0]["rated_power_kw"] == "2050"
    assert "No SCADA measurement values are copied into the report." in report["interpretation_limits"]


def test_source_audit_rejects_wrong_zenodo_record(tmp_path):
    record = tmp_path / "record.json"
    record.write_text(json.dumps({
        "id": 1,
        "metadata": {"doi": "10.5281/zenodo.16807551", "license": {"id": "cc-by-4.0"}},
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="record ID"):
        load_record(record)


def test_source_audit_accepts_valid_zip_crc(tmp_path):
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data.csv", "time,power\n2022-01-01,1\n")
    assert inspect_archive(archive)["zip_crc_check"] == "passed"



def test_archive_inspects_greenbyte_preamble_and_semicolon_delimiter(tmp_path):
    archive = tmp_path / "greenbyte.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr(
            "Turbine_Data.csv",
            "# This file was exported by Greenbyte at 2023-08-15 14:16:56. See https://example.com\n"
            "Timestamp;Power;Wind speed\n"
            "2022-01-01 00:00;10.5;7.2\n"
            "2022-01-01 00:10;11.0;7.4\n"
            "2022-01-01 00:20;12.0;7.8\n",
        )
    member = inspect_archive(archive)["csv_members"][0]
    assert member["columns"] == ["Timestamp", "Power", "Wind speed"]
    assert member["delimiter"] == "semicolon"
    assert member["preamble_lines_skipped"] == 1
    assert member["first_three_row_widths"] == [3, 3, 3]
    assert member["preview_widths_match_header"] is True


def test_archive_rejects_unrecognized_single_column_csv(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data.csv", "# export note\njust one column\n")
    with pytest.raises(ValueError, match="could not identify"):
        inspect_archive(archive)


def test_mapping_review_flags_power_signal_with_energy_unit():
    from benchmarks.audit_kelmarsh_source import review_signal_mapping

    mapping = {
        "records": [{
            "Greenbyte Signal ID": "5",
            "Greenbyte Title": "Power",
            "Manufacturer Title": "Actual value of active power",
            "Unit": "kWh",
        }]
    }
    flags = review_signal_mapping(mapping)
    assert len(flags) == 1
    assert flags[0]["signal_id"] == "5"
    assert "confirm source semantics" in flags[0]["issue"]


def test_mapping_review_does_not_flag_active_power_with_kw():
    from benchmarks.audit_kelmarsh_source import review_signal_mapping

    mapping = {
        "records": [{
            "Greenbyte Signal ID": "5",
            "Greenbyte Title": "Power",
            "Manufacturer Title": "Actual value of active power",
            "Unit": "kW",
        }]
    }
    assert review_signal_mapping(mapping) == []
