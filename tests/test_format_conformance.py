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


def test_stc1_golden_vector_fields_match_the_documented_layout_without_codec_helpers():
    import json
    import struct
    import zlib

    # Independent test-side reader: parse the fixed vector by documented
    # offsets rather than calling semtrace.from_bytes().
    magic, sample_count, anchor_count, error_bound, metadata_len, mask_len = (
        struct.unpack(">4sQIdII", _STC1_GOLDEN[:32])
    )
    assert magic == b"STC1"
    assert sample_count == 3
    assert anchor_count == 2
    assert error_bound == 0.0
    assert metadata_len == 81
    assert mask_len == 2

    anchors_start = 32
    anchors_end = anchors_start + anchor_count * 16
    anchors = [
        struct.unpack(">Qd", _STC1_GOLDEN[offset:offset + 16])
        for offset in range(anchors_start, anchors_end, 16)
    ]
    assert anchors == [(0, 0.0), (2, 2.0)]

    metadata_end = anchors_end + metadata_len
    metadata = json.loads(_STC1_GOLDEN[anchors_end:metadata_end])
    assert metadata == [
        {"name": "high", "op": "ge", "value": 1.0},
        {"name": "negative", "op": "lt", "value": 0.0},
    ]

    mask_section = _STC1_GOLDEN[metadata_end:metadata_end + mask_len]
    assert mask_section == bytes((0x60, 0x00))
    assert metadata_end + mask_len == len(_STC1_GOLDEN) - 4

    stored_crc = struct.unpack(">I", _STC1_GOLDEN[-4:])[0]
    assert zlib.crc32(_STC1_GOLDEN[:-4]) & 0xFFFFFFFF == stored_crc
