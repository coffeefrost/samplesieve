"""Reproducible synthetic benchmark against raw, zlib, Gorilla, Chimp, and Chimp128.

Gorilla is lossless; SampleSieve is bounded-error and carries registered masks.
The Gorilla value payload size excludes its Python dictionary wrapper. The
framed estimate adds an 8-byte sample count and 1-byte float-format tag.
Run: pip install -e ".[benchmark]" && python benchmarks/bench.py --repeats 5
"""
from __future__ import annotations

import argparse
import math
import platform
import random
import statistics
import struct
import subprocess
import sys
import time
import tracemalloc
import zlib
import json
from pathlib import Path
from importlib.metadata import version

from gorillacompression import ValuesDecoder, ValuesEncoder
from floatbungler import chimp, chimp128

from semtrace import (
    Predicate, decode_numeric, encode, iter_encode_online, query_mask,
    to_bytes, verify, verify_online_segment,
)


def datasets(n: int = 4096):
    smooth = [20 + 3 * math.sin(i / 120) + 0.5 * math.sin(i / 17) for i in range(n)]
    spikes = smooth.copy()
    for i in (511, 1537, 3001):
        spikes[i] += 40
    periodic = [4 * math.sin(i / 11) + math.sin(i / 53) for i in range(n)]
    rng = random.Random(173)
    noisy = [rng.uniform(-10, 10) for _ in range(n)]
    rare = [50.0] * n
    for i in (n // 4, n // 2, 3 * n // 4):
        rare[i] = 95.0
    return {
        "smooth": (smooth, 0.15),
        "smooth_spikes": (spikes, 0.15),
        "periodic": (periodic, 0.1),
        "noise": (noisy, 0.5),
        "rare_spikes": (rare, 50.0),
    }


def median_timed(call, repeats: int, warmups: int = 2):
    for _ in range(warmups):
        call()
    measurements = []
    result = None
    for _ in range(repeats):
        start = time.perf_counter()
        result = call()
        measurements.append((time.perf_counter() - start) * 1000)
    return result, statistics.median(measurements)


def consume_online(values: list[float], predicate: Predicate, tolerance: float) -> tuple[int, int]:
    """Consume online segments without retaining them; return segment and anchor counts."""
    segment_count = 0
    anchor_count = 0
    for segment in iter_encode_online(values, [predicate], tolerance):
        segment_count += 1
        anchor_count += 1 if segment.sample_count == 1 else 2
    return segment_count, anchor_count


def verify_online(values: list[float], predicate: Predicate, tolerance: float) -> tuple[float, bool]:
    """Verify each emitted segment and its non-overlapping mask coverage."""
    expected_start = 0
    numeric_coverage = 0
    mask_coverage = 0
    maximum_error = 0.0
    for segment in iter_encode_online(values, [predicate], tolerance):
        if segment.start_index != expected_start:
            raise AssertionError("online segment numeric boundaries are not contiguous")
        expected_mask_start = segment.start_index if segment.start_index == 0 else segment.start_index + 1
        if segment.mask_start_index != expected_mask_start:
            raise AssertionError("online predicate mask boundary is duplicated or missing")
        original = values[segment.start_index : segment.end_index + 1]
        if segment.predicates != (predicate,):
            raise AssertionError("online segment predicate metadata differs from the registered predicate")
        report = verify_online_segment(segment, original)
        if not report["passed"]:
            raise AssertionError(f"online segment verification failed at {segment.start_index}: {report}")
        mask = dict(segment.masks).get(predicate.name)
        mask_offset = segment.mask_start_index - segment.start_index
        expected_mask = tuple(predicate.evaluate(value) for value in original[mask_offset:])
        if mask != expected_mask:
            raise AssertionError(f"online registered predicate mask differs at {segment.start_index}")
        maximum_error = max(maximum_error, report["numeric_max_error"])
        numeric_coverage += segment.sample_count - (1 if segment.start_index else 0)
        if mask is None:
            raise AssertionError("online segment omitted the registered predicate mask")
        mask_coverage += len(mask)
        expected_start = segment.end_index
    if numeric_coverage != len(values) or mask_coverage != len(values):
        raise AssertionError(
            f"online coverage mismatch: numeric={numeric_coverage}, masks={mask_coverage}, expected={len(values)}"
        )
    return maximum_error, True

def peak_bytes(call):
    tracemalloc.start()
    try:
        call()
        _, peak = tracemalloc.get_traced_memory()
        return peak
    finally:
        tracemalloc.stop()


def isolated_peak_rss(
    codec: str, values: list[float], tolerance: float, repeats: int
) -> tuple[int | None, int | None]:
    worker = Path(__file__).with_name("rss_worker.py")
    measurements = []
    payload = json.dumps(values, separators=(",", ":"))
    for _ in range(repeats):
        completed = subprocess.run(
            [sys.executable, str(worker), "--codec", codec, "--tolerance", str(tolerance)],
            input=payload,
            capture_output=True,
            text=True,
            check=True,
        )
        measurements.append(json.loads(completed.stdout)["peak_rss_bytes"])
    available = [value for value in measurements if value is not None]
    if not available:
        return None, None
    return int(statistics.median(available)), max(available)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument(
        "--online-only",
        action="store_true",
        help="run only the experimental online encoder correctness and throughput smoke benchmark",
    )
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")

    if args.online_only:
        print(
            "dataset,n,online_segments,online_anchors,online_encode_median_ms,"
            "online_samples_per_second,online_numeric_max_error,online_numeric_bound_ok,"
            "online_registered_mask_exact"
        )
        for name, (values, tolerance) in datasets().items():
            predicate = Predicate("event", "ge", 80.0)
            counts, elapsed_ms = median_timed(
                lambda: consume_online(values, predicate, tolerance), args.repeats
            )
            error, verified = verify_online(values, predicate, tolerance)
            bound_ok = verified and error <= tolerance
            if not bound_ok:
                raise AssertionError(f"online verification failed for {name}")
            rate = len(values) / (elapsed_ms / 1000.0) if elapsed_ms else 0.0
            print(
                f"{name},{len(values)},{counts[0]},{counts[1]},{elapsed_ms:.3f},"
                f"{rate:.3f},{error:.12g},True,True"
            )
        return

    gorilla_version = version("gorillacompression")
    floatbungler_version = version("floatbungler")
    python_version = platform.python_version()
    print(
        f"# python={python_version}, gorillacompression={gorilla_version}, "
        f"floatbungler={floatbungler_version}, warmups=2, repeats={args.repeats}"
    )
    print(
        "dataset,n,anchors,raw_bytes,zlib_raw_bytes,gorilla_payload_bytes,"
        "chimp_payload_bytes,chimp128_payload_bytes,gorilla_framed_estimate_bytes,"
        "zlib_gorilla_framed_estimate_bytes,samplesieve_bytes,zlib_samplesieve_bytes,"
        "gorilla_encode_median_ms,chimp_encode_median_ms,chimp128_encode_median_ms,"
        "samplesieve_encode_median_ms,gorilla_decode_median_ms,chimp_decode_median_ms,"
        "chimp128_decode_median_ms,samplesieve_decode_median_ms,"
        "gorilla_peak_rss_median_bytes,gorilla_peak_rss_max_bytes,"
        "chimp_peak_rss_median_bytes,chimp_peak_rss_max_bytes,"
        "chimp128_peak_rss_median_bytes,chimp128_peak_rss_max_bytes,"
        "samplesieve_peak_rss_median_bytes,samplesieve_peak_rss_max_bytes,"
        "samplesieve_peak_tracemalloc_bytes,"
        "numeric_max_error,registered_mask_exact,online_segments,online_anchors,"
        "online_encode_median_ms,online_samples_per_second,online_numeric_max_error,"
        "online_numeric_bound_ok,online_registered_mask_exact"
    )
    for name, (values, tolerance) in datasets().items():
        raw = struct.pack(f">{len(values)}d", *values)
        predicate = Predicate("event", "ge", 80.0)
        gorilla_content, gorilla_encode_ms = median_timed(
            lambda: ValuesEncoder.encode_all(values), args.repeats
        )
        gorilla_decoded, gorilla_decode_ms = median_timed(
            lambda: ValuesDecoder.decode_all(gorilla_content), args.repeats
        )
        if gorilla_decoded != values:
            raise AssertionError(f"Gorilla failed exact round-trip for {name}")

        chimp_content, chimp_encode_ms = median_timed(
            lambda: chimp.encode(values), args.repeats
        )
        chimp_decoded, chimp_decode_ms = median_timed(
            lambda: chimp.decode(chimp_content, len(values)), args.repeats
        )
        if chimp_decoded != values:
            raise AssertionError(f"Chimp failed exact round-trip for {name}")

        chimp128_content, chimp128_encode_ms = median_timed(
            lambda: chimp128.encode(values), args.repeats
        )
        chimp128_decoded, chimp128_decode_ms = median_timed(
            lambda: chimp128.decode(chimp128_content, len(values)), args.repeats
        )
        if chimp128_decoded != values:
            raise AssertionError(f"Chimp128 failed exact round-trip for {name}")

        stream, samplesieve_encode_ms = median_timed(
            lambda: encode(values, [predicate], tolerance), args.repeats
        )
        blob = to_bytes(stream)
        reconstructed, samplesieve_decode_ms = median_timed(
            lambda: decode_numeric(stream), args.repeats
        )
        report = verify(stream, values)
        expected_mask = tuple(predicate.evaluate(value) for value in values)
        mask_exact = query_mask(stream, "event") == expected_mask
        if not report["passed"] or not mask_exact:
            raise AssertionError(f"SampleSieve verification failed for {name}")
        observed_error = max(
            (abs(a - b) for a, b in zip(values, reconstructed)),
            default=0.0,
        )
        if observed_error > tolerance:
            raise AssertionError(f"SampleSieve error bound failed for {name}")

        sample_peak = peak_bytes(lambda: encode(values, [predicate], tolerance))
        online_counts, online_encode_ms = median_timed(
            lambda: consume_online(values, predicate, tolerance), args.repeats
        )
        online_error, online_verified = verify_online(values, predicate, tolerance)
        online_rate = len(values) / (online_encode_ms / 1000.0) if online_encode_ms else 0.0
        if not online_verified or online_error > tolerance:
            raise AssertionError(f"online verification failed for {name}")
        rss = {
            codec: isolated_peak_rss(codec, values, tolerance, args.repeats)
            for codec in ("gorilla", "chimp", "chimp128", "samplesieve")
        }
        gorilla_payload = gorilla_content["encoded"]
        print(
            f"{name},{len(values)},{len(stream.anchors)},{len(raw)},"
            f"{len(zlib.compress(raw))},{len(gorilla_payload)},"
            f"{len(chimp_content)},{len(chimp128_content)},"
            f"{len(gorilla_payload) + 9},"
            f"{len(zlib.compress(gorilla_payload)) + 9},{len(blob)},"
            f"{len(zlib.compress(blob))},{gorilla_encode_ms:.3f},"
            f"{chimp_encode_ms:.3f},{chimp128_encode_ms:.3f},"
            f"{samplesieve_encode_ms:.3f},{gorilla_decode_ms:.3f},"
            f"{chimp_decode_ms:.3f},{chimp128_decode_ms:.3f},"
            f"{samplesieve_decode_ms:.3f},"
            f"{rss['gorilla'][0]},{rss['gorilla'][1]},"
            f"{rss['chimp'][0]},{rss['chimp'][1]},"
            f"{rss['chimp128'][0]},{rss['chimp128'][1]},"
            f"{rss['samplesieve'][0]},{rss['samplesieve'][1]},"
            f"{sample_peak},{observed_error:.12g},{mask_exact},"
            f"{online_counts[0]},{online_counts[1]},{online_encode_ms:.3f},"
            f"{online_rate:.3f},{online_error:.12g},True,True"
        )


if __name__ == "__main__":
    main()
