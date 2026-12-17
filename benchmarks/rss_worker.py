#!/usr/bin/env python3
"""Isolated-process peak RSS measurement for one codec and one dataset."""
from __future__ import annotations

import argparse
import json
import math
import sys


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codec", choices=("gorilla", "chimp", "chimp128", "samplesieve"), required=True)
    parser.add_argument("--tolerance", type=float, required=True)
    args = parser.parse_args()

    values = json.load(sys.stdin)
    if not isinstance(values, list) or any(
        type(value) not in (int, float)
        or (isinstance(value, float) and not math.isfinite(value))
        for value in values
    ):
        raise ValueError("worker input must be a JSON array of finite numbers")

    if args.codec == "gorilla":
        from gorillacompression import ValuesDecoder, ValuesEncoder
        content = ValuesEncoder.encode_all(values)
        decoded = ValuesDecoder.decode_all(content)
        if decoded != values:
            raise AssertionError("Gorilla exact round-trip failed")
    elif args.codec == "chimp":
        from floatbungler import chimp
        content = chimp.encode(values)
        decoded = chimp.decode(content, len(values))
        if decoded != values:
            raise AssertionError("Chimp exact round-trip failed")
    elif args.codec == "chimp128":
        from floatbungler import chimp128
        content = chimp128.encode(values)
        decoded = chimp128.decode(content, len(values))
        if decoded != values:
            raise AssertionError("Chimp128 exact round-trip failed")
    else:
        from semtrace import Predicate, decode_numeric, encode, query_mask, verify
        predicate = Predicate("event", "ge", 80.0)
        stream = encode(values, [predicate], args.tolerance)
        decoded = decode_numeric(stream)
        if not verify(stream, values)["passed"]:
            raise AssertionError("SampleSieve numeric verification failed")
        if query_mask(stream, "event") != tuple(predicate.evaluate(value) for value in values):
            raise AssertionError("SampleSieve predicate-mask verification failed")

    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_bytes = int(peak if sys.platform == "darwin" else peak * 1024)
    except ImportError:
        peak_bytes = None
    print(json.dumps({"codec": args.codec, "peak_rss_bytes": peak_bytes}))


if __name__ == "__main__":
    main()
