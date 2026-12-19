"""Benchmark representative NASA IMS bearing snapshots without joining files.

The three source experiments are kept separate. For each experiment, the
first, middle, and last timestamp-named snapshot are selected. Each channel is
benchmarked as an independent 20,480-sample series.

Tolerance values are sensitivity settings expressed as fractions of each
channel's observed range. They are not physical error budgets or alarm limits.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import re
import statistics
import struct
import time
import zlib
from pathlib import Path
from importlib.metadata import version

from floatbungler import chimp, chimp128
from gorillacompression import ValuesDecoder, ValuesEncoder
from semtrace import decode_numeric, encode, to_bytes, verify

EXPERIMENT_CHANNELS = {"1st_test": 8, "2nd_test": 4, "3rd_test": 4}
EXPECTED_ROWS = 20_480
TIMESTAMP_RE = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})\.(\d{2})\.(\d{2})\.(\d{2})$")
TOLERANCE_FRACTIONS = (0.001, 0.01, 0.05)


def timed(call, repeats: int, warmups: int = 1):
    for _ in range(warmups):
        call()
    samples = []
    result = None
    for _ in range(repeats):
        started = time.perf_counter()
        result = call()
        samples.append((time.perf_counter() - started) * 1000)
    return result, statistics.median(samples)


def parse_timestamp(filename: str) -> str:
    match = TIMESTAMP_RE.fullmatch(filename)
    if not match:
        raise ValueError(f"not a timestamp-named snapshot: {filename}")
    # Preserve the source's timezone-unspecified wall-clock timestamp.
    return "-".join(match.group(1, 2, 3)) + "T" + ":".join(match.group(4, 5, 6))


def load_snapshot(path: Path, expected_channels: int) -> list[list[float]]:
    columns = [[] for _ in range(expected_channels)]
    rows = 0
    with path.open("r", encoding="utf-8", errors="strict") as stream:
        for line_number, line in enumerate(stream, 1):
            stripped = line.strip()
            if not stripped:
                continue
            tokens = re.split(r"[,\s]+", stripped)
            if len(tokens) != expected_channels:
                raise ValueError(
                    f"{path}:{line_number}: expected {expected_channels} columns, got {len(tokens)}"
                )
            try:
                values = [float(token) for token in tokens]
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number}: non-numeric value") from exc
            if not all(math.isfinite(value) for value in values):
                raise ValueError(f"{path}:{line_number}: non-finite value")
            for index, value in enumerate(values):
                columns[index].append(value)
            rows += 1
    if rows != EXPECTED_ROWS:
        raise ValueError(f"{path}: expected {EXPECTED_ROWS} rows, got {rows}")
    if any(len(column) != EXPECTED_ROWS for column in columns):
        raise ValueError(f"{path}: inconsistent channel lengths")
    return columns


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def benchmark_channel(values: list[float], repeats: int) -> list[dict]:
    raw = struct.pack(f">{len(values)}d", *values)
    zlib_raw = len(zlib.compress(raw))

    gorilla_payload, gorilla_encode_ms = timed(
        lambda: ValuesEncoder.encode_all(values), repeats
    )
    gorilla_decoded, gorilla_decode_ms = timed(
        lambda: ValuesDecoder.decode_all(gorilla_payload), repeats
    )
    if gorilla_decoded != values:
        raise AssertionError("Gorilla did not round-trip exactly")

    chimp_payload, chimp_encode_ms = timed(lambda: chimp.encode(values), repeats)
    chimp_decoded, chimp_decode_ms = timed(
        lambda: chimp.decode(chimp_payload, len(values)), repeats
    )
    if chimp_decoded != values:
        raise AssertionError("Chimp did not round-trip exactly")

    chimp128_payload, chimp128_encode_ms = timed(
        lambda: chimp128.encode(values), repeats
    )
    chimp128_decoded, chimp128_decode_ms = timed(
        lambda: chimp128.decode(chimp128_payload, len(values)), repeats
    )
    if chimp128_decoded != values:
        raise AssertionError("Chimp128 did not round-trip exactly")

    value_range = max(values) - min(values)
    scale = value_range if value_range > 0 else max(abs(values[0]), 1.0)
    rows = []
    for fraction in TOLERANCE_FRACTIONS:
        tolerance = max(scale * fraction, 1e-15)
        stream, samplesieve_encode_ms = timed(
            lambda: encode(values, (), tolerance), repeats
        )
        blob = to_bytes(stream)
        decoded, samplesieve_decode_ms = timed(
            lambda: decode_numeric(stream), repeats
        )
        report = verify(stream, values)
        max_error = max(
            (abs(original - reconstructed)
             for original, reconstructed in zip(values, decoded)),
            default=0.0,
        )
        if len(decoded) != len(values) or not report["passed"] or max_error > tolerance:
            raise AssertionError(
                f"SampleSieve verification failed: tolerance={tolerance}, report={report}"
            )
        rows.append({
            "tolerance_fraction_of_channel_range": fraction,
            "absolute_tolerance": tolerance,
            "samplesieve_anchor_count": len(stream.anchors),
            "samplesieve_container_bytes": len(blob),
            "zlib_samplesieve_container_bytes": len(zlib.compress(blob)),
            "samplesieve_encode_median_ms": samplesieve_encode_ms,
            "samplesieve_decode_median_ms": samplesieve_decode_ms,
            "samplesieve_measured_max_abs_error": max_error,
            "samplesieve_bound_verified": True,
            "raw_float64_bytes": len(raw),
            "zlib_raw_float64_bytes": zlib_raw,
            "gorilla_payload_bytes": len(gorilla_payload["encoded"]),
            "zlib_gorilla_payload_bytes": len(zlib.compress(gorilla_payload["encoded"])),
            "gorilla_encode_median_ms": gorilla_encode_ms,
            "gorilla_decode_median_ms": gorilla_decode_ms,
            "chimp_payload_bytes": len(chimp_payload),
            "zlib_chimp_payload_bytes": len(zlib.compress(chimp_payload)),
            "chimp_encode_median_ms": chimp_encode_ms,
            "chimp_decode_median_ms": chimp_decode_ms,
            "chimp128_payload_bytes": len(chimp128_payload),
            "zlib_chimp128_payload_bytes": len(zlib.compress(chimp128_payload)),
            "chimp128_encode_median_ms": chimp128_encode_ms,
            "chimp128_decode_median_ms": chimp128_decode_ms,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least one")

    output_rows = []
    selection = {}
    for experiment, channels in EXPERIMENT_CHANNELS.items():
        folder = args.root / experiment
        snapshots = sorted(
            path for path in folder.rglob("*")
            if path.is_file() and TIMESTAMP_RE.fullmatch(path.name)
        )
        if not snapshots:
            raise ValueError(f"no timestamped snapshots found for {experiment}")
        indices = sorted({0, len(snapshots) // 2, len(snapshots) - 1})
        selected = [snapshots[index] for index in indices]
        selection[experiment] = {
            "actual_timestamped_snapshot_count": len(snapshots),
            "selected_positions": ["first", "middle", "last"],
            "selected_filenames": [path.name for path in selected],
            "expected_channels_from_readme": channels,
            "samples_per_channel": EXPECTED_ROWS,
        }
        for position, path in zip(("first", "middle", "last"), selected):
            columns = load_snapshot(path, channels)
            for channel_index, values in enumerate(columns, 1):
                for result in benchmark_channel(values, args.repeats):
                    output_rows.append({
                        "experiment": experiment,
                        "snapshot_position": position,
                        "source_filename": path.name,
                        "filename_timestamp_timezone": "unspecified",
                        "channel_index_1_based": channel_index,
                        "sample_count": len(values),
                        **result,
                    })

    fields = list(output_rows[0])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    report = {
        "dataset": {
            "name": "NASA IMS Bearings",
            "source_url": "https://data.nasa.gov/docs/legacy/IMS.zip",
            "archive_sha256": sha256(args.archive),
            "readme_source": "IMS/Readme Document for IMS Bearing Data.pdf",
            "readme_claims": {
                "snapshot_rows": EXPECTED_ROWS,
                "experiments": {
                    "1st_test": {"snapshots": 2156, "channels": 8},
                    "2nd_test": {"snapshots": 984, "channels": 4},
                    "3rd_test": {"snapshots": 4448, "channels": 4},
                },
                "nominal_sample_rate_hz": 20000,
            },
            "actual_selection": selection,
            "source_timestamps": "Filename wall-clock strings; timezone unspecified.",
            "channel_identity": "Column indices only; no physical x/y mapping inferred.",
        },
        "protocol": {
            "python_version": platform.python_version(),
            "gorillacompression_version": version("gorillacompression"),
            "floatbungler_version": version("floatbungler"),
            "warmups": 1,
            "timed_repeats": args.repeats,
            "tolerance_fractions_of_each_channel_range": list(TOLERANCE_FRACTIONS),
            "tolerance_interpretation": (
                "Sensitivity sweep only. The README does not define engineering "
                "error budgets or alarm thresholds for these channel values."
            ),
            "comparisons": (
                "Raw float64 and zlib(raw) are byte baselines; Gorilla, Chimp, "
                "and Chimp128 are lossless; SampleSieve is bounded-error. "
                "Codec payload/container byte counts are not a complete timestamped "
                "telemetry storage format or common database envelope."
            ),
            "registered_predicate_masks": (
                "Not benchmarked: no authoritative per-channel alarm thresholds "
                "or event labels were supplied."
            ),
            "sample_scope": (
                "First, middle, and last snapshot from each experiment; every "
                "channel in each selected snapshot. Not a full archive-wide codec run."
            ),
        },
        "results": {
            "series_count": sum(EXPERIMENT_CHANNELS[e] * 3 for e in EXPERIMENT_CHANNELS),
            "rows": len(output_rows),
            "sampled_point_error_checks_passed": all(
                row["samplesieve_bound_verified"] for row in output_rows
            ),
        },
    }
    args.json_output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
