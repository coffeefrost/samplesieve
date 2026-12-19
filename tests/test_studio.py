import csv
import io

import pytest

from semtrace.core import Predicate, decode_numeric, query_mask
from semtrace.studio import (
    build_output_csv,
    build_result,
    parse_csv_headers,
    parse_numeric_column,
)


def test_parse_csv_accepts_utf8_bom_and_preserves_numeric_rows():
    data = b"\xef\xbb\xbftime,value\n2026-01-01,1.5\n2026-01-02,2.5\n"
    assert parse_csv_headers(data) == ["time", "value"]
    assert parse_numeric_column(data, "value") == [1.5, 2.5]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "non-empty column headers"),
        (b"value\n", "no data rows"),
        (b"value,value\n1,2\n", "duplicate"),
        (b"value\n1,2\n", "more fields"),
        (b"value,other\n1\n", "fewer fields"),
        (b"value\n1\n\xff", "UTF-8"),
    ],
)
def test_csv_parser_rejects_ambiguous_or_invalid_input(data, message):
    with pytest.raises(ValueError, match=message):
        headers = parse_csv_headers(data)
        parse_numeric_column(data, headers[0])


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "blank"),
        ("not-a-number", "not numeric"),
        ("NaN", "non-finite"),
        ("Infinity", "non-finite"),
    ],
)
def test_numeric_column_fails_closed_on_bad_rows(raw, message):
    data = f"value\n1\n\u0022{raw}\u0022\n".encode()
    with pytest.raises(ValueError, match=message):
        parse_numeric_column(data, "value")


def test_build_result_verifies_numeric_bound_and_exact_registered_mask():
    values = [1.0, 1.1, 1.2, 9.0, 1.2, 1.1]
    predicates = [Predicate("spike", "ge", 8.0)]
    result = build_result(values, predicates, tolerance=2.0)
    assert result["verification"]["passed"] is True
    assert result["verification"]["numeric_max_error"] <= 2.0
    assert query_mask(result["stream"], "spike") == (False, False, False, True, False, False)
    assert result["container_bytes"] == len(result["container"])
    assert result["anchor_count"] == len(result["stream"].anchors)


def test_output_csv_contains_every_sample_and_registered_mask():
    values = [1.0, 3.0, 1.0]
    predicates = [Predicate("high", "ge", 2.0)]
    result = build_result(values, predicates, tolerance=0.0)
    reconstructed = decode_numeric(result["stream"])
    mask = query_mask(result["stream"], "high")
    data = build_output_csv(values, reconstructed, {"high": mask})
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
    assert len(rows) == len(values)
    assert [row["sample_index"] for row in rows] == ["0", "1", "2"]
    assert [row["high"] for row in rows] == ["0", "1", "0"]


def test_parse_csv_enforces_upload_limit(monkeypatch):
    import semtrace.studio as studio

    monkeypatch.setattr(studio, "MAX_UPLOAD_BYTES", 3)
    with pytest.raises(ValueError, match="upload limit"):
        parse_csv_headers(b"value\n1\n")


def test_parse_csv_enforces_sample_limit(monkeypatch):
    import semtrace.studio as studio

    monkeypatch.setattr(studio, "MAX_SAMPLES", 1)
    with pytest.raises(ValueError, match="sample limit"):
        parse_numeric_column(b"value\n1\n2\n", "value")



def test_output_csv_rejects_headers_that_collide_or_are_ambiguous():
    with pytest.raises(ValueError, match="collide"):
        build_output_csv([1.0], [1.0], {"original": (True,)})
    with pytest.raises(ValueError, match="ignoring case"):
        build_output_csv([1.0], [1.0], {"Alarm": (True,), "alarm": (False,)})


@pytest.mark.parametrize(
    "name",
    [
        " =HYPERLINK(\\\"https://example.invalid\\\")",
        chr(9) + "=SUM(1,1)",
        chr(13) + chr(10) + "@malicious",
    ],
)
def test_output_csv_neutralizes_formula_like_predicate_headers(name):
    data = build_output_csv([1.0], [1.0], {name: (True,)})
    headers = next(csv.reader(io.StringIO(data.decode("utf-8"))))
    assert headers[-1].startswith("'")

def test_output_csv_rejects_misaligned_sample_arrays():
    with pytest.raises(ValueError, match="sample counts"):
        build_output_csv([1.0, 2.0], [1.0], {})


def test_studio_main_enforces_streamlit_upload_limit_and_local_binding(monkeypatch):
    import sys
    import types

    import semtrace.studio as studio

    monkeypatch.setitem(sys.modules, "streamlit", types.ModuleType("streamlit"))
    captured = {}

    def fake_call(args):
        captured["args"] = args
        return 7

    monkeypatch.setattr(studio.subprocess, "call", fake_call)
    assert studio.main() == 7

    args = captured["args"]
    assert "--server.address=127.0.0.1" in args
    assert f"--server.maxUploadSize={studio.MAX_UPLOAD_BYTES // (1024 * 1024)}" in args
    assert "--browser.gatherUsageStats=false" in args
