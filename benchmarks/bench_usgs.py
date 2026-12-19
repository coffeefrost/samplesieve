"""Benchmark SampleSieve against lossless codecs on a captured USGS series.

The tolerance sweep is a sensitivity analysis, not a claim that any one
hydrologic error budget is universally appropriate. Registered masks are exact
for the explicitly declared discharge thresholds.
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
import zlib
from pathlib import Path
from importlib.metadata import version

from semtrace import Predicate, decode_numeric, encode, query_mask, to_bytes, verify

if __package__:
    from benchmarks.event_fidelity import compare_masks
else:  # Direct invocation: python benchmarks/bench_usgs.py
    from event_fidelity import compare_masks

# The executable reference is deliberately a separate historian-style
# comparison, not part of the production SampleSieve codec.
if __package__:
    from benchmarks.snapshot_previous import (
        compress_previous_snapshot,
        max_abs_error,
    )
else:  # Direct invocation: python benchmarks/bench_usgs.py
    from snapshot_previous import compress_previous_snapshot, max_abs_error


def timed(call, repeats: int, warmups: int = 2):
    for _ in range(warmups):
        call()
    samples = []
    result = None
    for _ in range(repeats):
        started = time.perf_counter()
        result = call()
        samples.append((time.perf_counter() - started) * 1000)
    return result, statistics.median(samples)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def timestamp_to_epoch_microseconds(value: str) -> int:
    """Convert a timezone-aware ISO timestamp to exact integer UTC microseconds."""
    from datetime import datetime, timezone

    import re

    if not isinstance(value, str):
        raise ValueError("timestamp must be timezone-aware ISO-8601 text")
    fractional = re.search(r"[Tt ]\d{2}:\d{2}:\d{2}[.,](\d+)", value)
    if fractional and len(fractional.group(1)) > 6:
        raise ValueError("timestamp precision finer than one microsecond is unsupported")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("timestamp must be timezone-aware ISO-8601 text") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    utc = parsed.astimezone(timezone.utc)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    delta = utc - epoch
    return (
        delta.days * 86_400_000_000
        + delta.seconds * 1_000_000
        + delta.microseconds
    )


def timestamped_anchor_frame(
    anchors: tuple[tuple[int, float], ...],
) -> bytes:
    """Pack both methods into one synthetic timestamp/value comparison frame.

    The frame is 12 bytes of header (magic + uint64 count), then one 16-byte
    record per anchor (signed int64 UTC microseconds + float64 value). This is
    a common comparison envelope, not either algorithm's native wire format.
    """
    if len(anchors) > 100_000:
        raise ValueError("anchor count exceeds comparison-frame limit")
    payload = bytearray(struct.pack(">4sQ", b"TSF1", len(anchors)))
    for timestamp_us, value in anchors:
        if isinstance(timestamp_us, bool) or not isinstance(timestamp_us, int):
            raise ValueError("frame timestamps must be integer UTC microseconds")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("frame values must be numeric")
        try:
            numeric_value = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError("frame values must be finite float64 numbers") from exc
        if not math.isfinite(numeric_value):
            raise ValueError("frame values must be finite")
        try:
            payload.extend(struct.pack(">qd", timestamp_us, numeric_value))
        except struct.error as exc:
            raise ValueError("anchor is outside the comparison-frame range") from exc
    return bytes(payload)


def load_series(csv_path: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    required_columns = {
        "time", "value", "unit_of_measure", "monitoring_location_id",
        "parameter_code", "time_series_id", "approval_status", "qualifier",
    }
    with csv_path.open(encoding="utf-8", newline="") as csv_handle:
        reader = csv.DictReader(csv_handle)
        if (
            not reader.fieldnames
            or len(reader.fieldnames) != len(set(reader.fieldnames))
            or not required_columns.issubset(reader.fieldnames)
        ):
            raise ValueError("USGS CSV is missing required or has duplicate columns")
        rows = list(reader)
    if not rows:
        raise ValueError("USGS CSV contains no observations")
    expected = manifest["observation_count"]
    if len(rows) != expected:
        raise ValueError(f"CSV row count {len(rows)} does not match manifest {expected}")
    if manifest["missing_value_count"] != 0:
        raise ValueError("this benchmark requires an explicit missing-value policy")
    expected_site = manifest["query"]["monitoring_location_id"]
    expected_parameter = manifest["query"]["parameter_code"]
    for row in rows:
        if row["monitoring_location_id"] != expected_site or row["parameter_code"] != expected_parameter:
            raise ValueError("CSV station/parameter identity does not match the manifest")

    # SampleSieve v1 encodes one numeric sequence, not multiple interleaved
    # USGS time series. Refuse to merge series even when their timestamps do
    # not collide; doing so would create false neighbors in the sample index.
    series_ids = {row["time_series_id"] for row in rows}
    if (
        len(series_ids) != 1
        or not isinstance(next(iter(series_ids)), str)
        or not next(iter(series_ids)).strip()
    ):
        raise ValueError("benchmark requires exactly one non-empty USGS time series")

    pages = manifest.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("manifest must contain at least one raw USGS page")
    source_root = manifest_path.parent.resolve()
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("file"), str):
            raise ValueError("manifest contains a malformed raw page entry")
        raw_path = (source_root / page["file"]).resolve()
        if raw_path == source_root or not raw_path.is_relative_to(source_root):
            raise ValueError("raw USGS page path must remain inside the dataset directory")
        if not raw_path.is_file() or sha256(raw_path) != page.get("sha256"):
            raise ValueError(f"raw USGS page checksum mismatch: {page['file']}")
        if raw_path.stat().st_size != page.get("bytes"):
            raise ValueError(f"raw USGS page byte count mismatch: {page['file']}")

    # Verify the CSV is the exact documented field projection of the
    # checksum-verified raw source pages; matching independent hashes alone
    # would not prove that the derived CSV actually came from these pages.
    projected_rows = []
    csv_columns = [
        "time", "value", "unit_of_measure", "monitoring_location_id",
        "parameter_code", "time_series_id", "approval_status", "qualifier",
    ]
    for page in pages:
        raw_path = (source_root / page["file"]).resolve()
        try:
            document = json.loads(raw_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"raw USGS page is not valid JSON: {page['file']}") from exc
        if (
            not isinstance(document, dict)
            or document.get("type") != "FeatureCollection"
            or not isinstance(document.get("features"), list)
        ):
            raise ValueError(f"raw USGS page is not a GeoJSON FeatureCollection: {page['file']}")
        selected_series_id = manifest.get("selected_time_series_id")
        for feature in document["features"]:
            if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
                raise ValueError(f"raw USGS page contains a malformed feature: {page['file']}")
            properties = feature["properties"]
            if selected_series_id is not None and properties.get("time_series_id") != selected_series_id:
                continue
            projected_rows.append({
                column: "" if properties.get(column) is None else str(properties[column])
                for column in csv_columns
            })
    if len(projected_rows) != len(rows) or any(
        any(row.get(column, "") != projected[column] for column in csv_columns)
        for row, projected in zip(rows, projected_rows)
    ):
        raise ValueError("CSV does not match the raw USGS observation projection")

    times = [row["time"] for row in rows]
    # The comparison frame stores integer microseconds. Reject finer source
    # precision instead of silently truncating distinct instants in datetime.
    for timestamp in times:
        timestamp_to_epoch_microseconds(timestamp)
    from datetime import datetime, timezone
    try:
        parsed = [
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            for value in times
        ]
        coverage = manifest["timestamp_coverage_utc"]
        expected_first = datetime.fromisoformat(
            coverage["first"].replace("Z", "+00:00")
        )
        expected_last = datetime.fromisoformat(
            coverage["last"].replace("Z", "+00:00")
        )
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("manifest or CSV timestamp coverage is malformed") from exc
    except ValueError as exc:
        raise ValueError("manifest or CSV contains an invalid timestamp") from exc

    if any(value.tzinfo is None or value.utcoffset() is None for value in parsed):
        raise ValueError("USGS timestamps must include a timezone")
    if (
        expected_first.tzinfo is None
        or expected_last.tzinfo is None
        or expected_first.utcoffset() is None
        or expected_last.utcoffset() is None
    ):
        raise ValueError("manifest timestamp coverage must include timezones")
    parsed = [value.astimezone(timezone.utc) for value in parsed]
    expected_first = expected_first.astimezone(timezone.utc)
    expected_last = expected_last.astimezone(timezone.utc)
    if (
        parsed != sorted(parsed)
        or len(set(parsed)) != len(parsed)
        or parsed[0] != expected_first
        or parsed[-1] != expected_last
    ):
        raise ValueError("timestamps must be unique, ordered, and match manifest coverage")
    intervals = [
        (right - left).total_seconds()
        for left, right in zip(parsed, parsed[1:])
    ]

    try:
        values = [float(row["value"]) for row in rows]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("USGS values must be finite numbers") from exc
    if any(not math.isfinite(value) for value in values):
        raise ValueError("USGS values must be finite")
    if any(row["approval_status"] != "Approved" for row in rows):
        raise ValueError("unexpected non-approved observation in benchmark input")
    units = {row["unit_of_measure"] for row in rows}
    if len(units) != 1 or not isinstance(next(iter(units)), str) or not next(iter(units)).strip():
        raise ValueError("benchmark requires one non-empty consistent unit")
    return manifest, values, times, intervals, next(iter(units))


def validate_sweep(thresholds, tolerances):
    """Validate explicit per-dataset predicate thresholds and error budgets."""
    thresholds = tuple(thresholds)
    tolerances = tuple(tolerances)
    if (
        not thresholds
        or any(not math.isfinite(value) for value in thresholds)
        or len({f"{value:g}" for value in thresholds}) != len(thresholds)
    ):
        raise ValueError("thresholds must be finite and unique")
    if (
        not tolerances
        or any(not math.isfinite(value) or value <= 0 for value in tolerances)
        or len(set(tolerances)) != len(tolerances)
    ):
        raise ValueError("tolerances must be finite, positive, and unique")
    return thresholds, tolerances


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument(
        "--thresholds", type=float, nargs="+", default=(8000.0, 9000.0),
        help="explicit discharge thresholds for exact registered masks",
    )
    parser.add_argument(
        "--tolerances", type=float, nargs="+", default=(10.0, 25.0, 50.0, 100.0),
        help="maximum absolute-error tolerances in the source unit",
    )
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    try:
        thresholds, tolerances = validate_sweep(args.thresholds, args.tolerances)
    except ValueError as exc:
        parser.error(str(exc))

    from gorillacompression import ValuesDecoder, ValuesEncoder
    from floatbungler import chimp, chimp128

    manifest, values, timestamps, intervals, unit = load_series(args.input, args.manifest)
    csv_digest = sha256(args.input)
    if csv_digest != manifest["derived_csv"]["sha256"]:
        raise ValueError("derived CSV checksum does not match the manifest")
    raw = struct.pack(f">{len(values)}d", *values)
    predicates = tuple(
        Predicate(f"discharge_ge_{threshold:g}", "ge", threshold)
        for threshold in thresholds
    )
    predicate_masks = {
        predicate.name: tuple(predicate.evaluate(value) for value in values)
        for predicate in predicates
    }

    # The SampleSieve v1 geometry uses sample index as its x-coordinate. A
    # direct comparison with timestamp-aware previous-Snapshot geometry is
    # equivalent only on a uniform cadence; skip that side-by-side section
    # rather than silently comparing different interpolation domains.
    timestamp_us = [timestamp_to_epoch_microseconds(value) for value in timestamps]
    timestamp_points = tuple(zip(timestamp_us, values))
    uniform_cadence = not intervals or all(value == intervals[0] for value in intervals)

    gorilla_payload, gorilla_encode_ms = timed(
        lambda: ValuesEncoder.encode_all(values), args.repeats
    )
    gorilla_decoded, gorilla_decode_ms = timed(
        lambda: ValuesDecoder.decode_all(gorilla_payload), args.repeats
    )
    if gorilla_decoded != values:
        raise AssertionError("Gorilla exact round-trip failed")

    chimp_payload, chimp_encode_ms = timed(lambda: chimp.encode(values), args.repeats)
    chimp_decoded, chimp_decode_ms = timed(
        lambda: chimp.decode(chimp_payload, len(values)), args.repeats
    )
    if chimp_decoded != values:
        raise AssertionError("Chimp exact round-trip failed")

    chimp128_payload, chimp128_encode_ms = timed(
        lambda: chimp128.encode(values), args.repeats
    )
    chimp128_decoded, chimp128_decode_ms = timed(
        lambda: chimp128.decode(chimp128_payload, len(values)), args.repeats
    )
    if chimp128_decoded != values:
        raise AssertionError("Chimp128 exact round-trip failed")

    rows = []
    for tolerance in tolerances:
        stream, encode_ms = timed(
            lambda: encode(values, predicates, tolerance), args.repeats
        )
        blob = to_bytes(stream)
        reconstructed, decode_ms = timed(lambda: decode_numeric(stream), args.repeats)
        report = verify(stream, values)
        masks_exact = all(
            query_mask(stream, name) == expected
            for name, expected in predicate_masks.items()
        )
        if not report["passed"] or not masks_exact:
            raise AssertionError(f"SampleSieve correctness failure at tolerance {tolerance}")
        max_error = max(
            (abs(actual - approx) for actual, approx in zip(values, reconstructed)),
            default=0.0,
        )
        if max_error > tolerance:
            raise AssertionError("measured numeric error exceeds requested tolerance")

        # Compare the exact registered mask with the original predicate truth,
        # and separately measure what a downstream threshold on the lossy
        # numeric reconstruction would have detected.
        predicate_fidelity = {}
        for predicate in predicates:
            expected_mask = predicate_masks[predicate.name]
            registered_mask = query_mask(stream, predicate.name)
            decoded_threshold_mask = tuple(
                predicate.evaluate(value) for value in reconstructed
            )
            if registered_mask != expected_mask:
                raise AssertionError(
                    f"registered mask changed for predicate {predicate.name}"
                )
            predicate_fidelity[predicate.name] = {
                "threshold": predicate.value,
                "registered_mask": compare_masks(expected_mask, registered_mask),
                "decoded_numeric_threshold": compare_masks(
                    expected_mask, decoded_threshold_mask
                ),
            }

        previous_snapshot_anchor_count = None
        previous_snapshot_max_error = None
        previous_snapshot_encode_ms = None
        samplesieve_numeric_encode_ms = None
        common_frame_sieve_bytes = None
        common_frame_previous_bytes = None
        zlib_common_frame_sieve_bytes = None
        zlib_common_frame_previous_bytes = None
        previous_snapshot_comparison_status = "skipped_nonuniform_cadence"

        if uniform_cadence:
            numeric_stream, samplesieve_numeric_encode_ms = timed(
                lambda: encode(values, (), tolerance), args.repeats
            )
            samplesieve_timestamp_anchors = tuple(
                (timestamp_us[index], value)
                for index, value in numeric_stream.anchors
            )
            previous_snapshot_anchors, previous_snapshot_encode_ms = timed(
                lambda: compress_previous_snapshot(timestamp_points, tolerance),
                args.repeats,
            )

            samplesieve_numeric_error = max_abs_error(
                timestamp_points, samplesieve_timestamp_anchors
            )
            previous_snapshot_max_error = max_abs_error(
                timestamp_points, previous_snapshot_anchors
            )
            if samplesieve_numeric_error > tolerance:
                raise AssertionError(
                    f"SampleSieve timestamped comparison error {samplesieve_numeric_error} exceeds {tolerance}"
                )
            if previous_snapshot_max_error > tolerance:
                raise AssertionError(
                    f"previous-Snapshot reference error exceeds {tolerance}"
                )

            samplesieve_frame = timestamped_anchor_frame(
                samplesieve_timestamp_anchors
            )
            previous_snapshot_frame = timestamped_anchor_frame(
                previous_snapshot_anchors
            )
            common_frame_sieve_bytes = len(samplesieve_frame)
            common_frame_previous_bytes = len(previous_snapshot_frame)
            zlib_common_frame_sieve_bytes = len(zlib.compress(samplesieve_frame))
            zlib_common_frame_previous_bytes = len(zlib.compress(previous_snapshot_frame))
            previous_snapshot_anchor_count = len(previous_snapshot_anchors)
            previous_snapshot_comparison_status = "completed_uniform_cadence"

        rows.append({
            "tolerance": tolerance,
            "anchors": len(stream.anchors),
            "raw_float64_bytes": len(raw),
            "zlib_raw_bytes": len(zlib.compress(raw)),
            "gorilla_payload_bytes": len(gorilla_payload["encoded"]),
            "gorilla_framed_estimate_bytes": len(gorilla_payload["encoded"]) + 9,
            "zlib_gorilla_framed_estimate_bytes": len(zlib.compress(gorilla_payload["encoded"])) + 9,
            "chimp_payload_bytes": len(chimp_payload),
            "zlib_chimp_payload_bytes": len(zlib.compress(chimp_payload)),
            "chimp128_payload_bytes": len(chimp128_payload),
            "zlib_chimp128_payload_bytes": len(zlib.compress(chimp128_payload)),
            "samplesieve_container_bytes": len(blob),
            "zlib_samplesieve_container_bytes": len(zlib.compress(blob)),
            "samplesieve_encode_median_ms": encode_ms,
            "samplesieve_decode_median_ms": decode_ms,
            "numeric_max_absolute_error": max_error,
            "registered_masks_exact": masks_exact,
            "predicate_fidelity": predicate_fidelity,
            "verification_passed": report["passed"],
            "previous_snapshot_comparison_status": previous_snapshot_comparison_status,
            "samplesieve_numeric_only_encode_median_ms": samplesieve_numeric_encode_ms,
            "samplesieve_timestamped_max_absolute_error": (
                samplesieve_numeric_error if uniform_cadence else None
            ),
            "previous_snapshot_archive_anchors": previous_snapshot_anchor_count,
            "previous_snapshot_max_absolute_error": previous_snapshot_max_error,
            "previous_snapshot_encode_median_ms": previous_snapshot_encode_ms,
            "common_timestamped_anchor_frame_bytes_samplesieve": common_frame_sieve_bytes,
            "common_timestamped_anchor_frame_bytes_previous_snapshot": common_frame_previous_bytes,
            "zlib_common_timestamped_anchor_frame_bytes_samplesieve": zlib_common_frame_sieve_bytes,
            "zlib_common_timestamped_anchor_frame_bytes_previous_snapshot": zlib_common_frame_previous_bytes,
        })

    comparison = {
        "dataset": {
            "source": "U.S. Geological Survey (USGS), Water Data APIs",
            "source_url": manifest["source_url"],
            "site": manifest["query"]["monitoring_location_id"],
            "parameter_code": manifest["query"]["parameter_code"],
            "unit": unit,
            "datetime": manifest["query"]["datetime"],
            "observations": len(values),
            "first_timestamp": timestamps[0],
            "last_timestamp": timestamps[-1],
            "sampling_interval_seconds": {
                "min": min(intervals) if intervals else None,
                "median": statistics.median(intervals) if intervals else None,
                "max": max(intervals) if intervals else None,
            },
            "value_min": min(values),
            "value_max": max(values),
            "value_mean": statistics.mean(values),
            "value_median": statistics.median(values),
            "distinct_values": len(set(values)),
            "approval_status": manifest["approval_status_counts"],
            "qualifiers": manifest["qualifier_counts"],
            "raw_page_sha256": manifest["pages"][0]["sha256"],
            "csv_sha256": csv_digest,
            "manifest_csv_sha256_matches": True,
        },
        "protocol": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "python_codec_versions": {
                "gorillacompression": version("gorillacompression"),
                "floatbungler": version("floatbungler"),
            },
            "warmups": 2,
            "timed_repeats": args.repeats,
            "lossless_codecs_exact_round_trip": True,
            "registered_predicates": [
                {"name": predicate.name, "op": predicate.op, "threshold": predicate.value}
                for predicate in predicates
            ],
            "predicate_true_counts": {name: sum(mask) for name, mask in predicate_masks.items()},
            "tolerance_sweep": list(tolerances),
            "event_fidelity_method": {
                "sample_metrics": "TP/FP/FN/TN, precision, recall, F1, and accuracy over original sample indices",
                "event_definition": "a maximal contiguous run of true samples; one false sample separates events",
                "event_match": "one-to-one match when two events share at least one original sample index",
                "comparison": "original predicate truth versus the exact registered mask, and versus the same predicate applied to decoded approximate numeric values",
                "scope": "sampled-point classification only; no claim about event behavior between observations",
            },
            "timestamped_archive_comparison": {
                "status": "completed_uniform_cadence" if uniform_cadence else "skipped_nonuniform_cadence",
                "method": "SampleSieve numeric-only encoder versus fixed-CompDev previous-Snapshot reference",
                "comparison_frame": "12-byte TSF1 header plus 16-byte records: signed int64 UTC microseconds and float64 value",
                "compression": "zlib applied to the identical comparison frame for each method",
                "excludes": "native database format, tags, quality/status, archive indexes, transport and storage-engine overhead",
                "reference_scope": "documentation-derived geometry only; no CompMin/CompMax, Step, bypass/status, or exception-filter semantics",
            },
            "note": "SampleSieve is bounded-error with exact registered masks; Gorilla, Chimp and Chimp128 are tested as lossless codecs. Guarantees differ.",
        },
        "lossless_codec_timing_ms": {
            "gorilla_encode_median": gorilla_encode_ms,
            "gorilla_decode_median": gorilla_decode_ms,
            "chimp_encode_median": chimp_encode_ms,
            "chimp_decode_median": chimp_decode_ms,
            "chimp128_encode_median": chimp128_encode_ms,
            "chimp128_decode_median": chimp128_decode_ms,
        },
        "sample_sieve_tolerance_results": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows([
            {
                **row,
                "predicate_fidelity": json.dumps(
                    row["predicate_fidelity"], sort_keys=True, separators=(",", ":")
                ),
            }
            for row in rows
        ])
    args.json_output.write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "observations": len(values),
        "csv_sha256": comparison["dataset"]["csv_sha256"],
        "results": rows,
    }, indent=2))


if __name__ == "__main__":
    main()
