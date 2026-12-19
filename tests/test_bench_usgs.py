import csv
import hashlib
import json
from datetime import datetime, timezone

import pytest

from benchmarks.bench_usgs import load_series


def test_benchmark_sweep_rejects_invalid_thresholds_and_tolerances():
    from benchmarks.bench_usgs import validate_sweep

    with pytest.raises(ValueError, match="thresholds must be finite and unique"):
        validate_sweep((8.0, float("nan")), (0.5, 1.0))
    with pytest.raises(ValueError, match="thresholds must be finite and unique"):
        validate_sweep((8.0, 8.0), (0.5, 1.0))
    with pytest.raises(ValueError, match="tolerances must be finite, positive, and unique"):
        validate_sweep((8.0, 10.0), (0.5, 0.0))
    with pytest.raises(ValueError, match="tolerances must be finite, positive, and unique"):
        validate_sweep((8.0, 10.0), (0.5, 0.5))


def test_benchmark_sweep_accepts_station_specific_values():
    from benchmarks.bench_usgs import validate_sweep

    assert validate_sweep((8.0, 10.0), (0.1, 0.25, 0.5, 1.0)) == (
        (8.0, 10.0), (0.1, 0.25, 0.5, 1.0)
    )


_COLUMNS = [
    "time",
    "value",
    "unit_of_measure",
    "monitoring_location_id",
    "parameter_code",
    "time_series_id",
    "approval_status",
    "qualifier",
]


def _write_dataset(tmp_path, rows, *, page_file="raw-pages/page-0001.geojson"):
    raw_dir = tmp_path / "raw-pages"
    raw_dir.mkdir(exist_ok=True)
    features = []
    for row in rows:
        properties = {
            column: (
                None if row[column] == ""
                else float(row[column]) if column == "value"
                else row[column]
            )
            for column in _COLUMNS
        }
        features.append({"type": "Feature", "properties": properties, "geometry": None})
    page_bytes = json.dumps({
        "type": "FeatureCollection",
        "features": features,
        "links": [],
    }, separators=(",", ":")).encode("utf-8")
    page_path = raw_dir / "page-0001.geojson"
    page_path.write_bytes(page_bytes)

    csv_path = tmp_path / "observations.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    instants = [
        datetime.fromisoformat(row["time"].replace("Z", "+00:00")).astimezone(timezone.utc)
        for row in rows
    ]
    manifest = {
        "observation_count": len(rows),
        "missing_value_count": 0,
        "query": {
            "monitoring_location_id": "USGS-01646500",
            "parameter_code": "00060",
        },
        "pages": [{
            "file": page_file,
            "sha256": hashlib.sha256(page_bytes).hexdigest(),
            "bytes": len(page_bytes),
        }],
        "timestamp_coverage_utc": {
            "first": min(instants).isoformat(),
            "last": max(instants).isoformat(),
        },
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return csv_path, manifest_path, manifest


def _rows(series_ids=("series-1", "series-1"), times=None, units=("ft3/s", "ft3/s")):
    times = times or ("2024-01-01T00:00:00Z", "2024-01-01T00:15:00Z")
    return [
        {
            "time": times[i],
            "value": str(10.0 + i),
            "unit_of_measure": units[i],
            "monitoring_location_id": "USGS-01646500",
            "parameter_code": "00060",
            "time_series_id": series_ids[i],
            "approval_status": "Approved",
            "qualifier": "",
        }
        for i in range(2)
    ]


def test_load_series_accepts_one_ordered_time_series(tmp_path):
    rows = _rows()
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    manifest, values, times, intervals, unit = load_series(csv_path, manifest_path)

    assert manifest["observation_count"] == 2
    assert values == [10.0, 11.0]
    assert times == [row["time"] for row in rows]
    assert intervals == [900.0]
    assert unit == "ft3/s"


def test_load_series_rejects_multiple_series_even_when_timestamps_do_not_overlap(tmp_path):
    rows = _rows(series_ids=("series-1", "series-2"))
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    with pytest.raises(ValueError, match="exactly one non-empty USGS time series"):
        load_series(csv_path, manifest_path)


def test_load_series_rejects_empty_series_identifier(tmp_path):
    rows = _rows(series_ids=("series-1", ""))
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    with pytest.raises(ValueError, match="exactly one non-empty USGS time series"):
        load_series(csv_path, manifest_path)


def test_load_series_rejects_raw_page_path_escape(tmp_path):
    rows = _rows()
    csv_path, manifest_path, manifest = _write_dataset(tmp_path, rows)
    outside = tmp_path.parent / "outside-page.bin"
    outside_bytes = b"not a source page"
    outside.write_bytes(outside_bytes)
    manifest["pages"][0] = {
        "file": "../outside-page.bin",
        "sha256": hashlib.sha256(outside_bytes).hexdigest(),
        "bytes": len(outside_bytes),
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="must remain inside the dataset directory"):
        load_series(csv_path, manifest_path)


def test_load_series_orders_timestamps_by_utc_instant_not_text(tmp_path):
    rows = _rows(
        times=("2024-01-01T00:30:00+02:00", "2024-01-01T00:00:00Z")
    )
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    _, values, _, intervals, _ = load_series(csv_path, manifest_path)

    assert values == [10.0, 11.0]
    assert intervals == [5400.0]


def test_load_series_requires_one_non_empty_unit(tmp_path):
    rows = _rows(units=("ft3/s", ""))
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    with pytest.raises(ValueError, match="one non-empty consistent unit"):
        load_series(csv_path, manifest_path)


def test_load_series_rejects_csv_not_matching_checksum_verified_raw_pages(tmp_path):
    rows = _rows()
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)
    rows[0]["value"] = "999.0"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="CSV does not match the raw USGS observation projection"):
        load_series(csv_path, manifest_path)


