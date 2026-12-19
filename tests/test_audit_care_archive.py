import hashlib
from pathlib import Path
from zipfile import ZipFile

import pytest

from benchmarks.audit_care_archive import audit_archive


def make_archive(path: Path, members: dict[str, bytes]) -> str:
    with ZipFile(path, "w") as zipped:
        for name, content in members.items():
            zipped.writestr(name, content)
    return hashlib.md5(path.read_bytes()).hexdigest()


def test_archive_audit_checks_inventory_crc_and_hash(tmp_path):
    archive = tmp_path / "care.zip"
    members = {
        "CARE_To_Compare/README.md": b"readme",
        "CARE_To_Compare/Wind Farm A/datasets/0.csv": b"time_stamp;value\\n",
    }
    digest = make_archive(archive, members)

    report = audit_archive(
        archive,
        expected_files=list(members),
        expected_md5=digest,
        expected_size=archive.stat().st_size,
    )

    assert report["verified_file_count"] == 2
    assert report["time_series_recordings"] == 1
    assert report["recordings_by_farm"] == {"A": 1, "B": 0, "C": 0}
    assert report["zip_crc_check"] == "passed"
    assert report["extracted"] is False


def test_archive_audit_rejects_wrong_hash(tmp_path):
    archive = tmp_path / "care.zip"
    digest = make_archive(archive, {"a.txt": b"ok"})
    with pytest.raises(ValueError, match="MD5"):
        audit_archive(archive, expected_files=["a.txt"], expected_md5="0" * 32, expected_size=archive.stat().st_size)


def test_archive_audit_rejects_missing_and_unexpected_members(tmp_path):
    archive = tmp_path / "care.zip"
    digest = make_archive(archive, {"actual.txt": b"ok"})
    with pytest.raises(ValueError, match="inventory mismatch"):
        audit_archive(archive, expected_files=["expected.txt"], expected_md5=digest, expected_size=archive.stat().st_size)


def test_archive_audit_rejects_unsafe_paths(tmp_path):
    archive = tmp_path / "care.zip"
    digest = make_archive(archive, {"../escape.txt": b"no"})
    with pytest.raises(ValueError, match="unsafe"):
        audit_archive(archive, expected_files=["../escape.txt"], expected_md5=digest, expected_size=archive.stat().st_size)


def test_archive_audit_rejects_duplicate_members(tmp_path):
    archive = tmp_path / "care.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("same.txt", b"one")
        zipped.writestr("same.txt", b"two")
    digest = hashlib.md5(archive.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="duplicate"):
        audit_archive(archive, expected_files=["same.txt"], expected_md5=digest, expected_size=archive.stat().st_size)
