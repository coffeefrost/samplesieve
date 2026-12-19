"""Local, browser-based evaluation workbench for SampleSieve.

The optional Streamlit dependency is imported only when the workbench is run.
All uploaded CSV processing stays in this local Python process.
"""
from __future__ import annotations

import csv
import io
import json
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Sequence

from semtrace.core import Predicate, encode, to_bytes, verify

MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_SAMPLES = 100_000
MAX_PREDICATES = 8


def _csv_text(data: bytes) -> str:
    if not isinstance(data, bytes):
        raise TypeError("CSV input must be bytes")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"CSV exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB upload limit")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc


def _validate_headers(headers: list[str] | None) -> list[str]:
    if not headers or any(not isinstance(name, str) or not name.strip() for name in headers):
        raise ValueError("CSV must contain non-empty column headers")
    if len(set(headers)) != len(headers):
        raise ValueError("CSV contains duplicate column headers")
    return list(headers)


def parse_csv_headers(data: bytes) -> list[str]:
    """Read and validate only the CSV header; do not materialize data rows."""
    try:
        reader = csv.reader(io.StringIO(_csv_text(data), newline=""))
        return _validate_headers(next(reader, None))
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc


def parse_numeric_column(data: bytes, column: str) -> list[float]:
    """Stream-parse one selected numeric column, retaining only its float values."""
    try:
        reader = csv.reader(io.StringIO(_csv_text(data), newline=""))
        headers = _validate_headers(next(reader, None))
        if column not in headers:
            raise ValueError(f"CSV does not contain column {column!r}")
        column_index = headers.index(column)
        values: list[float] = []
        for row_number, row in enumerate(reader, start=2):
            if row_number > MAX_SAMPLES + 1:
                raise ValueError(f"CSV exceeds the {MAX_SAMPLES:,}-row sample limit")
            if len(row) != len(headers):
                relation = "more" if len(row) > len(headers) else "fewer"
                raise ValueError(
                    f"CSV row {row_number} has {relation} fields than the header"
                )
            raw = row[column_index]
            if not raw.strip():
                raise ValueError(f"Column {column!r} is blank at CSV row {row_number}")
            try:
                value = float(raw)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"Column {column!r} is not numeric at CSV row {row_number}: {raw!r}"
                ) from exc
            if not math.isfinite(value):
                raise ValueError(f"Column {column!r} is non-finite at CSV row {row_number}")
            values.append(value)
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc
    if not values:
        raise ValueError("CSV contains a header but no data rows")
    return values


def build_result(
    values: Sequence[float], predicates: Sequence[Predicate], tolerance: float
) -> dict:
    """Run the reference codec and return measured, reproducible local results."""
    stream = encode(values, predicates, tolerance=tolerance)
    checked = verify(stream, values)
    container = to_bytes(stream)
    raw_numeric = struct.pack(f">{len(values)}d", *values)
    compressed_raw = zlib.compress(raw_numeric)
    compressed_container = zlib.compress(container)
    return {
        "stream": stream,
        "verification": checked,
        "container": container,
        "raw_numeric_bytes": len(raw_numeric),
        "zlib_raw_numeric_bytes": len(compressed_raw),
        "container_bytes": len(container),
        "zlib_container_bytes": len(compressed_container),
        "anchor_count": len(stream.anchors),
    }


