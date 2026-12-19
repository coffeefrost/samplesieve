"""Audit and benchmark the UCI hydraulic-system dataset without merging channels.

The default run samples three explicitly spaced cycles. It is a reproducible
pilot, not a full-dataset or industrial-performance claim. Each sensor and
cycle is encoded independently at its native sample count.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import statistics
import struct
import time
import zipfile
import zlib
from pathlib import Path

from semtrace import decode_numeric, encode, to_bytes, verify

CHANNEL_WIDTHS = {
    "CE": 60, "CP": 60, "EPS1": 6000, "FS1": 600, "FS2": 600,
    "PS1": 6000, "PS2": 6000, "PS3": 6000, "PS4": 6000,
    "PS5": 6000, "PS6": 6000, "SE": 60,
    "TS1": 60, "TS2": 60, "TS3": 60, "TS4": 60, "VS1": 60,
}
CYCLE_COUNT = 2205
PROFILE_COLUMNS = 5
SAMPLE_RATES_HZ = {60: 1, 600: 10, 6000: 100}
CHANNEL_PHYSICAL_QUANTITIES = {
    "CE": "Cooling efficiency (virtual)",
    "CP": "Cooling power (virtual)",
    "EPS1": "Motor power",
    "FS1": "Volume flow",
    "FS2": "Volume flow",
    "PS1": "Pressure",
    "PS2": "Pressure",
    "PS3": "Pressure",
    "PS4": "Pressure",
    "PS5": "Pressure",
    "PS6": "Pressure",
    "SE": "Efficiency factor",
    "TS1": "Temperature",
    "TS2": "Temperature",
    "TS3": "Temperature",
    "TS4": "Temperature",
    "VS1": "Vibration",
}
CHANNEL_UNITS = {
    "CE": "%", "CP": "kW", "EPS1": "W", "FS1": "l/min", "FS2": "l/min",
    "PS1": "bar", "PS2": "bar", "PS3": "bar", "PS4": "bar",
    "PS5": "bar", "PS6": "bar", "SE": "%",
    "TS1": "°C", "TS2": "°C", "TS3": "°C", "TS4": "°C", "VS1": "mm/s",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_cycles(text: str) -> tuple[int, ...]:
    try:
        values = tuple(sorted(set(int(part.strip()) for part in text.split(","))))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("cycles must be comma-separated zero-based integers") from exc
    if not values or any(value < 0 or value >= CYCLE_COUNT for value in values):
        raise argparse.ArgumentTypeError(f"cycle indices must be in [0, {CYCLE_COUNT - 1}]")
    return values


def parse_tolerance_fractions(text: str) -> tuple[float, ...]:
    try:
        values = tuple(float(item.strip()) for item in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "tolerance fractions must be comma-separated numbers"
        ) from exc
    if not values or any(not math.isfinite(x) or x <= 0 or x > 1 for x in values):
        raise argparse.ArgumentTypeError(
            "tolerance fractions must be finite, greater than 0, and at most 1"
        )
    return values


def read_profile(archive: zipfile.ZipFile) -> list[tuple[int, ...]]:
    rows = []
    with archive.open("profile.txt") as source:
        for line_number, raw in enumerate(source, 1):
            try:
                row = tuple(int(value) for value in raw.split())
            except ValueError as exc:
                raise ValueError(f"profile.txt line {line_number} is not five integers") from exc
            if len(row) != PROFILE_COLUMNS:
                raise ValueError(f"profile.txt line {line_number} has {len(row)} columns")
            rows.append(row)
    if len(rows) != CYCLE_COUNT:
        raise ValueError(f"profile row count {len(rows)} != expected {CYCLE_COUNT}")
    return rows


def load_selected_cycles(archive: zipfile.ZipFile, selected: tuple[int, ...]):
    expected = {f"{name}.txt" for name in CHANNEL_WIDTHS} | {
        "profile.txt", "description.txt", "documentation.txt"
    }
    names = archive.namelist()
    if len(names) != len(set(names)) or set(names) != expected:
        missing, extra = sorted(expected - set(names)), sorted(set(names) - expected)
        raise ValueError(f"archive member mismatch; missing={missing}, extra={extra}")
    if archive.testzip() is not None:
        raise ValueError("ZIP CRC validation failed")

    profile = read_profile(archive)
    chosen = set(selected)
    data: dict[str, dict[int, list[float]]] = {}
    audit = {}
    for channel, width in CHANNEL_WIDTHS.items():
        member = f"{channel}.txt"
        cycle_values = {}
        row_count = 0
        with archive.open(member) as source:
            for row_count, raw in enumerate(source, 1):
                fields = raw.rstrip(b"\r\n").split(b"\t")
                if len(fields) != width:
                    raise ValueError(
                        f"{member} row {row_count}: width {len(fields)} != expected {width}"
                    )
                cycle_index = row_count - 1
                if cycle_index in chosen:
                    try:
                        values = [float(field) for field in fields]
                    except ValueError as exc:
                        raise ValueError(f"{member} row {row_count} contains a non-numeric value") from exc
                    if any(not math.isfinite(value) for value in values):
                        raise ValueError(f"{member} row {row_count} contains a non-finite value")
                    cycle_values[cycle_index] = values
        if row_count != CYCLE_COUNT:
            raise ValueError(f"{member} row count {row_count} != expected {CYCLE_COUNT}")
        if set(cycle_values) != chosen:
            raise ValueError(f"{member} did not yield every selected cycle")
        data[channel] = cycle_values
        audit[channel] = {"cycles": row_count, "samples_per_cycle": width, "sampling_rate_hz": SAMPLE_RATES_HZ[width], "physical_quantity": CHANNEL_PHYSICAL_QUANTITIES[channel], "unit": CHANNEL_UNITS[channel]}
    return profile, data, audit


def median_timed(call, repeats: int):
    call()
    samples = []
    result = None
    for _ in range(repeats):
        started = time.perf_counter()
        result = call()
        samples.append((time.perf_counter() - started) * 1000)
    return result, statistics.median(samples)


def benchmark(data, profile, cycles, tolerances, repeats):
    # Optional comparators are imported only when a benchmark is actually run.
    # Archive integrity checks remain usable without installing benchmark extras.
    from gorillacompression import ValuesDecoder, ValuesEncoder
    from floatbungler import chimp, chimp128

    rows = []
    for channel, cycle_map in data.items():
        channel_values = [value for cycle in cycles for value in cycle_map[cycle]]
        channel_range = max(channel_values) - min(channel_values)
        for cycle in cycles:
            values = cycle_map[cycle]
            raw = struct.pack(f">{len(values)}d", *values)
            raw_zlib = zlib.compress(raw)
            gorilla, gorilla_ms = median_timed(
                lambda: ValuesEncoder.encode_all(values), repeats
            )
            if gorilla["nb_values"] != len(values):
                raise AssertionError(f"Gorilla count metadata mismatch: {channel} cycle {cycle}")
            if gorilla["float_format"] != "f64":
                raise AssertionError(f"Unexpected Gorilla float format: {gorilla['float_format']}")
            gorilla_decoded = ValuesDecoder.decode_all(gorilla)
            if gorilla_decoded != values:
                raise AssertionError(f"Gorilla exact round-trip failed: {channel} cycle {cycle}")
            chimp_blob, chimp_ms = median_timed(lambda: chimp.encode(values), repeats)
            if chimp.decode(chimp_blob, len(values)) != values:
                raise AssertionError(f"Chimp exact round-trip failed: {channel} cycle {cycle}")
            chimp128_blob, chimp128_ms = median_timed(lambda: chimp128.encode(values), repeats)
            if chimp128.decode(chimp128_blob, len(values)) != values:
                raise AssertionError(f"Chimp128 exact round-trip failed: {channel} cycle {cycle}")

            for fraction in tolerances:
                tolerance = channel_range * fraction
                record_header = json.dumps(
                    {
                        "schema": "samplesieve-benchmark-record-v1",
                        "channel": channel,
                        "cycle_index": cycle,
                        "sample_count": len(values),
                        "dtype": "float64",
                        "float_format": gorilla["float_format"],
                        "sampling_rate_hz": SAMPLE_RATES_HZ[len(values)],
                        "physical_quantity": CHANNEL_PHYSICAL_QUANTITIES[channel],
                        "unit": CHANNEL_UNITS[channel],
                        "profile": list(profile[cycle]),
                        "tolerance_fraction_of_sampled_channel_range": fraction,
                        "absolute_tolerance": tolerance,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8") + b"\n"
                # Keep the shared metadata header uncompressed and identical for
                # every method. Raw float64 uses zlib as its lossless baseline;
                # Gorilla/Chimp use their native encoded payloads; SampleSieve
                # uses its native container. Do not wrap already-compressed
                # codec payloads in a second zlib layer for the primary comparison.
                framed_zlib_raw = len(record_header) + len(raw_zlib)
                framed_gorilla = len(record_header) + len(gorilla["encoded"])
                framed_chimp = len(record_header) + len(chimp_blob)
                framed_chimp128 = len(record_header) + len(chimp128_blob)
                stream, ss_ms = median_timed(lambda: encode(values, (), tolerance), repeats)
                payload = to_bytes(stream)
                framed_samplesieve = len(record_header) + len(payload)
                report = verify(stream, values)
                decoded = decode_numeric(stream)
                if not report["passed"] or len(decoded) != len(values):
                    raise AssertionError(f"SampleSieve verification failed: {channel} cycle {cycle}")
                observed = max((abs(a - b) for a, b in zip(values, decoded)), default=0.0)
                if observed > tolerance:
                    raise AssertionError(f"SampleSieve tolerance exceeded: {channel} cycle {cycle}")
                rows.append({
                    "channel": channel,
                    "cycle_index": cycle,
                    "profile": list(profile[cycle]),
                    "native_samples": len(values),
                    "sampling_rate_hz": SAMPLE_RATES_HZ[len(values)],
                    "physical_quantity": CHANNEL_PHYSICAL_QUANTITIES[channel],
                    "unit": CHANNEL_UNITS[channel],
                    "tolerance_fraction_of_sampled_channel_range": fraction,
                    "absolute_tolerance": tolerance,
                    "raw_float64_bytes": len(raw),
                    "zlib_raw_bytes": len(raw_zlib),
                    "gorilla_payload_bytes": len(gorilla["encoded"]),
                    "chimp_payload_bytes": len(chimp_blob),
                    "chimp128_payload_bytes": len(chimp128_blob),
                    "samplesieve_container_bytes": len(payload),
                    "zlib_samplesieve_bytes": len(zlib.compress(payload)),
                    "common_record_header_bytes": len(record_header),
                    "framed_zlib_raw_bytes": framed_zlib_raw,
                    "framed_gorilla_bytes": framed_gorilla,
                    "framed_chimp_bytes": framed_chimp,
                    "framed_chimp128_bytes": framed_chimp128,
                    "framed_samplesieve_bytes": framed_samplesieve,
                    "samplesieve_anchors": len(stream.anchors),
                    "samplesieve_observed_max_error": observed,
                    "samplesieve_verified": report["passed"],
                    "gorilla_encode_median_ms": gorilla_ms,
                    "chimp_encode_median_ms": chimp_ms,
                    "chimp128_encode_median_ms": chimp128_ms,
                    "samplesieve_encode_median_ms": ss_ms,
                })
    return rows


def summarize_rows(rows):
    """Return reproducible aggregate size, fidelity, and timing summaries."""
    summary = {}
    fractions = sorted(
        {row["tolerance_fraction_of_sampled_channel_range"] for row in rows},
        key=float,
    )
    for fraction in fractions:
        group = [
            row for row in rows
            if row["tolerance_fraction_of_sampled_channel_range"] == fraction
        ]
        raw_total = sum(row["zlib_raw_bytes"] for row in group)
        samplesieve_total = sum(row["zlib_samplesieve_bytes"] for row in group)
        by_channel = {}
        for row in group:
            totals = by_channel.setdefault(row["channel"], [0, 0])
            totals[0] += row["zlib_samplesieve_bytes"]
            totals[1] += row["zlib_raw_bytes"]
        smaller = sum(samplesieve < raw for samplesieve, raw in by_channel.values())
        larger = sum(samplesieve > raw for samplesieve, raw in by_channel.values())
        framed_codec_keys = {
            "raw_zlib": "framed_zlib_raw_bytes",
            "gorilla_native": "framed_gorilla_bytes",
            "chimp_native": "framed_chimp_bytes",
            "chimp128_native": "framed_chimp128_bytes",
            "samplesieve_native": "framed_samplesieve_bytes",
        }
        framed_totals = {
            codec: sum(row[key] for row in group)
            for codec, key in framed_codec_keys.items()
        }
        raw_by_channel = {}
        framed_by_channel = {codec: {} for codec in framed_codec_keys}
        for row in group:
            channel = row["channel"]
            raw_by_channel[channel] = raw_by_channel.get(channel, 0) + row["framed_zlib_raw_bytes"]
            for codec, key in framed_codec_keys.items():
                framed_by_channel[codec][channel] = (
                    framed_by_channel[codec].get(channel, 0) + row[key]
                )
        framed_channel_comparison = {}
        framed_size_change = {}
        for codec in framed_codec_keys:
            if codec == "raw_zlib":
                framed_channel_comparison[codec] = {
                    "smaller_than_raw_channels": 0,
                    "equal_to_raw_channels": len(raw_by_channel),
                    "larger_than_raw_channels": 0,
                }
                framed_size_change[codec] = 0.0
                continue
            framed_smaller = sum(
                framed_by_channel[codec][channel] < raw_by_channel[channel]
                for channel in raw_by_channel
            )
            framed_larger = sum(
                framed_by_channel[codec][channel] > raw_by_channel[channel]
                for channel in raw_by_channel
            )
            framed_channel_comparison[codec] = {
                "smaller_than_raw_channels": framed_smaller,
                "equal_to_raw_channels": len(raw_by_channel) - framed_smaller - framed_larger,
                "larger_than_raw_channels": framed_larger,
            }
            framed_size_change[codec] = (
                (framed_totals[codec] / framed_totals["raw_zlib"] - 1) * 100
                if framed_totals["raw_zlib"] else None
            )
        summary[str(fraction)] = {
            "result_rows": len(group),
            "common_header_framed_record_bytes_total": framed_totals,
            "common_header_framed_size_change_percent_vs_raw": framed_size_change,
            "common_header_framed_channel_comparison_vs_raw": framed_channel_comparison,
            "verified_rows": sum(bool(row["samplesieve_verified"]) for row in group),
            "all_sampled_point_checks_passed": all(
                bool(row["samplesieve_verified"]) for row in group
            ),
            "zlib_raw_bytes_total": raw_total,
            "zlib_samplesieve_container_bytes_total": samplesieve_total,
            "zlib_samplesieve_size_change_percent": (
                (samplesieve_total / raw_total - 1) * 100 if raw_total else None
            ),
            "channels_with_smaller_samplesieve_output": smaller,
            "channels_with_equal_output": len(by_channel) - smaller - larger,
            "channels_with_larger_samplesieve_output": larger,
            "median_samplesieve_encode_ms": statistics.median(
                row["samplesieve_encode_median_ms"] for row in group
            ),
            "median_gorilla_encode_ms": statistics.median(
                row["gorilla_encode_median_ms"] for row in group
            ),
            "median_chimp_encode_ms": statistics.median(
                row["chimp_encode_median_ms"] for row in group
            ),
            "median_chimp128_encode_ms": statistics.median(
                row["chimp128_encode_median_ms"] for row in group
            ),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cycles", type=parse_cycles, default=parse_cycles("0,1102,2204"))
    parser.add_argument("--tolerance-fractions", default="0.001,0.01,0.05")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    try:
        tolerances = parse_tolerance_fractions(args.tolerance_fractions)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    archive_hash = sha256(args.archive)
    with zipfile.ZipFile(args.archive) as archive:
        profile, data, audit = load_selected_cycles(archive, args.cycles)
        documentation = archive.read("documentation.txt").decode("latin1")
    rows = benchmark(data, profile, args.cycles, tolerances, args.repeats)
    args.output.mkdir(parents=True, exist_ok=True)
    csv_path = args.output / "uci-hydraulic-results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = {
        "source": "UCI Machine Learning Repository dataset 447",
        "doi": "10.24432/C5CW21",
        "license": "CC BY 4.0 (as stated by UCI metadata; retain attribution)",
        "archive": args.archive.name,
        "archive_bytes": args.archive.stat().st_size,
        "archive_sha256": archive_hash,
        "archive_crc_check": "passed",
        "expected_cycles": CYCLE_COUNT,
        "selected_cycle_indices_zero_based": list(args.cycles),
        "channel_audit": audit,
        "profile_columns": [
            "cooler_condition_percent", "valve_condition_percent",
            "internal_pump_leakage", "accumulator_pressure_bar", "stable_flag",
        ],
        "tolerance_fractions_of_selected_channel_range": list(tolerances),
        "repeats_after_one_warmup": args.repeats,
        "python": platform.python_version(),
        "documentation_excerpt": documentation[:1200],
        "result_rows": len(rows),
        "common_record_header_fields": [
            "schema", "channel", "cycle_index", "sample_count", "dtype",
            "float_format", "sampling_rate_hz", "physical_quantity", "unit", "profile",
            "tolerance_fraction_of_sampled_channel_range", "absolute_tolerance",
        ],
        "common_record_header_note": "The identical JSON metadata header is counted uncompressed for every method. Raw float64 values use zlib as the lossless baseline; Gorilla, Chimp, Chimp128, and SampleSieve use their native payload/container bytes. No second zlib layer is applied to the native codec payloads. No wall-clock timestamp or external historian envelope is available in this dataset.",
        "aggregate_summary_by_tolerance_fraction": summarize_rows(rows),
        "limitations": [
            "Only explicitly selected cycles are benchmarked; this is not a full 2,205-cycle evaluation.",
            "Channels and cycles are encoded independently at native sample counts; no resampling or concatenation.",
            "No timestamps are supplied in these files; sample indices are within-cycle positions only.",
            "Tolerance fractions are experimental sensitivity settings, not operational alarm limits.",
            "Lossless codec payloads and SampleSieve containers are value-codec sizes, not complete historian records.",
            "No predicate masks are registered because the source does not define operational alarm thresholds.",
            "Chimp and Chimp128 are implementation-specific baselines; exact local round-trip is checked.",
            "This laboratory test-rig dataset is not customer production telemetry.",
        ],
        "csv_sha256": sha256(csv_path),
    }
    report_path = args.output / "uci-hydraulic-report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "archive_sha256": archive_hash,
        "selected_cycles": list(args.cycles),
        "channels": len(audit),
        "result_rows": len(rows),
        "csv": str(csv_path),
        "report": str(report_path),
    }, indent=2))


if __name__ == "__main__":
    main()
