import csv
import io

import pytest

from semtrace.core import Predicate, decode_numeric, query_mask
from semtrace.studio import (
    build_output_csv,
    build_result,
    parse_csv,
    parse_numeric_column,
)


def test_parse_csv_accepts_utf8_bom_and_preserves_rows():
    headers, rows = parse_csv(b"\xef\xbb\xbftime,value\n2026-01-01,1.5\n2026-01-02,2.5\n")
    assert headers == ["time", "value"]
    assert len(rows) == 2
    assert parse_numeric_column(rows, "value") == [1.5, 2.5]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"value\n", "no data rows"),
        (b"value,value\n1,2\n", "duplicate"),
        (b"value\n1,2\n", "more fields"),
        (b"value\n1\n\xff", "UTF-8"),
    ],
)
def test_parse_csv_rejects_ambiguous_or_invalid_input(data, message):
    with pytest.raises(ValueError, match=message):
        parse_csv(data)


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
    _, rows = parse_csv(f"value\n1\n{raw}\n".encode())
    with pytest.raises(ValueError, match=message):
        parse_numeric_column(rows, "value")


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
        parse_csv(b"value\\n1\\n")


def test_output_csv_rejects_misaligned_sample_arrays():
    with pytest.raises(ValueError, match="sample counts"):
        build_output_csv([1.0, 2.0], [1.0], {})
