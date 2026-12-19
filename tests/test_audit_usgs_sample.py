import hashlib
import json

import pytest

from benchmarks.audit_usgs_sample import audit


def _sample(tmp_path):
    raw = b'{"type":"FeatureCollection","features":[]}'
    (tmp_path / "raw-pages").mkdir()
    (tmp_path / "raw-pages" / "page-0001.geojson").write_bytes(raw)
    csv = b"time,value\n2024-09-01T00:00:00Z,1.0\n2024-09-01T00:15:00Z,2.0\n"
    (tmp_path / "observations.csv").write_bytes(csv)
    manifest = {
        "query": {
            "monitoring_location_id": "USGS-01491000",
            "parameter_code": "00060",
            "datetime": "2024-09-01/2024-09-03",
        },
        "source_observation_count": 2,
        "observation_count": 2,
        "time_series_observation_counts": {"series-1": 2},
        "selected_time_series_id": None,
        "missing_value_count": 0,
        "duplicate_time_series_timestamp_count": 0,
        "out_of_order_observation_count_in_api_response": 0,
        "unit_of_measure_values": ["ft^3/s"],
        "timestamp_coverage_utc": {
            "first": "2024-09-01T00:00:00+00:00",
            "last": "2024-09-01T00:15:00+00:00",
        },
        "sampling_interval_seconds": {
            "count": 1, "minimum_seconds": 900.0,
            "median_seconds": 900.0, "maximum_seconds": 900.0,
        },
        "approval_status_counts": {"\"Approved\"": 2},
        "qualifier_counts": {"null": 2},
        "pages": [{
            "file": "raw-pages/page-0001.geojson",
            "sha256": hashlib.sha256(raw).hexdigest(),
        }],
        "derived_csv": {
            "file": "observations.csv",
            "sha256": hashlib.sha256(csv).hexdigest(),
        },
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path, manifest


def test_accepts_one_complete_series_and_verifies_provenance(tmp_path):
    path, _ = _sample(tmp_path)
    result = audit(path)
    assert result["status"] == "eligible_single_series_sample"
    assert result["time_series_id"] == "series-1"
    assert result["observations"] == 2
    assert result["raw_pages_verified"] == 1


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("time_series_observation_counts", {"series-1": 1, "series-2": 1}, "exactly one"),
        ("missing_value_count", 1, "missing values"),
        ("duplicate_time_series_timestamp_count", 1, "duplicate timestamps"),
        ("out_of_order_observation_count_in_api_response", 1, "out-of-order"),
        ("unit_of_measure_values", ["ft^3/s", "m^3/s"], "unit of measure"),
    ],
)
def test_rejects_ineligible_data_conditions(tmp_path, field, value, reason):
    path, manifest = _sample(tmp_path)
    manifest[field] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        audit(path)


def test_rejects_unapproved_observations(tmp_path):
    path, manifest = _sample(tmp_path)
    manifest["approval_status_counts"] = {'"Approved"': 1, '"Provisional"': 1}
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="explicit Approved status"):
        audit(path)


def test_rejects_modified_raw_page(tmp_path):
    path, _ = _sample(tmp_path)
    (tmp_path / "raw-pages" / "page-0001.geojson").write_bytes(b"modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        audit(path)


def test_rejects_modified_derived_csv(tmp_path):
    path, _ = _sample(tmp_path)
    (tmp_path / "observations.csv").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="CSV hash mismatch"):
        audit(path)