def build_output_csv(
    values: Sequence[float], reconstructed: Sequence[float], masks: dict[str, Sequence[bool]]
) -> bytes:
    """Create a row-aligned verification export."""
    if len(values) != len(reconstructed):
        raise ValueError("original and reconstructed sample counts must match")
    if any(len(mask) != len(values) for mask in masks.values()):
        raise ValueError("every predicate mask must match the sample count")
    mask_names = list(masks)
    if any(not isinstance(name, str) or not name.strip() for name in mask_names):
        raise ValueError("predicate export headers must be non-empty strings")
    folded_names = [name.casefold() for name in mask_names]
    if len(set(folded_names)) != len(folded_names):
        raise ValueError("predicate export headers must be unique ignoring case")
    reserved_headers = {"sample_index", "original", "reconstructed", "absolute_error"}
    if any(name in reserved_headers for name in folded_names):
        raise ValueError("predicate export headers cannot collide with standard CSV columns")
    # Spreadsheet applications may interpret formula-leading CSV headers as formulas.
    # Prefix those names with an apostrophe so the downloaded report opens as text.
    export_mask_names = [
        "'" + name
        if name.lstrip().startswith(("=", "+", "-", "@"))
        else name
        for name in mask_names
    ]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["sample_index", "original", "reconstructed", "absolute_error", *export_mask_names])
    for index, (original, approximate) in enumerate(zip(values, reconstructed)):
        writer.writerow([
            index,
            format(original, ".17g"),
            format(approximate, ".17g"),
            format(abs(original - approximate), ".17g"),
            *(int(mask[index]) for mask in masks.values()),
        ])
    return output.getvalue().encode("utf-8")


def main() -> int:
    """Launch the optional local Streamlit workbench."""
    try:
        import streamlit  # noqa: F401
    except ImportError:
        print(
            "SampleSieve Studio requires the optional dependency. Install it with:\n"
            "  python -m pip install -e '.[studio]'",
            file=sys.stderr,
        )
        return 1
    return subprocess.call([
        sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve()),
        "--server.address=127.0.0.1",
        f"--server.maxUploadSize={MAX_UPLOAD_BYTES // (1024 * 1024)}",
        "--browser.gatherUsageStats=false",
    ])


