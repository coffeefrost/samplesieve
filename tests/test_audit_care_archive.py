import hashlib
from pathlib import Path
from zipfile import ZipFile

import pytest

from benchmarks.audit_care_archive import EXPECTED_FILES, audit_archive


def make_archive(path: Path, members: dict[str, bytes]) -> str:
    with ZipFile(path, "w") as zipped:
        for name, content in members.items():
            zipped.writestr(name, content)
    return hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()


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
    digest = hashlib.md5(archive.read_bytes(), usedforsecurity=False).hexdigest()
    with pytest.raises(ValueError, match="duplicate"):
        audit_archive(archive, expected_files=["same.txt"], expected_md5=digest, expected_size=archive.stat().st_size)


def test_pinned_care_manifest_has_expected_recording_distribution():
    assert len(EXPECTED_FILES) == 103
    assert sum("/datasets/" in name for name in EXPECTED_FILES) == 95
    assert sum("Wind Farm A/datasets/" in name for name in EXPECTED_FILES) == 22
    assert sum("Wind Farm B/datasets/" in name for name in EXPECTED_FILES) == 15
    assert sum("Wind Farm C/datasets/" in name for name in EXPECTED_FILES) == 58


def test_archive_audit_rejects_wrong_size(tmp_path):
    archive = tmp_path / "care.zip"
    digest = make_archive(archive, {"a.txt": b"ok"})
    with pytest.raises(ValueError, match="size mismatch"):
        audit_archive(archive, expected_files=["a.txt"], expected_md5=digest, expected_size=archive.stat().st_size + 1)


def test_archive_audit_rejects_corrupt_member_crc(tmp_path):
    archive = tmp_path / "care.zip"
    make_archive(archive, {"a.txt": b"payload" * 100})
    content = bytearray(archive.read_bytes())
    content[40] ^= 0x01
    archive.write_bytes(content)
    digest = hashlib.md5(archive.read_bytes(), usedforsecurity=False).hexdigest()
    with pytest.raises(ValueError, match="ZIP CRC failure"):
        audit_archive(archive, expected_files=["a.txt"], expected_md5=digest, expected_size=archive.stat().st_size)


@pytest.mark.parametrize("member", ["C:/escape.txt", "C:escape.txt"])
def test_archive_audit_rejects_windows_drive_paths(tmp_path, member):
    archive = tmp_path / "care.zip"
    digest = make_archive(archive, {member: b"no"})
    with pytest.raises(ValueError, match="unsafe"):
        audit_archive(
            archive,
            expected_files=[member],
            expected_md5=digest,
            expected_size=archive.stat().st_size,
        )
