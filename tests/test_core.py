import math
import pytest
from semtrace import Predicate, encode, decode_numeric, query_mask, verify


def test_predicate_truth_is_exact_even_when_numeric_trace_is_approximate():
    values = [0, 1, 2, 9, 2, 1, 0]
    stream = encode(values, [Predicate("alarm", "ge", 8)], tolerance=10)
    assert query_mask(stream, "alarm") == (False, False, False, True, False, False, False)
    assert verify(stream, values)["predicate_masks_exact"]
    assert verify(stream, values)["passed"]


def test_numeric_error_bound_and_anchor_endpoints():
    values = [math.sin(i / 5) for i in range(100)]
    stream = encode(values, [], tolerance=0.03)
    report = verify(stream, values)
    assert report["numeric_bound_ok"] and report["anchors_exact"]
    assert decode_numeric(stream)[0] == values[0]
    assert decode_numeric(stream)[-1] == values[-1]


def test_empty_stream():
    stream = encode([], [Predicate("hot", "gt", 4)], tolerance=0)
    assert decode_numeric(stream) == []
    assert query_mask(stream, "hot") == ()
    assert verify(stream, [])["passed"]


def test_rejects_duplicate_names_and_bad_values():
    p = Predicate("x", "gt", 1)
    with pytest.raises(ValueError): encode([1, 2], [p, p], 0.1)
    with pytest.raises(ValueError): encode([float("nan")], [], 0.1)
    with pytest.raises(ValueError): encode([1], [], -1)


def test_unknown_mask_raises():
    with pytest.raises(KeyError): query_mask(encode([1, 2], [], 0.1), "missing")


def test_binary_round_trip_is_deterministic_and_exact_for_masks():
    from semtrace import from_bytes, to_bytes
    values = [0, 0, 1, 12, 1, 0, 0, 0, 9]
    stream = encode(values, [Predicate("spike", "ge", 9), Predicate("positive", "gt", 0)], 20)
    blob = to_bytes(stream)
    restored = from_bytes(blob)
    assert to_bytes(restored) == blob
    assert decode_numeric(restored) == decode_numeric(stream)
    assert query_mask(restored, "spike") == query_mask(stream, "spike")
    assert verify(restored, values)["passed"]


def test_binary_detects_corruption_and_truncation():
    from semtrace import from_bytes, to_bytes
    blob = bytearray(to_bytes(encode([1, 2, 3], [Predicate("high", "gt", 2)], 1)))
    blob[-5] ^= 1
    with pytest.raises(ValueError, match="checksum"): from_bytes(blob)
    with pytest.raises(ValueError, match="truncated|length"): from_bytes(blob[:-2])


def test_bit_packing_handles_non_byte_aligned_lengths():
    from semtrace import from_bytes, to_bytes
    values = [0, 4, 0, 4, 0, 4, 0, 4, 0, 4, 0]
    stream = encode(values, [Predicate("high", "ge", 4)], 100)
    assert query_mask(from_bytes(to_bytes(stream)), "high") == tuple(x >= 4 for x in values)


def test_predicate_and_stream_validation():
    with pytest.raises(ValueError): Predicate("", "gt", 1)
    with pytest.raises(ValueError): Predicate("x", "near", 1)
    with pytest.raises(ValueError): Predicate("x", "gt", float("inf"))
    with pytest.raises(TypeError): encode([1], ["not a predicate"], 0)


def test_randomized_error_bound_property():
    import random
    rng = random.Random(173)
    for n in range(1, 80):
        values = [rng.uniform(-100, 100) for _ in range(n)]
        tolerance = rng.uniform(0, 20)
        stream = encode(values, [Predicate("positive", "gt", 0)], tolerance)
        report = verify(stream, values)
        assert report["passed"]
        assert report["numeric_max_error"] <= tolerance


def test_single_sample_and_empty_binary_round_trips():
    from semtrace import from_bytes, to_bytes
    for values in ([], [7.25]):
        stream = encode(values, [Predicate("eq", "eq", 7.25)], 0)
        restored = from_bytes(to_bytes(stream))
        assert decode_numeric(restored) == values
        assert query_mask(restored, "eq") == tuple(x == 7.25 for x in values)
        assert verify(restored, values)["passed"]