def test_load_series_rejects_timezone_naive_manifest_coverage(tmp_path):
    rows = _rows()
    csv_path, manifest_path, manifest = _write_dataset(tmp_path, rows)
    manifest["timestamp_coverage_utc"]["first"] = "2024-01-01T00:00:00"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="timezones"):
        load_series(csv_path, manifest_path)


def test_load_series_rejects_submicrosecond_timestamps(tmp_path):
    rows = _rows(times=(
        "2024-01-01T00:00:00.1234567Z",
        "2024-01-01T00:15:00.1234567Z",
    ))
    csv_path, manifest_path, _ = _write_dataset(tmp_path, rows)

    with pytest.raises(ValueError, match="finer than one microsecond"):
        load_series(csv_path, manifest_path)


def test_timestamp_to_epoch_microseconds_normalizes_offsets_exactly():
    from benchmarks.bench_usgs import timestamp_to_epoch_microseconds

    utc = timestamp_to_epoch_microseconds("2024-01-01T00:00:00Z")
    same_instant = timestamp_to_epoch_microseconds("2024-01-01T01:00:00+01:00")
    assert utc == same_instant == 1_704_067_200_000_000


def test_timestamp_to_epoch_microseconds_rejects_submicrosecond_precision():
    from benchmarks.bench_usgs import timestamp_to_epoch_microseconds

    with pytest.raises(ValueError, match="finer than one microsecond"):
        timestamp_to_epoch_microseconds("2024-01-01T00:00:00.1234567Z")


def test_timestamped_anchor_frame_has_fixed_record_layout():
    import struct
    from benchmarks.bench_usgs import timestamped_anchor_frame

    frame = timestamped_anchor_frame(((1_704_067_200_000_000, 12.5),))
    assert len(frame) == 28
    assert struct.unpack_from(">4sQ", frame, 0) == (b"TSF1", 1)
    assert struct.unpack_from(">qd", frame, 12) == (1_704_067_200_000_000, 12.5)


def test_timestamped_anchor_frame_rejects_invalid_records():
    from benchmarks.bench_usgs import timestamped_anchor_frame

    with pytest.raises(ValueError, match="integer UTC microseconds"):
        timestamped_anchor_frame(((1.5, 2.0),))
    with pytest.raises(ValueError, match="finite"):
        timestamped_anchor_frame(((1, float("nan")),))
    with pytest.raises(ValueError, match="finite float64"):
        timestamped_anchor_frame(((1, 10**10000),))
