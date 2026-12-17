"""Reproducible synthetic benchmark against raw, zlib, and Gorilla.

Gorilla is lossless; SampleSieve is bounded-error and carries registered masks.
The Gorilla value payload size excludes its Python dictionary wrapper. The
framed estimate adds an 8-byte sample count and 1-byte float-format tag.
Run with: pip install -e ".[benchmark]" && python benchmarks/bench.py
"""
from __future__ import annotations

import math
import random
import struct
import time
import tracemalloc
import zlib

from gorillacompression import ValuesDecoder, ValuesEncoder

from semtrace import Predicate, decode_numeric, encode, query_mask, to_bytes, verify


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


def peak_bytes(call):
    tracemalloc.start()
    try:
        call()
        _, peak = tracemalloc.get_traced_memory()
        return peak
    finally:
        tracemalloc.stop()


def timed(call):
    start = time.perf_counter()
    result = call()
    return result, (time.perf_counter() - start) * 1000


def main():
    print(
        "dataset,n,anchors,raw_bytes,zlib_raw_bytes,gorilla_payload_bytes,"
        "gorilla_framed_estimate_bytes,zlib_gorilla_framed_estimate_bytes,samplesieve_bytes,zlib_samplesieve_bytes,"
        "gorilla_encode_ms,samplesieve_encode_ms,gorilla_decode_ms,"
        "samplesieve_decode_ms,samplesieve_peak_tracemalloc_bytes,"
        "numeric_max_error,registered_mask_exact"
    )
    for name, (values, tolerance) in datasets().items():
        raw = struct.pack(f">{len(values)}d", *values)
        predicate = Predicate("event", "ge", 80.0)
        gorilla_content, gorilla_encode_ms = timed(
            lambda: ValuesEncoder.encode_all(values)
        )
        gorilla_decoded, gorilla_decode_ms = timed(
            lambda: ValuesDecoder.decode_all(gorilla_content)
        )
        if gorilla_decoded != values:
            raise AssertionError(f"Gorilla failed exact round-trip for {name}")

        stream, samplesieve_encode_ms = timed(
            lambda: encode(values, [predicate], tolerance)
        )
        blob = to_bytes(stream)
        reconstructed, samplesieve_decode_ms = timed(
            lambda: decode_numeric(stream)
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
        if observed_error > tolerance + 1e-12:
            raise AssertionError(f"SampleSieve error bound failed for {name}")

        sample_peak = peak_bytes(lambda: encode(values, [predicate], tolerance))
        gorilla_payload = gorilla_content["encoded"]
        print(
            f"{name},{len(values)},{len(stream.anchors)},{len(raw)},"
            f"{len(zlib.compress(raw))},{len(gorilla_payload)},"
            f"{len(gorilla_payload) + 9},{len(zlib.compress(gorilla_payload)) + 9},{len(blob)},"
            f"{len(zlib.compress(blob))},{gorilla_encode_ms:.3f},"
            f"{samplesieve_encode_ms:.3f},{gorilla_decode_ms:.3f},"
            f"{samplesieve_decode_ms:.3f},{sample_peak},"
            f"{observed_error:.12g},{mask_exact}"
        )


if __name__ == "__main__":
    main()