def test_binary_rejects_bad_magic_and_nonzero_padding():
    from semtrace import from_bytes, to_bytes
    import zlib, struct
    stream = encode([1, 2, 3], [Predicate("p", "gt", 1)], 5)
    bad_magic = bytearray(to_bytes(stream)); bad_magic[0] = 0
    with pytest.raises(ValueError, match="version"): from_bytes(bad_magic)
    bad_padding = bytearray(to_bytes(stream)); bad_padding[-5] |= 0x01
    bad_padding[-4:] = struct.pack(">I", zlib.crc32(bad_padding[:-4]) & 0xffffffff)
    with pytest.raises(ValueError, match="padding"): from_bytes(bad_padding)


def test_predicate_threshold_is_normalized_to_float():
    p = Predicate("p", "gt", 3)
    assert p.value == 3.0 and isinstance(p.value, float) and p.evaluate(4)


@pytest.mark.parametrize("value", [True, False, "3", b"3", bytearray(b"3")])
def test_predicate_rejects_boolean_or_textual_threshold(value):
    with pytest.raises(ValueError, match="finite number"):
        Predicate("p", "gt", value)



def test_registered_spike_survives_when_numeric_waveform_smooths_it_away():
    values = [50.0] * 31
    values[15] = 95.0
    stream = encode(values, [Predicate("overheat", "ge", 80.0)], tolerance=50.0)

    reconstructed = decode_numeric(stream)
    assert max(reconstructed) < 80.0
    assert query_mask(stream, "overheat") == tuple(value >= 80.0 for value in values)
    report = verify(stream, values)
    assert report["numeric_bound_ok"]
    assert report["predicate_masks_exact"]
    assert report["passed"]


def test_parser_rejects_declared_sample_count_above_resource_limit():
    import struct, zlib
    from semtrace import from_bytes

    # Structurally small container claiming over one million samples.
    body = (
        struct.pack(">4sQIdII", b"STC1", 1_000_001, 2, 0.0, 0, 0)
        + struct.pack(">Qd", 0, 0.0)
        + struct.pack(">Qd", 1_000_000, 0.0)
    )
    blob = body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    with pytest.raises(ValueError, match="maximum"):
        from_bytes(blob)


def test_encode_stops_consuming_oversized_iterables_at_limit():
    from itertools import repeat
    with pytest.raises(ValueError, match="maximum"):
        encode(repeat(1.0), [], 0.0)

def test_interpolation_handles_large_opposite_finite_endpoints():
    from semtrace.core import EncodedStream
    stream = EncodedStream(
        length=3,
        anchors=((0, -1e308), (2, 1e308)),
        predicates=(),
        masks=(),
        max_error_bound=1e308,
    )
    reconstructed = decode_numeric(stream)
    assert reconstructed == [-1e308, 0.0, 1e308]

def test_encode_rejects_too_many_predicates():
    predicates = [Predicate(f"p{i}", "gt", 0) for i in range(257)]
    with pytest.raises(ValueError, match="predicate count"):
        encode([0.0], predicates, 0.0)


def test_predicate_name_has_a_resource_limit():
    with pytest.raises(ValueError, match="name exceeds maximum"):
        Predicate("x" * 1025, "gt", 0)



def test_total_mask_cell_budget_prevents_expanded_memory_blowup():
    from semtrace.core import _check_mask_budget, _MAX_TOTAL_MASK_BITS
    assert _MAX_TOTAL_MASK_BITS == 4_000_000
    with pytest.raises(ValueError, match="total predicate mask cells"):
        _check_mask_budget(1_000_000, 5)


def test_parser_rejects_too_many_predicates_before_constructing_them():
    import json, struct, zlib
    from semtrace import from_bytes

    metadata = json.dumps(
        [{"name": f"p{i}", "op": "gt", "value": 0} for i in range(257)],
        separators=(",", ":"),
    ).encode("utf-8")
    body = (
        struct.pack(">4sQIdII", b"STC1", 0, 0, 0.0, len(metadata), 0)
        + metadata
    )
    blob = body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    with pytest.raises(ValueError, match="predicate count"):
        from_bytes(blob)



