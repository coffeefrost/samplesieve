from datetime import date
import json
import pytest

from benchmarks import fetch_usgs


def _feature(time_value="2024-01-01T00:00:00Z", value="123.4"):
    return {
        "type": "Feature",
        "properties": {
            "time": time_value,
            "value": value,
            "unit_of_measure": "ft3/s",
            "monitoring_location_id": "USGS-01646500",
            "parameter_code": "00060",
            "time_series_id": "series-1",
            "approval_status": "Approved",
            "qualifier": None,
        },
        "geometry": None,
    }


def _page(features, next_url=None):
    links = []
    if next_url:
        links.append({"rel": "next", "href": next_url})
    return json.dumps({
        "type": "FeatureCollection",
        "features": features,
        "links": links,
    }).encode("utf-8")


def test_three_year_window_is_inclusive_and_leap_safe():
    assert fetch_usgs._within_three_years(date(2024, 2, 29), date(2027, 2, 28))
    assert not fetch_usgs._within_three_years(date(2024, 2, 29), date(2027, 3, 1))
    assert not fetch_usgs._within_three_years(date(2024, 1, 1), date(2027, 1, 2))


def test_pagination_url_must_remain_on_official_https_host():
    with pytest.raises(ValueError, match="official HTTPS API host"):
        fetch_usgs._safe_next_url("https://example.com/steal", None)
    with pytest.raises(ValueError, match="official HTTPS API host"):
        fetch_usgs._safe_next_url("http://api.waterdata.usgs.gov/page", None)
    with pytest.raises(ValueError, match="official HTTPS API host"):
        fetch_usgs._safe_next_url("https://api.waterdata.usgs.gov:444/page", "secret")
    with pytest.raises(ValueError, match="official HTTPS API host"):
        fetch_usgs._safe_next_url("https://user@api.waterdata.usgs.gov/page", "secret")
    with pytest.raises(ValueError, match="official HTTPS API host"):
        fetch_usgs._safe_next_url("https://api.waterdata.usgs.gov:notaport/page", None)


def test_pagination_preserves_query_and_adds_optional_api_key():
    url = fetch_usgs._safe_next_url(
        "https://api.waterdata.usgs.gov/ogcapi/v1/items?offset=10&limit=10",
        "test-secret",
    )
    assert "offset=10" in url
    assert "api_key=test-secret" in url


def test_download_preserves_raw_pages_and_records_provenance(tmp_path, monkeypatch):
    page_one = _page(
        [_feature()],
        "https://api.waterdata.usgs.gov/ogcapi/v1/collections/continuous/items?offset=1",
    )
    page_two = _page([_feature("2024-01-01T00:15:00Z", None)])
    responses = iter([page_one, page_two])
    monkeypatch.setattr(fetch_usgs, "_fetch", lambda _url: next(responses))

    output = tmp_path / "usgs-sample"
    manifest = fetch_usgs.download(
        "USGS-01646500",
        "00060",
        date(2024, 1, 1),
        date(2024, 1, 2),
        output,
    )

    assert manifest["observation_count"] == 2
    assert manifest["missing_value_count"] == 1
    assert manifest["timestamp_coverage_utc"]["first"] == "2024-01-01T00:00:00+00:00"
    assert manifest["timestamp_coverage_utc"]["last"] == "2024-01-01T00:15:00+00:00"
    assert manifest["sampling_interval_seconds"] == {
        "count": 1,
        "minimum_seconds": 900.0,
        "median_seconds": 900.0,
        "maximum_seconds": 900.0,
    }
    assert manifest["unit_of_measure_values"] == ["ft3/s"]
    assert len(manifest["pages"]) == 2
    assert (output / "raw-pages" / "page-0001.geojson").read_bytes() == page_one
    assert (output / "raw-pages" / "page-0002.geojson").read_bytes() == page_two
    assert (output / "observations.csv").exists()
    saved = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert saved["query"]["monitoring_location_id"] == "USGS-01646500"
    assert "api_key" not in json.dumps(saved)


@pytest.mark.parametrize(
    "series_id,omit_key",
    [(None, False), ("", False), ("   ", False), (123, False), (None, True)],
)
def test_download_rejects_invalid_time_series_id(series_id, omit_key, tmp_path, monkeypatch):
    feature = _feature()
    if omit_key:
        feature["properties"].pop("time_series_id")
    else:
        feature["properties"]["time_series_id"] = series_id
    monkeypatch.setattr(fetch_usgs, "_fetch", lambda _url: _page([feature]))

    with pytest.raises(ValueError, match="non-empty time_series_id"):
        fetch_usgs.download(
            "USGS-01646500",
            "00060",
            date(2024, 1, 1),
            date(2024, 1, 2),
            tmp_path / "invalid-series",
        )


def test_download_rejects_existing_output_directory(tmp_path):
    output = tmp_path / "exists"
    output.mkdir()
    with pytest.raises(FileExistsError):
        fetch_usgs.download(
            "USGS-01646500",
            "00060",
            date(2024, 1, 1),
            date(2024, 1, 2),
            output,
        )


@pytest.mark.parametrize(
    "site,parameter",
    [
        ("01646500", "00060"),
        ("USGS-01646500", "60"),
        ("USGS-not-a-number", "00060"),
    ],
)
def test_download_rejects_invalid_identifiers_before_network(site, parameter, tmp_path):
    with pytest.raises(ValueError):
        fetch_usgs.download(
            site,
            parameter,
            date(2024, 1, 1),
            date(2024, 1, 2),
            tmp_path / "not-created",
        )



def test_redirect_handler_rejects_off_host_redirects():
    handler = fetch_usgs._OfficialHostRedirectHandler()
    with pytest.raises(ValueError, match="official HTTPS API host"):
        handler.redirect_request(
            None, None, 302, "Found", {}, "https://example.com/collect?api_key=secret"
        )



def test_download_can_select_one_series_while_preserving_all_raw_features(tmp_path, monkeypatch):
    first = _feature()
    second = _feature("2024-01-01T00:00:00Z", "999.0")
    second["properties"]["time_series_id"] = "series-2"
    raw_page = _page([first, second])
    monkeypatch.setattr(fetch_usgs, "_fetch", lambda _url: raw_page)

    output = tmp_path / "selected-series"
    manifest = fetch_usgs.download(
        "USGS-01646500",
        "00060",
        date(2024, 1, 1),
        date(2024, 1, 2),
        output,
        time_series_id="series-2",
    )

    assert manifest["source_observation_count"] == 2
    assert manifest["observation_count"] == 1
    assert manifest["time_series_observation_counts"] == {
        "series-1": 1,
        "series-2": 1,
    }
    assert manifest["selected_time_series_id"] == "series-2"
    assert (output / "raw-pages" / "page-0001.geojson").read_bytes() == raw_page
    with (output / "observations.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(__import__("csv").DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["time_series_id"] == "series-2"


def test_download_rejects_requested_series_not_returned(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_usgs, "_fetch", lambda _url: _page([_feature()]))
    with pytest.raises(ValueError, match="no observations"):
        fetch_usgs.download(
            "USGS-01646500",
            "00060",
            date(2024, 1, 1),
            date(2024, 1, 2),
            tmp_path / "missing-series",
            time_series_id="not-present",
        )