def run_app() -> None:
    """Render the local browser UI. Called by Streamlit, not imported by the core."""
    import pandas as pd
    import streamlit as st

    from semtrace.core import decode_numeric

    st.set_page_config(page_title="SampleSieve Studio", page_icon="🧪", layout="wide")
    st.title("SampleSieve Studio")
    st.caption("Local CSV evaluation · experimental reference codec · no cloud upload")

    st.info(
        "Your CSV is processed by this local Python process. This v1 workbench preserves "
        "row order only: timestamps, units, quality flags, and irregular time intervals "
        "are not retained or interpreted. It is an offline research tool, not a production "
        "alarm, historian, or control system."
    )

    uploaded = st.file_uploader("Choose a UTF-8 CSV file", type=["csv"])
    if uploaded is None:
        st.markdown(
            "1. Export a representative numeric time-series CSV.\n"
            "2. Upload it here and select the signal column.\n"
            "3. Set an absolute numeric error tolerance and optional event predicates.\n"
            "4. Run the check and export the verification files."
        )
        return

    try:
        csv_data = uploaded.getvalue()
        headers = parse_csv_headers(csv_data)
    except (TypeError, ValueError) as exc:
        st.error(str(exc))
        return

    st.caption(f"CSV contains {len(headers)} columns. Select one numeric signal column.")
    value_column = st.selectbox("Numeric signal column", headers)
    try:
        values = parse_numeric_column(csv_data, value_column)
    except ValueError as exc:
        st.error(str(exc))
        return

    left, right = st.columns(2)
    with left:
        tolerance = st.number_input(
            "Maximum allowed absolute numeric error",
            min_value=0.0,
            value=0.0,
            step=0.1,
            help="Uses the signal's own units. This is an offline sampled-point error bound.",
        )
    with right:
        predicate_count = st.number_input(
            "Registered event predicates", min_value=0, max_value=MAX_PREDICATES,
            value=1, step=1,
        )

    predicates: list[Predicate] = []
    for index in range(int(predicate_count)):
        st.markdown(f"**Event rule {index + 1}**")
        c1, c2, c3 = st.columns([2, 1, 2])
        with c1:
            name = st.text_input(
                "Name", value=f"event_{index + 1}", key=f"predicate_name_{index}"
            )
        with c2:
            op = st.selectbox(
                "Condition", ["ge", "gt", "le", "lt", "eq"], key=f"predicate_op_{index}"
            )
        with c3:
            threshold = st.number_input(
                "Threshold", value=0.0, key=f"predicate_value_{index}"
            )
        try:
            predicates.append(Predicate(name, op, threshold))
        except ValueError as exc:
            st.error(f"Event rule {index + 1}: {exc}")

    if len({predicate.name for predicate in predicates}) != len(predicates):
        st.error("Event rule names must be unique.")
        return

    if st.button("Run local evaluation", type="primary", disabled=len(predicates) != int(predicate_count)):
        try:
            result = build_result(values, predicates, float(tolerance))
            stream = result["stream"]
            reconstructed = decode_numeric(stream)
            checked = result["verification"]
            if not checked["passed"]:
                st.error("Verification failed. Do not use this result.")
                st.json(checked)
                return

            st.success("Verification passed for the selected samples and registered predicates.")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Samples", f"{len(values):,}")
            m2.metric("Numeric anchors", f"{result['anchor_count']:,}")
            m3.metric("Max observed error", f"{checked['numeric_max_error']:.8g}")
            m4.metric("Encoded container", f"{result['container_bytes']:,} B")

            st.subheader("Size measurements")
            size_frame = pd.DataFrame([
                {"Representation": "Raw numeric float64 only", "Bytes": result["raw_numeric_bytes"]},
                {"Representation": "zlib(raw numeric only)", "Bytes": result["zlib_raw_numeric_bytes"]},
                {"Representation": "SampleSieve container (includes masks + metadata)", "Bytes": result["container_bytes"]},
                {"Representation": "zlib(SampleSieve container)", "Bytes": result["zlib_container_bytes"]},
            ])
            st.dataframe(size_frame, hide_index=True, use_container_width=True)
            st.caption(
                "These are not fully like-for-like: raw baselines contain numeric values only, "
                "while the SampleSieve container also includes anchors, predicate metadata, "
                "and exact masks. No timestamps, indexes, transport framing, or database "
                "overheads are included."
            )

            st.subheader("Signal reconstruction")
            stride = max(1, math.ceil(len(values) / 10_000))
            indices = list(range(0, len(values), stride))
            if indices[-1] != len(values) - 1:
                indices.append(len(values) - 1)
            chart = pd.DataFrame({
                "Original": [values[i] for i in indices],
                "Reconstructed": [reconstructed[i] for i in indices],
            }, index=indices)
            st.line_chart(chart)
            st.caption(
                f"Chart displays at most 10,001 representative points; downloadable CSV "
                f"contains all {len(values):,} samples."
            )

            masks = {name: mask for name, mask in stream.masks}
            csv_bytes = build_output_csv(values, reconstructed, masks)
            report = {
                "product": "SampleSieve Studio",
                "status": "experimental_local_evaluation",
                "sample_count": len(values),
                "signal_column": value_column,
                "tolerance": float(tolerance),
                "anchor_count": result["anchor_count"],
                "verification": checked,
                "sizes_bytes": {
                    "raw_numeric_float64_only": result["raw_numeric_bytes"],
                    "zlib_raw_numeric_only": result["zlib_raw_numeric_bytes"],
                    "samplesieve_container_with_masks_metadata": result["container_bytes"],
                    "zlib_samplesieve_container": result["zlib_container_bytes"],
                },
                "registered_predicates": [
                    {"name": p.name, "operator": p.op, "threshold": p.value}
                    for p in predicates
                ],
                "limitations": [
                    "Sample-index v1; timestamps and irregular intervals are not preserved.",
                    "Only explicitly registered predicates have exact masks.",
                    "No behavior between sampled points is guaranteed.",
                    "Not a production, alarm, safety, or historian component.",
                    "Size comparisons omit timestamps, indexes, transport and database overhead.",
                ],
            }
            st.download_button(
                "Download all-sample verification CSV",
                data=csv_bytes,
                file_name="samplesieve-verification.csv",
                mime="text/csv",
            )
            st.download_button(
                "Download evaluation report (JSON)",
                data=json.dumps(report, indent=2, allow_nan=False).encode("utf-8"),
                file_name="samplesieve-evaluation-report.json",
                mime="application/json",
            )
        except (TypeError, ValueError, OverflowError, struct.error) as exc:
            st.error(f"Evaluation could not be completed: {exc}")


if __name__ == "__main__":
    run_app()
