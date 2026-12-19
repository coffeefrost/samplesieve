import hashlib
import json
import zipfile

import pytest

from benchmarks.audit_kelmarsh_source import audit, inspect_archive, load_record


def _write(path, content):
    path.write_bytes(content)
    return hashlib.md5(content).hexdigest()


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


def test_source_audit_rejects_bad_zip_crc(tmp_path):
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data.csv", "time,power\n2022-01-01,1\n")
    assert inspect_archive(archive)["zip_crc_check"] == "passed"
