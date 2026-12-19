"""Validate the pinned CARE to Compare Zenodo record without downloading its archive."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

EXPECTED_RECORD_ID = 15846963
EXPECTED_DOI = "10.5281/zenodo.15846963"
EXPECTED_ARCHIVE = "CARE_To_Compare.zip"
EXPECTED_MD5 = "2547b58c21ac8c242d13232860cf500c"
EXPECTED_LICENSE = "cc-by-sa-4.0"

def audit_record(record: dict) -> dict:
    if not isinstance(record, dict) or record.get("id") != EXPECTED_RECORD_ID:
        raise ValueError("Zenodo record ID does not match the pinned CARE v6 record")
    metadata = record.get("metadata")
    doi = metadata.get("doi") if isinstance(metadata, dict) else None
    if not isinstance(doi, str) or doi.lower() != EXPECTED_DOI:
        raise ValueError("Zenodo DOI does not match the pinned CARE v6 record")
    # Zenodo's API response may omit the human-facing version label. The
    # immutable version-specific record ID and DOI are the primary pin; if an
    # explicit metadata version is present, require it to identify v6.
    version = metadata.get("version")
    if version is not None and str(version).strip().lower() not in {"6", "6.0", "v6"}:
        raise ValueError(f"unexpected CARE dataset version: {version!r}")
    license_info = metadata.get("license")
    license_id = license_info.get("id") if isinstance(license_info, dict) else None
    if not isinstance(license_id, str) or license_id.lower() != EXPECTED_LICENSE:
        raise ValueError(f"unexpected or missing dataset license: {license_id!r}")
    files = record.get("files")
    if not isinstance(files, list):
        raise ValueError("Zenodo record files must be a list")
    matches = [item for item in files if isinstance(item, dict) and item.get("key") == EXPECTED_ARCHIVE]
    if len(matches) != 1:
        raise ValueError("expected exactly one CARE_To_Compare.zip archive entry")
    archive = matches[0]
    checksum = archive.get("checksum")
    if not isinstance(checksum, str) or checksum.lower() != f"md5:{EXPECTED_MD5}":
        raise ValueError("CARE archive checksum does not match the pinned v6 checksum")
    size = archive.get("size")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 5_000_000_000:
        raise ValueError("CARE archive size is missing or unexpectedly small")
    return {
        "record_id": EXPECTED_RECORD_ID,
        "doi": EXPECTED_DOI,
        "version": "v6 (pinned by version-specific record ID and DOI)",
        "version_metadata_field_present": version is not None,
        "license_id": license_id,
        "archive": {"filename": EXPECTED_ARCHIVE, "size_bytes": size, "checksum": checksum},
        "archive_downloaded": False,
        "interpretation": "Metadata provenance only; archive contents, ZIP CRCs, schemas, and labels have not been audited.",
    }

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit_record(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
