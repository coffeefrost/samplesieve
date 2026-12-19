"""Audit a locally downloaded CARE v6 archive without extracting its contents.

The archive is large (~5.5 GB). This command is deliberately opt-in; it never
downloads data and never writes extracted source files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

EXPECTED_MD5 = "2547b58c21ac8c242d13232860cf500c"
EXPECTED_ARCHIVE_BYTES = 5_503_439_673
EXPECTED_FILES = [
    "CARE_To_Compare/README.md",
    "CARE_To_Compare/README.txt",
    "CARE_To_Compare/Wind Farm A/datasets/0.csv",
    "CARE_To_Compare/Wind Farm A/datasets/3.csv",
    "CARE_To_Compare/Wind Farm A/datasets/10.csv",
    "CARE_To_Compare/Wind Farm A/datasets/13.csv",
    "CARE_To_Compare/Wind Farm A/datasets/14.csv",
    "CARE_To_Compare/Wind Farm A/datasets/17.csv",
    "CARE_To_Compare/Wind Farm A/datasets/22.csv",
    "CARE_To_Compare/Wind Farm A/datasets/24.csv",
    "CARE_To_Compare/Wind Farm A/datasets/25.csv",
    "CARE_To_Compare/Wind Farm A/datasets/26.csv",
    "CARE_To_Compare/Wind Farm A/datasets/38.csv",
    "CARE_To_Compare/Wind Farm A/datasets/40.csv",
    "CARE_To_Compare/Wind Farm A/datasets/42.csv",
    "CARE_To_Compare/Wind Farm A/datasets/45.csv",
    "CARE_To_Compare/Wind Farm A/datasets/51.csv",
    "CARE_To_Compare/Wind Farm A/datasets/68.csv",
    "CARE_To_Compare/Wind Farm A/datasets/69.csv",
    "CARE_To_Compare/Wind Farm A/datasets/71.csv",
    "CARE_To_Compare/Wind Farm A/datasets/72.csv",
    "CARE_To_Compare/Wind Farm A/datasets/73.csv",
    "CARE_To_Compare/Wind Farm A/datasets/84.csv",
    "CARE_To_Compare/Wind Farm A/datasets/92.csv",
    "CARE_To_Compare/Wind Farm A/event_info.csv",
    "CARE_To_Compare/Wind Farm A/feature_description.csv",
    "CARE_To_Compare/Wind Farm B/datasets/2.csv",
    "CARE_To_Compare/Wind Farm B/datasets/7.csv",
    "CARE_To_Compare/Wind Farm B/datasets/19.csv",
    "CARE_To_Compare/Wind Farm B/datasets/21.csv",
    "CARE_To_Compare/Wind Farm B/datasets/23.csv",
    "CARE_To_Compare/Wind Farm B/datasets/27.csv",
    "CARE_To_Compare/Wind Farm B/datasets/34.csv",
    "CARE_To_Compare/Wind Farm B/datasets/52.csv",
    "CARE_To_Compare/Wind Farm B/datasets/53.csv",
    "CARE_To_Compare/Wind Farm B/datasets/74.csv",
    "CARE_To_Compare/Wind Farm B/datasets/77.csv",
    "CARE_To_Compare/Wind Farm B/datasets/82.csv",
    "CARE_To_Compare/Wind Farm B/datasets/83.csv",
    "CARE_To_Compare/Wind Farm B/datasets/86.csv",
    "CARE_To_Compare/Wind Farm B/datasets/87.csv",
    "CARE_To_Compare/Wind Farm B/event_info.csv",
    "CARE_To_Compare/Wind Farm B/feature_description.csv",
    "CARE_To_Compare/Wind Farm C/datasets/1.csv",
    "CARE_To_Compare/Wind Farm C/datasets/4.csv",
    "CARE_To_Compare/Wind Farm C/datasets/5.csv",
    "CARE_To_Compare/Wind Farm C/datasets/6.csv",
    "CARE_To_Compare/Wind Farm C/datasets/8.csv",
    "CARE_To_Compare/Wind Farm C/datasets/9.csv",
    "CARE_To_Compare/Wind Farm C/datasets/11.csv",
    "CARE_To_Compare/Wind Farm C/datasets/12.csv",
    "CARE_To_Compare/Wind Farm C/datasets/15.csv",
    "CARE_To_Compare/Wind Farm C/datasets/16.csv",
    "CARE_To_Compare/Wind Farm C/datasets/18.csv",
    "CARE_To_Compare/Wind Farm C/datasets/20.csv",
    "CARE_To_Compare/Wind Farm C/datasets/28.csv",
    "CARE_To_Compare/Wind Farm C/datasets/29.csv",
    "CARE_To_Compare/Wind Farm C/datasets/30.csv",
    "CARE_To_Compare/Wind Farm C/datasets/31.csv",
    "CARE_To_Compare/Wind Farm C/datasets/32.csv",
    "CARE_To_Compare/Wind Farm C/datasets/33.csv",
    "CARE_To_Compare/Wind Farm C/datasets/35.csv",
    "CARE_To_Compare/Wind Farm C/datasets/36.csv",
    "CARE_To_Compare/Wind Farm C/datasets/37.csv",
    "CARE_To_Compare/Wind Farm C/datasets/39.csv",
    "CARE_To_Compare/Wind Farm C/datasets/41.csv",
    "CARE_To_Compare/Wind Farm C/datasets/43.csv",
    "CARE_To_Compare/Wind Farm C/datasets/44.csv",
    "CARE_To_Compare/Wind Farm C/datasets/46.csv",
    "CARE_To_Compare/Wind Farm C/datasets/47.csv",
    "CARE_To_Compare/Wind Farm C/datasets/48.csv",
    "CARE_To_Compare/Wind Farm C/datasets/49.csv",
    "CARE_To_Compare/Wind Farm C/datasets/50.csv",
    "CARE_To_Compare/Wind Farm C/datasets/54.csv",
    "CARE_To_Compare/Wind Farm C/datasets/55.csv",
    "CARE_To_Compare/Wind Farm C/datasets/56.csv",
    "CARE_To_Compare/Wind Farm C/datasets/57.csv",
    "CARE_To_Compare/Wind Farm C/datasets/58.csv",
    "CARE_To_Compare/Wind Farm C/datasets/59.csv",
    "CARE_To_Compare/Wind Farm C/datasets/60.csv",
    "CARE_To_Compare/Wind Farm C/datasets/61.csv",
    "CARE_To_Compare/Wind Farm C/datasets/62.csv",
    "CARE_To_Compare/Wind Farm C/datasets/63.csv",
    "CARE_To_Compare/Wind Farm C/datasets/64.csv",
    "CARE_To_Compare/Wind Farm C/datasets/65.csv",
    "CARE_To_Compare/Wind Farm C/datasets/66.csv",
    "CARE_To_Compare/Wind Farm C/datasets/67.csv",
    "CARE_To_Compare/Wind Farm C/datasets/70.csv",
    "CARE_To_Compare/Wind Farm C/datasets/75.csv",
    "CARE_To_Compare/Wind Farm C/datasets/76.csv",
    "CARE_To_Compare/Wind Farm C/datasets/78.csv",
    "CARE_To_Compare/Wind Farm C/datasets/79.csv",
    "CARE_To_Compare/Wind Farm C/datasets/80.csv",
    "CARE_To_Compare/Wind Farm C/datasets/81.csv",
    "CARE_To_Compare/Wind Farm C/datasets/85.csv",
    "CARE_To_Compare/Wind Farm C/datasets/88.csv",
    "CARE_To_Compare/Wind Farm C/datasets/89.csv",
    "CARE_To_Compare/Wind Farm C/datasets/90.csv",
    "CARE_To_Compare/Wind Farm C/datasets/91.csv",
    "CARE_To_Compare/Wind Farm C/datasets/93.csv",
    "CARE_To_Compare/Wind Farm C/datasets/94.csv",
    "CARE_To_Compare/Wind Farm C/event_info.csv",
    "CARE_To_Compare/Wind Farm C/feature_description.csv"
]


def _md5_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    # MD5 is required only to match Zenodo's published archive checksum;
    # it is not used for authentication or security decisions.
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_archive(
    archive_path: Path,
    *,
    expected_files: tuple[str, ...] | list[str] = EXPECTED_FILES,
    expected_md5: str = EXPECTED_MD5,
    expected_size: int | None = EXPECTED_ARCHIVE_BYTES,
) -> dict:
    """Verify archive identity, exact member inventory, safe paths, and ZIP CRCs."""
    if not archive_path.is_file():
        raise ValueError(f"archive does not exist: {archive_path}")
    size = archive_path.stat().st_size
    if expected_size is not None and size != expected_size:
        raise ValueError(f"archive size mismatch: expected {expected_size}, got {size}")
    digest = _md5_file(archive_path)
    if digest.lower() != expected_md5.lower():
        raise ValueError("archive MD5 does not match the pinned CARE v6 checksum")

    expected = set(expected_files)
    if len(expected) != len(expected_files):
        raise ValueError("pinned expected-file manifest contains duplicates")
    with ZipFile(archive_path) as zipped:
        members = [item for item in zipped.infolist() if not item.is_dir()]
        names = [item.filename for item in members]
        if len(names) != len(set(names)):
            raise ValueError("archive contains duplicate member paths")
        for name in names:
            path = PurePosixPath(name)
            has_windows_drive = bool(
                path.parts
                and len(path.parts[0]) == 2
                and path.parts[0][0].isalpha()
                and path.parts[0][1] == ":"
            )
            if path.is_absolute() or has_windows_drive or ".." in path.parts or "\\" in name:
                raise ValueError(f"unsafe archive member path: {name!r}")
        actual = set(names)
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected)
        if missing or unexpected:
            raise ValueError(
                f"archive member inventory mismatch; missing={missing[:5]}, "
                f"unexpected={unexpected[:5]}"
            )
        bad_member = zipped.testzip()
        if bad_member is not None:
            raise ValueError(f"ZIP CRC failure in member: {bad_member}")
        farm_counts = {
            farm: sum(name.startswith(f"CARE_To_Compare/Wind Farm {farm}/datasets/") for name in names)
            for farm in ("A", "B", "C")
        }
        uncompressed_bytes = sum(item.file_size for item in members)
        return {
            "archive": archive_path.name,
            "archive_bytes": size,
            "md5": digest,
            "verified_file_count": len(members),
            "time_series_recordings": sum(farm_counts.values()),
            "recordings_by_farm": farm_counts,
            "uncompressed_bytes": uncompressed_bytes,
            "zip_crc_check": "passed",
            "extracted": False,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit_archive(args.archive)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
