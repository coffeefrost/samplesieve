import pytest
from benchmarks.audit_care_record import EXPECTED_ARCHIVE, EXPECTED_DOI, EXPECTED_LICENSE, EXPECTED_MD5, EXPECTED_RECORD_ID, audit_record

def valid_record():
    return {
        "id": EXPECTED_RECORD_ID,
        "metadata": {"doi": EXPECTED_DOI, "version": "6", "license": {"id": EXPECTED_LICENSE}},
        "files": [{"key": EXPECTED_ARCHIVE, "size": 5_500_000_000, "checksum": f"md5:{EXPECTED_MD5}"}],
    }

def test_care_record_audit_pins_version_license_and_archive():
    report = audit_record(valid_record())
    assert report["record_id"] == EXPECTED_RECORD_ID
    assert report["version"] == "v6 (pinned by version-specific record ID and DOI)"
    assert report["version_metadata_field_present"] is True
    assert report["license_id"] == EXPECTED_LICENSE
    assert report["archive"]["checksum"] == f"md5:{EXPECTED_MD5}"
    assert report["archive_downloaded"] is False

@pytest.mark.parametrize("mutation,match", [
    (lambda item: item.update(id=1), "record ID"),
    (lambda item: item["metadata"].update(doi="10.5281/zenodo.1"), "DOI"),
    (lambda item: item["metadata"].update(version="5"), "version"),
    (lambda item: item["metadata"].update(license={"id": "cc-by-4.0"}), "license"),
    (lambda item: item["files"][0].update(checksum="md5:" + "0" * 32), "checksum"),
    (lambda item: item["files"][0].update(size=100), "size"),
])
def test_care_record_audit_rejects_changed_provenance(mutation, match):
    record = valid_record()
    mutation(record)
    with pytest.raises(ValueError, match=match):
        audit_record(record)

def test_care_record_audit_rejects_missing_archive():
    record = valid_record()
    record["files"] = []
    with pytest.raises(ValueError, match="exactly one"):
        audit_record(record)

def test_care_record_audit_accepts_immutable_record_when_version_field_is_absent():
    record = valid_record()
    record["metadata"].pop("version")

    report = audit_record(record)

    assert report["version_metadata_field_present"] is False
    assert report["version"].startswith("v6 (pinned by version-specific record ID and DOI)")
