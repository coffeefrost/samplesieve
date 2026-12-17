"""Small reproducible storage/latency comparison; not a scientific benchmark."""
from __future__ import annotations
import math
import random
import struct
import time
import zlib

from semtrace import Predicate, encode, to_bytes, verify


def datasets(n: int = 4096):
    smooth = [20 + 3 * math.sin(i / 120) + 0.5 * math.sin(i / 17) for i in range(n)]
    spikes = smooth.copy()
    for i in (511, 1537, 3001):
        spikes[i] += 40
    rng = random.Random(173)
    noisy = [rng.uniform(-10, 10) for _ in range(n)]
    return {"smooth": (smooth, 0.15), "spikes": (spikes, 0.15), "noise": (noisy, 0.5)}


def main():
    print("dataset,n,anchors,raw_bytes,zlib_raw_bytes,semtrace_bytes,zlib_semtrace_bytes,encode_ms,verified")
    for name, (values, tolerance) in datasets().items():
        raw = struct.pack(f">{len(values)}d", *values)
        start = time.perf_counter()
        stream = encode(values, [Predicate("above_zero", "gt", 0)], tolerance)
        elapsed_ms = (time.perf_counter() - start) * 1000
        blob = to_bytes(stream)
        result = verify(stream, values)
        print(f"{name},{len(values)},{len(stream.anchors)},{len(raw)},{len(zlib.compress(raw))},{len(blob)},{len(zlib.compress(blob))},{elapsed_ms:.2f},{result['passed']}")


if __name__ == "__main__":
    main()
