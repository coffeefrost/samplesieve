"""Controlled repeated comparison of finite-batch and experimental online encoding.

This measures in-memory encoding only. OnlineSegment has no stable wire format,
so this script deliberately reports no online encoded-byte or storage-ratio figure.

Run: python benchmarks/bench_online_vs_batch.py --repeats 9
"""
from __future__ import annotations

import argparse
import math
import platform
import statistics
import time
import tracemalloc

from semtrace import (
    Predicate, decode_numeric, encode, iter_encode_online, query_mask,
    to_bytes, verify, verify_online_segment,
)


def fixtures(n: int = 4096):
    smooth = [20 + 3 * math.sin(i / 120) + 0.5 * math.sin(i / 17) for i in range(n)]
    spikes = smooth.copy()
    for i in (511, 1537, 3001):
        spikes[i] += 40
    rng_state = 173
    noise = []
    for _ in range(n):
        rng_state = (1103515245 * rng_state + 12345) % (2**31)
        noise.append(-10 + 20 * rng_state / (2**31 - 1))
    rare = [50.0] * n
    for i in (n // 4, n // 2, 3 * n // 4):
        rare[i] = 95.0
    return {
        "smooth": (smooth, 0.15),
        "smooth_spikes": (spikes, 0.15),
        "deterministic_noise": (noise, 0.5),
        "rare_spikes": (rare, 50.0),
    }


def online_consume(values, predicate, tolerance):
    segments = anchors = 0
    for segment in iter_encode_online(values, [predicate], tolerance):
        segments += 1
        anchors += 1 if segment.sample_count == 1 else 2
    return segments, anchors


def online_verify(values, predicate, tolerance):
    expected_start = 0
    numeric_coverage = mask_coverage = 0
    max_error = 0.0
    for segment in iter_encode_online(values, [predicate], tolerance):
        if segment.start_index != expected_start:
            raise AssertionError("online numeric segments are not contiguous")
        expected_mask_start = segment.start_index if segment.start_index == 0 else segment.start_index + 1
        if segment.mask_start_index != expected_mask_start:
            raise AssertionError("online mask boundaries are duplicated or missing")
        original = values[segment.start_index:segment.end_index + 1]
        if segment.predicates != (predicate,):
            raise AssertionError("online predicate metadata mismatch")
        report = verify_online_segment(segment, original)
        if not report["passed"]:
            raise AssertionError(f"online numeric verification failed: {report}")
        mask = dict(segment.masks).get(predicate.name)
        offset = segment.mask_start_index - segment.start_index
        expected = tuple(predicate.evaluate(v) for v in original[offset:])
        if mask != expected:
            raise AssertionError("online registered mask differs from source predicate")
        max_error = max(max_error, report["numeric_max_error"])
        numeric_coverage += segment.sample_count - (1 if segment.start_index else 0)
        if mask is None:
            raise AssertionError("online segment omitted registered mask")
        mask_coverage += len(mask)
        expected_start = segment.end_index
    if numeric_coverage != len(values) or mask_coverage != len(values):
        raise AssertionError("online output did not cover each input sample exactly once")
    if max_error > tolerance:
        raise AssertionError("online maximum error exceeds tolerance")
    return max_error


def measure(call, repeats, warmups):
    for _ in range(warmups):
        call()
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        call()
        samples.append((time.perf_counter() - start) * 1000)
    return {
        "median_ms": statistics.median(samples),
        "min_ms": min(samples),
        "max_ms": max(samples),
        "stdev_ms": statistics.stdev(samples) if len(samples) > 1 else 0.0,
    }


def peak_allocated(call):
    tracemalloc.start()
    try:
        call()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--warmups", type=int, default=2)
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0:
        parser.error("--repeats must be positive and --warmups non-negative")

    print(f"# python={platform.python_version()}, platform={platform.platform()}, warmups={args.warmups}, repeats={args.repeats}")
    print("dataset,n,tolerance,batch_median_ms,batch_min_ms,batch_max_ms,batch_stdev_ms,batch_peak_tracemalloc_bytes,batch_bytes,online_median_ms,online_min_ms,online_max_ms,online_stdev_ms,online_peak_tracemalloc_bytes,online_segments,online_anchors,online_samples_per_second,batch_numeric_error,online_numeric_error,registered_mask_exact")

    for name, (values, tolerance) in fixtures().items():
        predicate = Predicate("event", "ge", 80.0)

        batch_stream = encode(values, [predicate], tolerance)
        batch_decoded = decode_numeric(batch_stream)
        batch_report = verify(batch_stream, values)
        expected_mask = tuple(predicate.evaluate(v) for v in values)
        mask_exact = query_mask(batch_stream, "event") == expected_mask
        if not batch_report["passed"] or not mask_exact:
            raise AssertionError(f"batch correctness failed for {name}")
        batch_error = max((abs(a - b) for a, b in zip(values, batch_decoded)), default=0.0)
        if batch_error > tolerance:
            raise AssertionError(f"batch error bound failed for {name}")

        online_error = online_verify(values, predicate, tolerance)
        online_counts = online_consume(values, predicate, tolerance)

        batch_timing = measure(lambda: encode(values, [predicate], tolerance), args.repeats, args.warmups)
        online_timing = measure(lambda: online_consume(values, predicate, tolerance), args.repeats, args.warmups)
        batch_peak = peak_allocated(lambda: encode(values, [predicate], tolerance))
        online_peak = peak_allocated(lambda: online_consume(values, predicate, tolerance))
        online_rate = len(values) / (online_timing["median_ms"] / 1000) if online_timing["median_ms"] else 0.0

        print(
            f"{name},{len(values)},{tolerance},"
            f"{batch_timing['median_ms']:.6f},{batch_timing['min_ms']:.6f},{batch_timing['max_ms']:.6f},{batch_timing['stdev_ms']:.6f},{batch_peak},{len(to_bytes(batch_stream))},"
            f"{online_timing['median_ms']:.6f},{online_timing['min_ms']:.6f},{online_timing['max_ms']:.6f},{online_timing['stdev_ms']:.6f},{online_peak},"
            f"{online_counts[0]},{online_counts[1]},{online_rate:.3f},{batch_error:.12g},{online_error:.12g},{mask_exact}"
        )


if __name__ == "__main__":
    main()
