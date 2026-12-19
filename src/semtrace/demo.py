from .core import Predicate, encode, decode_numeric, query_mask, verify, to_bytes, from_bytes
import math

def main():
    values = [65 + 0.3 * math.sin(i / 4) for i in range(40)]
    values[19] = 91.5
    rules = [Predicate("overheat", "ge", 85.0), Predicate("above_normal", "gt", 75.0)]
    packed = encode(values, rules, tolerance=30.0)
    print("SampleSieve demonstration")
    print(f"samples: {len(values)} -> numeric anchors: {len(packed.anchors)}")
    print("approximate reconstruction:", [round(x, 1) for x in decode_numeric(packed)])
    print("exact overheat decisions:", list(query_mask(packed, "overheat")))
    print("verification:", verify(packed, values))
    blob = to_bytes(packed)
    restored = from_bytes(blob)
    print(f"binary container: {len(blob)} bytes; raw float64 baseline: {len(values) * 8} bytes")
    print("round-trip exact masks:", query_mask(restored, "overheat") == query_mask(packed, "overheat"))
    print("Note: size comparison is illustrative, not a benchmark; numeric values are approximate and registered masks are exact.")

if __name__ == "__main__":
    main()
