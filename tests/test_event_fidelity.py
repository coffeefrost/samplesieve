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


def test_event_matching_is_maximum_cardinality_for_all_masks_up_to_six_samples():
    from functools import lru_cache
    from itertools import product

    for sample_count in range(7):
        masks = tuple(product((False, True), repeat=sample_count))
        for reference in masks:
            reference_events = event_runs(reference)
            for observed in masks:
                observed_events = event_runs(observed)

                @lru_cache(maxsize=None)
                def maximum_matching(left, right):
                    if left == len(reference_events) or right == len(observed_events):
                        return 0

                    best = max(
                        maximum_matching(left + 1, right),
                        maximum_matching(left, right + 1),
                    )
                    ref_start, ref_stop = reference_events[left]
                    obs_start, obs_stop = observed_events[right]
                    if max(ref_start, obs_start) < min(ref_stop, obs_stop):
                        best = max(
                            best,
                            1 + maximum_matching(left + 1, right + 1),
                        )
                    return best

                actual = event_metrics(reference, observed)["matched_event_count"]
                assert actual == maximum_matching(0, 0), (
                    f"non-maximum matching for {reference=} {observed=}"
                )


def test_event_metrics_reports_onset_offset_duration_and_temporal_overlap():
    reference = [False, True, True, True, False, False]
    observed = [False, True, False, True, True, False]

    result = event_metrics(reference, observed)

    assert result["matched_event_count"] == 1
    assert result["mean_absolute_onset_error_samples"] == 0.0
    assert result["mean_absolute_offset_error_samples"] == 2.0
    assert result["mean_absolute_duration_error_samples"] == 1.0
    assert result["mean_temporal_iou"] == pytest.approx(1 / 3)
    assert result["matched_event_details"] == [{
        "reference_start": 1,
        "reference_stop": 4,
        "observed_start": 1,
        "observed_stop": 2,
        "absolute_onset_error_samples": 0,
        "absolute_offset_error_samples": 2,
        "absolute_duration_error_samples": 1,
        "temporal_iou": pytest.approx(1 / 3),
    }]


def test_event_timing_metrics_are_none_when_no_events_can_be_matched():
    result = event_metrics([False, False], [True, False])

    assert result["matched_event_count"] == 0
    assert result["mean_absolute_onset_error_samples"] is None
    assert result["mean_absolute_offset_error_samples"] is None
    assert result["mean_absolute_duration_error_samples"] is None
    assert result["mean_temporal_iou"] is None
    assert result["matched_event_details"] == []
