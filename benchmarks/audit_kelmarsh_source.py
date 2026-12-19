"""Inventory the public Kelmarsh 2022 SCADA source without redistributing data.

Verifies published checksums and the Zenodo record, tests ZIP CRCs, and records
CSV schemas plus the supplied turbine signal/static metadata. No measurements
or raw archive members are copied into the report.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

SOURCE_DOI = "10.5281/zenodo.16807551"
RECORD_ID = 16807551
EXPECTED_MD5 = {
    "Kelmarsh_SCADA_2022_4457.zip": "b695d2b21cd5a236b2e690e0a43df5ab",
    "Kelmarsh_WT_dataSignalMapping.csv": "ca8fe399ab15ae7111d3214c632efd36",
    "Kelmarsh_WT_static.csv": "af3a038f0f7fddfc1608ad0bfc8cf5ba",
}


def digest(path: Path, algorithm: str = "md5") -> str:
    value = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def load_record(path: Path) -> dict:
    record = json.loads(path.read_text(encoding="utf-8"))
    metadata = record.get("metadata")
    if record.get("id") != RECORD_ID or not isinstance(metadata, dict):
        raise ValueError("Zenodo record ID or metadata does not match expected source")
    if metadata.get("doi") != SOURCE_DOI:
        raise ValueError("Zenodo record DOI does not match expected source")
    license_info = metadata.get("license") or record.get("license") or {}
    license_id = license_info.get("id") if isinstance(license_info, dict) else None
    if license_id != "cc-by-4.0":
        raise ValueError(f"unexpected or missing source license: {license_id!r}")
    return {
        "record_id": record["id"],
        "doi": metadata["doi"],
        "title": metadata.get("title"),
        "license_id": license_id,
        "license_title": license_info.get("title") if isinstance(license_info, dict) else None,
    }


def read_small_csv(path: Path) -> dict:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path.name}: missing or duplicate CSV headers")
        rows = list(reader)
    return {"columns": reader.fieldnames, "row_count": len(rows), "records": rows}


def _inspect_csv_member(archive: zipfile.ZipFile, member: zipfile.ZipInfo) -> dict:
    """Find the real delimited header after any Greenbyte export preamble."""
    delimiters = {",": "comma", ";": "semicolon", "\t": "tab"}
    with archive.open(member) as binary:
        text = io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")
        prefix = []
        for _ in range(30):
            line = text.readline()
            if not line:
                break
            prefix.append(line)

        candidates = []
        for delimiter, label in delimiters.items():
            parsed = list(csv.reader(prefix, delimiter=delimiter))
            for index, header in enumerate(parsed):
                if len(header) < 2 or any(not cell.strip() for cell in header):
                    continue
                preview = []
                for row in parsed[index + 1:]:
                    if not row or not any(cell.strip() for cell in row):
                        continue
                    preview.append(row)
                    if len(preview) == 3:
                        break
                matching = sum(len(row) == len(header) for row in preview)
                if preview and matching == len(preview):
                    candidates.append((matching, len(header), -index, delimiter, label, header, preview, index))

        if not candidates:
            raise ValueError(
                f"{member.filename}: could not identify a multi-column header and matching sample rows"
            )
        _, _, _, delimiter, label, header, preview, header_index = max(candidates)
        if len(header) != len(set(header)):
            raise ValueError(f"{member.filename}: duplicate CSV column names")

        # Continue sampling after the prefix without copying measurement values.
        widths = [len(row) for row in preview]
        reader = csv.reader(text, delimiter=delimiter)
        for row in reader:
            if not row or not any(cell.strip() for cell in row):
                continue
            if len(widths) < 3:
                widths.append(len(row))
            if len(widths) == 3:
                break

    return {
        "name": member.filename,
        "bytes": member.file_size,
        "compressed_bytes": member.compress_size,
        "columns": header,
        "column_count": len(header),
        "delimiter": label,
        "header_line_number": header_index + 1,
        "preamble_lines_skipped": header_index,
        "first_three_row_widths": widths,
        "preview_widths_match_header": len(widths) > 0 and all(width == len(header) for width in widths),
    }


def inspect_archive(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        bad_member = archive.testzip()
        if bad_member is not None:
            raise ValueError(f"ZIP CRC failure in {bad_member}")
        members = archive.infolist()
        csv_members = []
        other_members = []
        for member in members:
            if member.is_dir():
                continue
            if not member.filename.lower().endswith(".csv"):
                other_members.append({
                    "name": member.filename,
                    "bytes": member.file_size,
                })
                continue
            csv_members.append(_inspect_csv_member(archive, member))
    if not csv_members:
        raise ValueError("SCADA archive contains no CSV members")
    return {
        "member_count": len(members),
        "csv_member_count": len(csv_members),
        "csv_members": csv_members,
        "other_members": other_members,
        "zip_crc_check": "passed",
    }


def review_signal_mapping(mapping: dict) -> list[dict]:
    """Flag source-mapping rows whose stated units conflict with signal meaning."""
    flags = []
    for row in mapping["records"]:
        title = str(row.get("Greenbyte Title", "")).strip().lower()
        manufacturer = str(row.get("Manufacturer Title", "")).strip().lower()
        unit = str(row.get("Unit", "")).strip()
        describes_active_power = "active power" in manufacturer or title == "power"
        if describes_active_power and unit.lower() in {"kwh", "mwh"}:
            flags.append({
                "signal_id": row.get("Greenbyte Signal ID"),
                "greenbyte_title": row.get("Greenbyte Title"),
                "manufacturer_title": row.get("Manufacturer Title"),
                "listed_unit": unit,
                "issue": "Power-like signal is listed with an energy unit; confirm source semantics before analysis.",
            })
    return flags


def audit(archive_path: Path, mapping_path: Path, static_path: Path, record_path: Path) -> dict:
    paths = {
        archive_path.name: archive_path,
        mapping_path.name: mapping_path,
        static_path.name: static_path,
    }
    source_files = {}
    for name, expected in EXPECTED_MD5.items():
        path = paths.get(name)
        if path is None:
            raise ValueError(f"required source file missing: {name}")
        actual = digest(path)
        if actual != expected:
            raise ValueError(f"{name}: MD5 mismatch (expected {expected}, got {actual})")
        source_files[name] = {
            "md5": actual,
            "sha256": digest(path, "sha256"),
            "bytes": path.stat().st_size,
        }

    signal_mapping = read_small_csv(mapping_path)
    return {
        "source_record": load_record(record_path),
        "source_files": source_files,
        "scada_archive": inspect_archive(archive_path),
        "signal_mapping": signal_mapping,
        "mapping_review_flags": review_signal_mapping(signal_mapping),
        "static_turbine_metadata": read_small_csv(static_path),
        "interpretation_limits": [
            "This is a source inventory and schema audit, not a turbine-signal identity match.",
            "No SCADA measurement values are copied into the report.",
            "The small 2022 power-statistics sample must be compared against candidate turbine and site-meter signals before its aggregation semantics are stated.",
            "No ramp labels or codec benchmark are produced by this audit.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--record-metadata", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.archive, args.mapping, args.static, args.record_metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "record": report["source_record"],
        "source_files": report["source_files"],
        "scada_members": report["scada_archive"]["csv_member_count"],
        "mapping_rows": report["signal_mapping"]["row_count"],
        "static_rows": report["static_turbine_metadata"]["row_count"],
        "zip_crc_check": report["scada_archive"]["zip_crc_check"],
    }, indent=2))


if __name__ == "__main__":
    main()
