"""Fixed STC1 v1 compatibility vectors."""

from semtrace import (
    Predicate,
    decode_numeric,
    encode,
    from_bytes,
    query_mask,
    to_bytes,
)


_STC1_GOLDEN = bytes.fromhex(
    "5354433100000000000000030000000200000000000000000000005100000002"
    "0000000000000000000000000000000000000000000000024000000000000000"
    "5b7b226e616d65223a2268696768222c226f70223a226765222c2276616c7565"
    "223a312e307d2c7b226e616d65223a226e65676174697665222c226f70223a22"
    "6c74222c2276616c7565223a302e307d5d6000164d412c"
)


def test_stc1_v1_golden_vector_is_stable_and_decodable():
    values = [0.0, 1.0, 2.0]
    predicates = [
        Predicate("high", "ge", 1.0),
        Predicate("negative", "lt", 0.0),
    ]

    encoded = encode(values, predicates, tolerance=0.0)
    assert to_bytes(encoded) == _STC1_GOLDEN

    restored = from_bytes(_STC1_GOLDEN)
    assert decode_numeric(restored) == values
    assert query_mask(restored, "high") == (False, True, True)
    assert query_mask(restored, "negative") == (False, False, False)
    assert to_bytes(restored) == _STC1_GOLDEN
