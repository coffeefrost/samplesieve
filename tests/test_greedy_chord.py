import random

import pytest

from benchmarks.greedy_chord import (
    _MAX_COMPARISONS,
    _MAX_SAMPLES,
    decode_greedy_chord,
    encode_greedy_chord,
    verify_greedy_chord,
)


def test_empty_and_single_sample():
    assert encode_greedy_chord([], 0.0) == ()
    anchors = encode_greedy_chord([4.25], 0.0)
    assert anchors == ((0, 4.25),)
    assert decode_greedy_chord(1, anchors) == [4.25]


def test_linear_signal_collapses_to_endpoints():
    values = [3.0 * index - 7.0 for index in range(100)]
    anchors = encode_greedy_chord(values, 1e-10)
    assert anchors == ((0, values[0]), (len(values) - 1, values[-1]))
    assert verify_greedy_chord(values, anchors, 1e-10) <= 1e-10


def test_spike_forces_a_breakpoint_and_error_stays_bounded():
    values = [0.0] * 21
    values[10] = 10.0
    anchors = encode_greedy_chord(values, 1.0)
    assert any(index == 10 for index, _ in anchors)
    assert verify_greedy_chord(values, anchors, 1.0) <= 1.0


def test_randomized_signals_obey_bound():
    rng = random.Random(173)
    for length in range(1, 80):
        values = [rng.uniform(-100.0, 100.0) for _ in range(length)]
        tolerance = rng.uniform(0.0, 20.0)
        anchors = encode_greedy_chord(values, tolerance)
        assert anchors[0] == (0, values[0])
        assert anchors[-1] == (length - 1, values[-1])
        assert verify_greedy_chord(values, anchors, tolerance) <= tolerance


@pytest.mark.parametrize(
    "values,tolerance",
    [
        ([True, 1.0], 0.1),
        ([1.0, float("nan")], 0.1),
        ([1.0], float("inf")),
        ([1.0], -0.1),
        ([1.0], True),
        ([10**309], 0.1),
        ([1.0], 10**309),
    ],
)
def test_rejects_invalid_inputs_and_overflow(values, tolerance):
    with pytest.raises(ValueError):
        encode_greedy_chord(values, tolerance)


def test_work_budget_is_enforced_at_the_derived_quadratic_ceiling():
    values = [float(index) for index in range(_MAX_SAMPLES)]
    anchors = encode_greedy_chord(
        values, 1.0, max_comparisons=_MAX_COMPARISONS
    )
    assert anchors == ((0, values[0]), (_MAX_SAMPLES - 1, values[-1]))
    with pytest.raises(ValueError, match="reference work exceeds"):
        encode_greedy_chord(
            values, 1.0, max_comparisons=_MAX_COMPARISONS - 1
        )
    with pytest.raises(ValueError, match="max_comparisons"):
        encode_greedy_chord([0.0, 1.0], 0.0, max_comparisons=_MAX_COMPARISONS + 1)


def test_decoder_rejects_missing_or_reversed_endpoints():
    with pytest.raises(ValueError, match="both endpoints"):
        decode_greedy_chord(3, ((1, 1.0), (2, 2.0)))
    with pytest.raises(ValueError, match="strictly increasing"):
        decode_greedy_chord(4, ((0, 0.0), (2, 2.0), (1, 1.0), (3, 3.0)))


@pytest.mark.parametrize(
    "length,anchors",
    [
        (2, (None, (1, 1.0))),
        (2, (("bad", 0.0), (1, 1.0))),
        (2, ((0, 0.0), (1, 10**309))),
        (2, "not anchors"),
        (1, ((0, 0.0), (0, 1.0))),
        (3, ((0, 0.0),)),
    ],
)
def test_decoder_rejects_malformed_anchors_without_leaking_type_errors(length, anchors):
    with pytest.raises(ValueError):
        decode_greedy_chord(length, anchors)


def test_decoder_and_verifier_enforce_sample_cap():
    with pytest.raises(ValueError, match="length"):
        decode_greedy_chord(_MAX_SAMPLES + 1, ((0, 0.0),))
    with pytest.raises(ValueError, match="sample count exceeds"):
        verify_greedy_chord([0.0] * (_MAX_SAMPLES + 1), (), 0.0)


def test_verifier_rejects_non_finite_or_overflowing_anchor_values():
    with pytest.raises(ValueError, match="anchor values"):
        decode_greedy_chord(2, ((0, 0.0), (1, 10**309)))
    with pytest.raises(ValueError, match="values"):
        verify_greedy_chord([10**309], ((0, 0.0),), 0.0)


def test_reference_caps_samples_and_rejects_malformed_anchor_values():
    with pytest.raises(ValueError, match="sample count exceeds"):
        encode_greedy_chord([0.0] * (_MAX_SAMPLES + 1), 0.0)
    with pytest.raises(ValueError, match="each anchor"):
        decode_greedy_chord(2, ((0, 0.0, 1.0), (1, 1.0)))
    with pytest.raises(ValueError, match="finite number"):
        decode_greedy_chord(2, ((0, True), (1, 1.0)))
