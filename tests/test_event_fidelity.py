import pytest

from benchmarks.event_fidelity import (
    compare_masks,
    event_runs,
    sample_metrics,
    event_metrics,
)


def test_event_runs_returns_maximal_half_open_intervals():
    assert event_runs([False, True, True, False, True, False]) == (
        (1, 3),
        (4, 5),
    )


def test_registered_mask_is_perfect_and_one_sample_spike_is_missed_by_thresholded_reconstruction():
    original = [0.0, 0.0, 10.0, 0.0, 0.0]
    threshold = 5.0
    expected = tuple(value >= threshold for value in original)

    from semtrace import Predicate, decode_numeric, encode, query_mask

    predicate = Predicate("spike", "ge", threshold)
    stream = encode(original, [predicate], tolerance=10.0)
    reconstructed = decode_numeric(stream)
    registered = query_mask(stream, "spike")
    thresholded_reconstruction = tuple(value >= threshold for value in reconstructed)

    assert expected == (False, False, True, False, False)
    assert registered == expected
    assert thresholded_reconstruction == (False, False, False, False, False)

    registered_metrics = compare_masks(expected, registered)
    reconstructed_metrics = compare_masks(expected, thresholded_reconstruction)
    assert registered_metrics["sample"]["recall"] == 1.0
    assert registered_metrics["event"]["recall"] == 1.0
    assert reconstructed_metrics["sample"]["false_negative"] == 1
    assert reconstructed_metrics["sample"]["recall"] == 0.0
    assert reconstructed_metrics["event"]["reference_event_count"] == 1
    assert reconstructed_metrics["event"]["observed_event_count"] == 0
    assert reconstructed_metrics["event"]["recall"] == 0.0


def test_event_metrics_are_one_to_one_when_one_observed_event_bridges_two_reference_events():
    reference = [False, True, False, True, False]
    observed = [False, True, True, True, False]

    result = event_metrics(reference, observed)

    assert result["reference_event_count"] == 2
    assert result["observed_event_count"] == 1
    assert result["matched_event_count"] == 1
    assert result["precision"] == 1.0
    assert result["recall"] == 0.5
    assert result["f1"] == pytest.approx(2 / 3)


def test_event_metrics_matches_split_events_one_to_one():
    reference = [False, True, True, True, False]
    observed = [False, True, False, True, True]
    result = event_metrics(reference, observed)

    assert result["matched_event_count"] == 1
    assert result["reference_event_count"] == 1
    assert result["observed_event_count"] == 2
    assert result["precision"] == 0.5
    assert result["recall"] == 1.0


def test_metrics_are_well_defined_for_empty_masks_and_no_events():
    empty = compare_masks([], [])
    assert empty["sample"]["sample_count"] == 0
    assert empty["sample"]["precision"] is None
    assert empty["sample"]["recall"] is None
    assert empty["event"]["reference_event_count"] == 0
    assert empty["event"]["f1"] is None

    no_reference = sample_metrics([False, False], [True, False])
    assert no_reference["precision"] == 0.0
    assert no_reference["recall"] is None
    assert no_reference["f1"] == 0.0


def test_metrics_reject_misaligned_or_non_boolean_masks():
    with pytest.raises(ValueError, match="equal lengths"):
        compare_masks([True], [True, False])
    with pytest.raises(ValueError, match="only Boolean"):
        compare_masks([1, False], [True, False])