def test_parser_rejects_mask_expansion_budget_before_unpacking_masks():
    import json, struct, zlib
    from semtrace import from_bytes

    sample_count = 1_000_000
    metadata = json.dumps(
        [{"name": f"p{i}", "op": "gt", "value": 0} for i in range(5)],
        separators=(",", ":"),
    ).encode("utf-8")
    packed_masks = bytes(5 * ((sample_count + 7) // 8))
    body = (
        struct.pack(">4sQIdII", b"STC1", sample_count, 2, 0.0, len(metadata), len(packed_masks))
        + struct.pack(">Qd", 0, 0.0)
        + struct.pack(">Qd", sample_count - 1, 0.0)
        + metadata
        + packed_masks
    )
    blob = body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    with pytest.raises(ValueError, match="total predicate mask cells"):
        from_bytes(blob)


def test_predicate_rejects_integer_threshold_outside_float_range():
    with pytest.raises(ValueError, match="finite number"):
        Predicate("huge", "gt", 10 ** 400)


def test_parser_rejects_ambiguous_or_noncanonical_predicate_metadata():
    import struct, zlib
    from semtrace import from_bytes

    def container(metadata):
        encoded = metadata.encode("utf-8")
        body = struct.pack(">4sQIdII", b"STC1", 0, 0, 0.0, len(encoded), 0) + encoded
        return body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)

    invalid_documents = [
        '[{"name":"x","name":"y","op":"gt","value":1}]',
        '[{"name":"x","op":"gt","value":1,"extra":0}]',
        '[{"name":"x","op":"gt","value":true}]',
        '[{"name":"x","op":"gt","value":' + str(10 ** 400) + '}]',
    ]
    for document in invalid_documents:
        with pytest.raises(ValueError, match="invalid predicate metadata"):
            from_bytes(container(document))


def test_parser_rejects_non_object_predicate_entries():
    import json, struct, zlib
    from semtrace import from_bytes
    metadata = json.dumps([1]).encode("utf-8")
    body = struct.pack(">4sQIdII", b"STC1", 0, 0, 0.0, len(metadata), 0) + metadata
    blob = body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    with pytest.raises(ValueError, match="invalid predicate metadata"):
        from_bytes(blob)


def test_property_based_round_trip_preserves_masks_and_error_bound():
    from hypothesis import given, settings, strategies as st
    from semtrace import from_bytes, to_bytes

    @settings(max_examples=100, deadline=None)
    @given(
        st.lists(st.floats(min_value=-1e150, max_value=1e150, allow_nan=False, allow_infinity=False), min_size=0, max_size=60),
        st.floats(min_value=0, max_value=1e100, allow_nan=False, allow_infinity=False),
    )
    def check(values, tolerance):
        predicate = Predicate("positive", "gt", 0.0)
        stream = encode(values, [predicate], tolerance)
        restored = from_bytes(to_bytes(stream))
        assert query_mask(restored, "positive") == tuple(x > 0 for x in values)
        assert verify(restored, values)["passed"]
        assert verify(restored, values)["numeric_max_error"] <= tolerance

    check()


def test_predicate_rejects_non_string_operator_cleanly():
    with pytest.raises(ValueError, match="unsupported predicate operator"):
        Predicate("bad-op", [], 1)


def test_encoder_enforces_deterministic_work_budget(monkeypatch):
    import semtrace.core as core
    monkeypatch.setattr(core, "_MAX_ENCODE_COMPARISONS", 0)
    with pytest.raises(ValueError, match="encoding work exceeds maximum"):
        encode([0.0, 1.0, 0.0], [], 0.0)


def test_parser_rejects_excessively_nested_json_metadata_cleanly():
    import struct, zlib
    from semtrace import from_bytes

    metadata = ("[" * 1500) + "0" + ("]" * 1500)
    encoded = metadata.encode("utf-8")
    body = struct.pack(">4sQIdII", b"STC1", 0, 0, 0.0, len(encoded), 0) + encoded
    blob = body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    with pytest.raises(ValueError, match="invalid predicate metadata"):
        from_bytes(blob)


def test_predicate_rejects_boolean_threshold():
    with pytest.raises(ValueError, match="finite number"):
        Predicate("boolean-threshold", "gt", True)


def test_verify_does_not_allow_error_above_requested_tolerance():
    from semtrace.core import EncodedStream

    stream = EncodedStream(
        length=3,
        anchors=((0, 0.0), (2, 0.0)),
        predicates=(),
        masks=(),
        max_error_bound=0.0,
    )
    report = verify(stream, [0.0, 1e-13, 0.0])
    assert report["numeric_max_error"] == 1e-13
    assert not report["numeric_bound_ok"]
    assert not report["passed"]

    
def test_numeric_conversion_overflow_is_reported_as_value_error():
    with pytest.raises(ValueError, match="values must all be finite"):
        encode([10 ** 400], [], 0.0)
    with pytest.raises(ValueError, match="tolerance must be finite"):
        encode([1.0], [], 10 ** 400)


@pytest.mark.parametrize("bound", ["0", True, 10 ** 400])
def test_stream_rejects_invalid_error_bound_types_and_ranges(bound):
    from semtrace import EncodedStream

    stream = EncodedStream(
        length=1,
        anchors=((0, 1.0),),
        predicates=(),
        masks=(),
        max_error_bound=bound,
    )
    with pytest.raises(ValueError, match="invalid error bound"):
        decode_numeric(stream)


def test_stream_rejects_non_numeric_anchor_values_cleanly():
    from semtrace import EncodedStream

    stream = EncodedStream(
        length=1,
        anchors=((0, "1.0"),),
        predicates=(),
        masks=(),
        max_error_bound=0.0,
    )
    with pytest.raises(ValueError, match="anchor values must be finite numbers"):
        decode_numeric(stream)

    
@pytest.mark.parametrize(
    "field,value",
    [
        ("anchors", None),
        ("predicates", None),
        ("masks", None),
        ("anchors", ((0, 1.0, 2),)),
        ("masks", (([], ()),)),
    ],
)
def test_stream_rejects_malformed_container_fields(field, value):
    from semtrace import EncodedStream

    fields = {
        "length": 1,
        "anchors": ((0, 1.0),),
        "predicates": (),
        "masks": (),
        "max_error_bound": 0.0,
    }
    fields[field] = value
    stream = EncodedStream(**fields)
    with pytest.raises(ValueError):
        decode_numeric(stream)

    
def test_predicate_rejects_invalid_unicode_surrogates():
    with pytest.raises(ValueError, match="valid UTF-8"):
        Predicate("invalid-\ud800-name", "gt", 0.0)

def test_verify_normalizes_invalid_original_numeric_values():
    from semtrace.core import EncodedStream

    stream = EncodedStream(
        length=1,
        anchors=((0, 1.0),),
        predicates=(),
        masks=(),
        max_error_bound=0.0,
    )
    with pytest.raises(ValueError, match="original values must all be finite numbers"):
        verify(stream, [10 ** 400])
    with pytest.raises(ValueError, match="original values must all be finite numbers"):
        verify(stream, [object()])


def test_utf8_predicate_name_survives_binary_round_trip():
    from semtrace import from_bytes, to_bytes

    values = [0.0, 2.0, 0.0]
    predicate = Predicate("température 🔥", "gt", 1.0)
    restored = from_bytes(to_bytes(encode(values, [predicate], tolerance=0.0)))
    assert query_mask(restored, predicate.name) == (False, True, False)
    assert verify(restored, values)["passed"]

def test_stream_rejects_invalid_utf8_predicate_name_even_if_mutated():
    from semtrace import EncodedStream

    predicate = Predicate("valid", "gt", 0.0)
    object.__setattr__(predicate, "name", "invalid-\ud800-name")
    stream = EncodedStream(
        length=1,
        anchors=((0, 0.0),),
        predicates=(predicate,),
        masks=((predicate.name, (False,)),),
        max_error_bound=0.0,
    )
    with pytest.raises(ValueError, match="invalid predicate metadata"):
        decode_numeric(stream)

def test_as_dict_rejects_malformed_encoded_stream():
    from semtrace import EncodedStream

    stream = EncodedStream(
        length=1,
        anchors=None,
        predicates=(),
        masks=(),
        max_error_bound=0.0,
    )
    with pytest.raises(ValueError, match="anchors must be a sequence"):
        stream.as_dict()


@pytest.mark.parametrize("value", [True, False])
def test_encoder_rejects_boolean_samples(value):
    with pytest.raises(ValueError, match="values must all be finite numbers"):
        encode([value], [], 0.0)


def test_verify_rejects_boolean_original_samples():
    from semtrace.core import EncodedStream

    stream = EncodedStream(
        length=1,
        anchors=((0, 1.0),),
        predicates=(),
        masks=(),
        max_error_bound=0.0,
    )
    with pytest.raises(ValueError, match="original values must all be finite numbers"):
        verify(stream, [True])



def test_query_mask_rejects_malformed_encoded_stream():
    stream = encode([1.0, 2.0], [Predicate("event", "ge", 1.5)], 0.0)
    object.__setattr__(stream, "masks", (("event", (True,)),))
    with pytest.raises(ValueError, match="invalid predicate mask"):
        query_mask(stream, "event")



@pytest.mark.parametrize("value", ["1.0", b"1.0", bytearray(b"1.0")])
def test_encoder_rejects_textual_numeric_samples(value):
    with pytest.raises(ValueError, match="values must all be finite numbers"):
        encode([value], [], 0.0)


@pytest.mark.parametrize("tolerance", [True, "0.1", b"0.1"])
def test_encoder_rejects_boolean_or_textual_tolerance(tolerance):
    with pytest.raises(ValueError, match="tolerance must be finite and non-negative"):
        encode([1.0, 2.0], [], tolerance)


def test_verify_rejects_textual_original_samples():
    stream = encode([1.0, 2.0], [], 0.0)
    with pytest.raises(ValueError, match="original values must all be finite numbers"):
        verify(stream, ["1.0", 2.0])

def test_binary_round_trip_keeps_mask_identity_when_in_memory_order_differs():
    from dataclasses import replace
    from semtrace import from_bytes, to_bytes

    values = [0.0, 2.0, 4.0, 1.0]
    predicates = [
        Predicate("positive", "gt", 0.0),
        Predicate("high", "ge", 3.0),
    ]
    stream = encode(values, predicates, tolerance=10.0)
    reordered = replace(stream, masks=tuple(reversed(stream.masks)))

    restored = from_bytes(to_bytes(reordered))

    assert query_mask(restored, "positive") == tuple(x > 0.0 for x in values)
    assert query_mask(restored, "high") == tuple(x >= 3.0 for x in values)
    assert verify(restored, values)["passed"]


def test_exact_numeric_error_bound_catches_sub_ulp_excess_at_max_finite_tolerance():
    import sys
    from semtrace.core import EncodedStream

    largest = sys.float_info.max
    smallest_subnormal = math.ulp(0.0)
    original = [largest, -smallest_subnormal, largest]

    encoded = encode(original, [], tolerance=largest)
    assert tuple(index for index, _ in encoded.anchors) == (0, 1, 2)
    assert verify(encoded, original)["passed"]

    # An endpoint-only stream reconstructs the middle value as +largest.
    # Float subtraction rounds (largest + smallest_subnormal) down to
    # largest, but the exact represented-value difference is greater.
    invalid = EncodedStream(
        length=3,
        anchors=((0, largest), (2, largest)),
        predicates=(),
        masks=(),
        max_error_bound=largest,
    )
    report = verify(invalid, original)
    assert math.isinf(report["numeric_max_error"])
    assert not report["numeric_bound_ok"]
    assert not report["passed"]


@pytest.mark.parametrize(
    "left,right,tolerance,should_exceed",
    [
        (1.0, -math.ulp(0.0), 1.0, True),
        (1.0, math.ulp(0.0), 1.0, False),
        (-1.0, math.ulp(0.0), 1.0, True),
        (-1.0, -math.ulp(0.0), 1.0, False),
        (1.0, 0.0, 1.0, False),
    ],
)
def test_exact_ratio_tie_break_distinguishes_just_above_and_below_tolerance(
    left, right, tolerance, should_exceed
):
    from semtrace.core import _error_for_tolerance_check

    checked_error = _error_for_tolerance_check(left, right, tolerance)
    assert (checked_error > tolerance) is should_exceed
