"""Adversarial floating-point cases for the v1 sampled-error contract."""

import math
import sys

from semtrace import (
    Predicate,
    decode_numeric,
    encode,
    from_bytes,
    query_mask,
    to_bytes,
    verify,
)


def test_zero_tolerance_preserves_subnormal_samples_exactly():
    smallest_subnormal = math.ulp(0.0)
    values = [0.0, smallest_subnormal, -smallest_subnormal, 0.0]

    stream = encode(values, tolerance=0.0)

    assert decode_numeric(stream) == values
    report = verify(stream, values)
    assert report["numeric_bound_ok"]
    assert report["numeric_max_error"] == 0.0
    assert report["passed"]


def test_tolerance_boundary_uses_greater_than_not_greater_than_or_equal():
    first_unrepresentable_above_one = math.nextafter(1.0, math.inf)
    values = [0.0, first_unrepresentable_above_one, 0.0]

    below_boundary = encode(values, tolerance=1.0)
    at_boundary = encode(values, tolerance=first_unrepresentable_above_one)

    # Error is one representable float above 1.0, so tolerance 1.0
    # must retain the middle sample as an anchor.
    assert tuple(index for index, _ in below_boundary.anchors) == (0, 1, 2)

    # Equality with the requested absolute tolerance is permitted.
    assert tuple(index for index, _ in at_boundary.anchors) == (0, 2)
    report = verify(at_boundary, values)
    assert report["numeric_max_error"] == first_unrepresentable_above_one
    assert report["numeric_bound_ok"]
    assert report["passed"]


def test_extreme_opposite_finite_values_do_not_overflow_reconstruction():
    largest = sys.float_info.max
    values = [largest, -largest, largest]

    tolerance = math.nextafter(largest, 0.0)
    stream = encode(values, tolerance=tolerance)

    # The interpolation error equals the largest finite float, which is
    # one representable step above the requested tolerance, so it must split.
    assert decode_numeric(stream) == values
    assert tuple(index for index, _ in stream.anchors) == (0, 1, 2)
    report = verify(stream, values)
    assert report["numeric_bound_ok"]
    assert report["numeric_max_error"] == 0.0
    assert report["passed"]


def test_adjacent_float_thresholds_keep_operator_equality_semantics():
    threshold = 1.0
    below = math.nextafter(threshold, -math.inf)
    above = math.nextafter(threshold, math.inf)
    values = [below, threshold, above]
    predicates = [
        Predicate("gt", "gt", threshold),
        Predicate("ge", "ge", threshold),
        Predicate("lt", "lt", threshold),
        Predicate("le", "le", threshold),
        Predicate("eq", "eq", threshold),
    ]

    stream = encode(values, predicates, tolerance=above - below)
    restored = from_bytes(to_bytes(stream))

    assert query_mask(restored, "gt") == (False, False, True)
    assert query_mask(restored, "ge") == (False, True, True)
    assert query_mask(restored, "lt") == (True, False, False)
    assert query_mask(restored, "le") == (True, True, False)
    assert query_mask(restored, "eq") == (False, True, False)
    assert verify(restored, values)["passed"]


def test_signed_zero_uses_numeric_comparison_not_sign_bit_for_predicates():
    values = [-0.0, 0.0]
    predicates = [
        Predicate("equal_zero", "eq", 0.0),
        Predicate("greater_zero", "gt", 0.0),
        Predicate("at_least_zero", "ge", 0.0),
    ]

    restored = from_bytes(to_bytes(encode(values, predicates, tolerance=0.0)))

    assert query_mask(restored, "equal_zero") == (True, True)
    assert query_mask(restored, "greater_zero") == (False, False)
    assert query_mask(restored, "at_least_zero") == (True, True)
